#!/usr/bin/env python3
"""Sync new posts from Naver Blog RSS, rewrite them for Google SEO via Gemini API,
and save structured post JSON files for GitHub Pages generation.

Always preserves the original Naver Blog URL as a required field.
Uses only Python standard library so zero pip installs are required.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
POSTS_DIR = DATA_DIR / "posts"
SYNCED_FILE = DATA_DIR / "synced.json"
CONFIG_FILE = ROOT / "site_config.json"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class _TextExtractor(HTMLParser):
    """Lightweight HTML-to-text extractor skipping script/style tags."""

    SKIP_TAGS = {"script", "style", "noscript", "svg", "iframe"}
    BLOCK_TAGS = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "blockquote"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS:
            self._skip_depth += 1
        elif self._skip_depth == 0 and t in self.BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif self._skip_depth == 0 and t in self.BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            text = data.strip()
            if text:
                self._parts.append(text + " ")

    def get_text(self) -> str:
        raw = "".join(self._parts)
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw.splitlines()]
        lines = [line for line in lines if line]
        return "\n".join(lines)


def html_to_text(raw_html: str) -> str:
    parser = _TextExtractor()
    parser.feed(raw_html)
    return parser.get_text()


def load_json(path: Path, default: dict) -> dict:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def http_get(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def extract_log_no(link: str) -> str | None:
    parsed = urllib.parse.urlparse(link)
    qs = urllib.parse.parse_qs(parsed.query)
    if "logNo" in qs and qs["logNo"]:
        return qs["logNo"][0]
    match = re.search(r"/(\d{8,})(?:[/?#]|$)", parsed.path)
    return match.group(1) if match else None


def canonical_naver_url(blog_id: str, link: str, log_no: str | None) -> str:
    # Mobile URL has clean HTML without PC iframes and matches the URL format Google indexes.
    if log_no:
        return f"https://m.blog.naver.com/{blog_id}/{log_no}"
    return link.split("?")[0]


def parse_pub_date(pub_date: str) -> str:
    if not pub_date:
        return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    try:
        parsed = email.utils.parsedate_to_datetime(pub_date)
        return parsed.astimezone(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d")
    except Exception:
        return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def fetch_rss_items(blog_id: str) -> list[dict]:
    rss_url = f"https://rss.blog.naver.com/{blog_id}.xml"
    print(f"Fetching RSS: {rss_url}")
    xml_text = http_get(rss_url)
    root = ET.fromstring(xml_text)

    items: list[dict] = []
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        description = (item.findtext("description") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        category = (item.findtext("category") or "").strip()

        if not title or not link:
            continue

        log_no = extract_log_no(link)
        source_url = canonical_naver_url(blog_id, link, log_no)
        items.append(
            {
                "id": log_no or re.sub(r"[^a-zA-Z0-9_-]", "", source_url)[-24:],
                "title": html.unescape(title),
                "source_url": source_url,
                "category": html.unescape(category) if category else "블로그",
                "published_at": parse_pub_date(pub_date),
                "rss_description": html_to_text(html.unescape(description)),
            }
        )
    return items


def _strip_naver_chrome(text: str) -> str:
    """Remove common Naver Blog mobile/PC navigation boilerplate from extracted text."""
    # Drop everything before the main post metadata marker if header nav leaked in.
    for marker in ("본문 기타 기능", "이웃추가", "MY메뉴 열기"):
        idx = text.find(marker)
        if 0 <= idx < 600:
            text = text[idx + len(marker) :].strip()

    noise_phrases = (
        "본문 바로가기",
        "블로그 카테고리 이동",
        "MY메뉴 열기",
        "이웃추가",
        "본문 기타 기능",
        "URL 복사",
        "통계",
        "공유하기",
        "신고하기",
    )
    cleaned_lines: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s in noise_phrases:
            continue
        cleaned_lines.append(s)
    return "\n".join(cleaned_lines).strip()


def fetch_mobile_post_text(blog_id: str, log_no: str) -> str:
    """Fetch full post text from Naver mobile blog page if accessible."""
    mobile_url = f"https://m.blog.naver.com/{blog_id}/{log_no}"
    try:
        page_html = http_get(mobile_url, timeout=20)
    except Exception as exc:
        print(f"  Could not fetch mobile page ({exc}); falling back to RSS description.")
        return ""

    # Narrow down to SmartEditor main container when available.
    match = re.search(
        r'<div[^>]+class="[^"]*se-main-container[^"]*"[^>]*>(.*?)</div>\s*(?:<div[^>]+class="[^"]*(?:post_footer|section_t1|btn_like|post_btn_area))',
        page_html,
        flags=re.S | re.I,
    )
    if not match:
        match = re.search(
            r'<div[^>]+id="postViewArea"[^>]*>(.*?)</div>\s*(?:<div[^>]+class="[^"]*post_footer)',
            page_html,
            flags=re.S | re.I,
        )
    chunk = match.group(1) if match else page_html
    text = _strip_naver_chrome(html_to_text(chunk))
    return text[:6000]


def rewrite_with_gemini(
    api_key: str,
    model: str,
    original_title: str,
    original_text: str,
    source_url: str,
    category: str,
) -> dict:
    """Use Gemini REST API to produce a fresh Google-SEO-friendly summary/rewrite.

    Retries transient HTTP errors (429/5xx) with backoff.
    """
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    )
    prompt = f"""당신은 한국어 콘텐츠의 구글 SEO(검색엔진 최적화) · AEO(답변엔진 최적화) · GEO(생성형 AI 검색 최적화) 전문 에디터입니다.
아래 네이버 블로그 원문을 바탕으로 구글 검색, Featured Snippet, AI Overview, ChatGPT/Perplexity/Gemini 인용에 모두 잘 노출되도록 **중복문서로 분류되지 않게 완전히 새롭게 재작성한 구조화 글**을 작성하세요.

필수 규칙:
1. 원문 문장을 그대로 복사하지 말고, 구조·어투·표현을 자연스럽고 명확하게 재구성하세요.
2. 원문에 없는 사실(가격, 위치, 영업시간, 날짜, 후기 등)은 절대 지어내지 마세요. 원문에 확인되지 않은 항목은 생략합니다.
3. AEO 최적화: 글 최상단에 핵심 결론을 바로 답하는 `answer_summary`(1~2문장)를 작성하고, `faq`에는 검색자가 실제로 물을 법한 질문과 원문 기반 간결한 답변 2~4개를 작성하세요.
4. GEO 최적화: AI가 인용하기 쉬운 `quick_facts`(항목명-값 쌍, 원문에 있는 핵심 정보만 최대 5개)를 정리하고, 소제목은 가능하면 자연스러운 정보형·질문형으로 작성하세요.
5. 글 마지막은 독자가 자세한 후기와 사진을 원문에서 볼 수 있도록 자연스럽게 안내하세요. (링크 HTML은 시스템이 자동으로 붙입니다.)
6. 반드시 아래 JSON 형식으로만 응답하세요. 코드블록 없이 순수 JSON만 반환하세요.

{{
  "title": "구글 SEO에 적합한 새로운 제목 (원문 제목과 다르게)",
  "description": "검색결과 요약문 (110~150자 내외)",
  "answer_summary": "핵심 결론을 1~2문장으로 바로 답하는 한눈에 보기 요약 (AEO용)",
  "quick_facts": [
    {{
      "label": "핵심 항목명 (예: 주제/위치/특징 등 원문 기반)",
      "value": "간결한 값"
    }}
  ],
  "intro": "도입부 2~3문장",
  "sections": [
    {{
      "heading": "정보형 또는 질문형 소제목",
      "body": "본문 문단 (줄바꿈은 \\n 사용)",
      "bullets": ["핵심 포인트 1", "핵심 포인트 2"]
    }}
  ],
  "faq": [
    {{
      "question": "검색자가 궁금해할 질문",
      "answer": "원문 사실 기반의 간결한 답변 (1~2문장)"
    }}
  ],
  "closing": "마무리 1~2문장",
  "keywords": ["키워드1", "키워드2", "키워드3", "키워드4"]
}}

[원문 카테고리] {category}
[원문 제목] {original_title}
[원문 URL] {source_url}
[원문 내용]
{original_text[:5000]}
"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
        },
    }
    data = json.dumps(payload).encode("utf-8")
    retryable_codes = {429, 500, 502, 503, 504}
    backoffs = [5, 15, 30]
    body = None
    last_error: Exception | None = None

    for attempt in range(len(backoffs) + 1):
        req = urllib.request.Request(
            endpoint,
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            err_detail = exc.read().decode("utf-8", errors="replace")
            last_error = RuntimeError(f"Gemini API HTTP {exc.code} ({model}): {err_detail}")
            if exc.code in retryable_codes and attempt < len(backoffs):
                wait = backoffs[attempt]
                print(f"  Transient HTTP {exc.code} on {model}; retrying in {wait}s...")
                time.sleep(wait)
                continue
            raise last_error from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = RuntimeError(f"Gemini API network error ({model}): {exc}")
            if attempt < len(backoffs):
                wait = backoffs[attempt]
                print(f"  Network error on {model}; retrying in {wait}s...")
                time.sleep(wait)
                continue
            raise last_error from exc

    if body is None:
        raise last_error or RuntimeError(f"Gemini API failed ({model})")

    text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
    # Strip optional markdown code fences if returned anyway.
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
    result = json.loads(text)

    if not result.get("title") or not result.get("sections"):
        raise ValueError("Gemini response missing required keys (title, sections).")
    return result


def build_fallback_post(item: dict, source_text: str) -> dict:
    """Fallback used only when GEMINI_API_KEY is not set."""
    snippet = (source_text or item["rss_description"] or "").strip()
    snippet = re.sub(r"\s+", " ", snippet)[:400]
    summary = snippet[:145] if snippet else f"{item['title']} - 궁리노트 원문 안내"
    return {
        "title": item["title"],
        "description": summary,
        "answer_summary": summary,
        "quick_facts": [
            {"label": "카테고리", "value": item["category"]},
            {"label": "발행일", "value": item["published_at"]},
        ],
        "intro": f"궁리노트 네이버 블로그에 새로 발행된 '{item['title']}' 글의 핵심 안내입니다.",
        "sections": [
            {
                "heading": "글 요약",
                "body": snippet or "자세한 내용과 사진은 아래 네이버 블로그 원문에서 확인할 수 있습니다.",
                "bullets": [],
            }
        ],
        "faq": [],
        "closing": "상세한 후기와 사진은 아래 원문 링크에서 확인해 보세요.",
        "keywords": [item["category"], "궁리노트"],
    }


def rewrite_with_fallback_models(
    api_key: str,
    models: list[str],
    original_title: str,
    original_text: str,
    source_url: str,
    category: str,
) -> tuple[dict, str]:
    """Try primary model then fallback models when Google reports 503/429/404."""
    last_exc: Exception | None = None
    for idx, model in enumerate(models):
        try:
            print(f"  Rewriting with Gemini ({model})...")
            result = rewrite_with_gemini(
                api_key=api_key,
                model=model,
                original_title=original_title,
                original_text=original_text,
                source_url=source_url,
                category=category,
            )
            return result, f"gemini:{model}"
        except Exception as exc:
            last_exc = exc
            print(f"  WARNING: {model} failed: {exc}")
            if idx < len(models) - 1:
                print(f"  Trying fallback model {models[idx + 1]}...")
    raise last_exc or RuntimeError("All Gemini models failed.")


def main() -> int:
    config = load_json(CONFIG_FILE, {})
    blog_id = os.environ.get("NAVER_BLOG_ID") or config.get("naver_blog_id", "gungri_note")
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    primary_model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    fallback_raw = os.environ.get("GEMINI_FALLBACK_MODELS", "gemini-3.8-flash").strip()
    models = [primary_model] + [
        m.strip() for m in fallback_raw.split(",") if m.strip() and m.strip() != primary_model
    ]
    max_new_posts = int(os.environ.get("MAX_NEW_POSTS", "5"))

    synced_data = load_json(SYNCED_FILE, {"synced": []})
    synced_ids = set(synced_data.get("synced", []))

    try:
        items = fetch_rss_items(blog_id)
    except Exception as exc:
        print(f"ERROR: Failed to fetch Naver RSS: {exc}", file=sys.stderr)
        return 1

    print(f"Found {len(items)} items in RSS feed.")
    new_items = []
    for item in items:
        post_id = item["id"]
        if post_id not in synced_ids:
            new_items.append(item)
            continue
        # If GEMINI_API_KEY is now configured, automatically upgrade previous fallback posts.
        if api_key:
            post_file = POSTS_DIR / f"{post_id}.json"
            if post_file.exists():
                existing = load_json(post_file, {})
                if existing.get("rewritten_by") == "fallback":
                    new_items.append(item)
    if not new_items:
        print("No new posts to sync.")
        return 0

    # Process oldest-first so chronological ordering stays clean.
    new_items = list(reversed(new_items))[:max_new_posts]
    added = 0

    for item in new_items:
        post_id = item["id"]
        print(f"Processing [{post_id}] {item['title']}")
        full_text = ""
        if re.fullmatch(r"\d+", post_id):
            full_text = fetch_mobile_post_text(blog_id, post_id)
        source_text = full_text if len(full_text) >= 120 else item["rss_description"]

        if api_key:
            try:
                rewritten, rewritten_by = rewrite_with_fallback_models(
                    api_key=api_key,
                    models=models,
                    original_title=item["title"],
                    original_text=source_text,
                    source_url=item["source_url"],
                    category=item["category"],
                )
            except Exception as exc:
                print(f"  WARNING: Skipping [{post_id}] for now (will retry next run): {exc}")
                continue
        else:
            print("  GEMINI_API_KEY not set; saving concise fallback summary.")
            rewritten = build_fallback_post(item, source_text)
            rewritten_by = "fallback"

        post_record = {
            "id": post_id,
            "title": rewritten["title"].strip(),
            "original_title": item["title"],
            "description": rewritten["description"].strip(),
            "answer_summary": rewritten.get("answer_summary", "").strip(),
            "quick_facts": rewritten.get("quick_facts", []),
            "intro": rewritten.get("intro", "").strip(),
            "sections": rewritten.get("sections", []),
            "faq": rewritten.get("faq", []),
            "closing": rewritten.get("closing", "").strip(),
            "keywords": rewritten.get("keywords", []),
            "category": item["category"],
            "published_at": item["published_at"],
            "source_url": item["source_url"],  # Always mandatory
            "rewritten_by": rewritten_by,
        }
        save_json(POSTS_DIR / f"{post_id}.json", post_record)
        synced_ids.add(post_id)
        added += 1
        print(f"  Saved data/posts/{post_id}.json")

    synced_data["synced"] = sorted(synced_ids, reverse=True)
    save_json(SYNCED_FILE, synced_data)
    print(f"Done. Synced {added} new post(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
