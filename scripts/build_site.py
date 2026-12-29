#!/usr/bin/env python3
"""Build static SEO/AEO/GEO-optimized GitHub Pages site from data/posts/*.json.

Outputs into docs/:
- index.html
- posts/{id}.html (every post includes a mandatory link to the original Naver post,
  TL;DR direct answer box, quick facts table, FAQ section, and JSON-LD schemas)
- sitemap.xml
- rss.xml
- llms.txt (for AI search engines / GEO)
- robots.txt (allows search and AI citation bots)
- style.css
"""

from __future__ import annotations

import datetime as dt
import email.utils
import html
import json
import os
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).resolve().parent.parent
POSTS_DIR = ROOT / "data" / "posts"
OUT_DIR = ROOT / "docs"
OUT_POSTS_DIR = OUT_DIR / "posts"
CONFIG_FILE = ROOT / "site_config.json"


STYLE_CSS = """\
:root {
  --bg: #f7f8fa;
  --surface: #ffffff;
  --text: #1c2430;
  --muted: #5a6575;
  --border: #e3e7ee;
  --accent: #03a65a;
  --accent-dark: #027f44;
  --accent-soft: #eef9f3;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Apple SD Gothic Neo", "Malgun Gothic", sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.75;
}
a { color: var(--accent-dark); text-decoration: none; }
a:hover { text-decoration: underline; }
.wrap {
  max-width: 780px;
  margin: 0 auto;
  padding: 28px 20px 64px;
}
header.site-header {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px 16px;
  padding-bottom: 18px;
  margin-bottom: 28px;
  border-bottom: 1px solid var(--border);
}
.site-brand {
  font-size: 1.35rem;
  font-weight: 800;
  color: var(--text);
  letter-spacing: -0.02em;
}
.site-brand:hover { text-decoration: none; }
.site-desc {
  margin: 6px 0 0;
  color: var(--muted);
  font-size: 0.95rem;
}
.naver-pill {
  display: inline-block;
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--accent-dark);
  background: var(--accent-soft);
  border: 1px solid #ccead9;
  padding: 5px 12px;
  border-radius: 999px;
}
.header-nav {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.nav-link {
  display: inline-block;
  font-size: 0.85rem;
  font-weight: 600;
  color: #334155;
  background: #f1f5f9;
  border: 1px solid var(--border);
  padding: 5px 12px;
  border-radius: 999px;
}
.nav-link:hover { text-decoration: none; background: #e2e8f0; }
.dir-list {
  list-style: none;
  padding: 0;
  margin: 12px 0 0;
}
.dir-item {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: baseline;
  gap: 6px 14px;
  padding: 12px 0;
  border-bottom: 1px solid var(--border);
}
.dir-item:last-child { border-bottom: none; }
.dir-title { font-weight: 700; color: var(--text); }
.dir-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
  font-size: 0.84rem;
  color: var(--muted);
}
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 26px 28px;
  margin-bottom: 18px;
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03);
}
.post-list-title {
  margin: 0 0 8px;
  font-size: 1.2rem;
  line-height: 1.4;
}
.post-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  font-size: 0.86rem;
  color: var(--muted);
  margin-bottom: 10px;
}
.badge {
  background: #f0f3f7;
  color: #3a4656;
  padding: 2px 9px;
  border-radius: 6px;
  font-size: 0.8rem;
  font-weight: 600;
}
article h1 {
  margin: 0 0 12px;
  font-size: 1.7rem;
  line-height: 1.35;
  letter-spacing: -0.02em;
}
article h2 {
  margin: 28px 0 10px;
  font-size: 1.25rem;
  line-height: 1.4;
  border-left: 4px solid var(--accent);
  padding-left: 10px;
}
article p { margin: 0 0 14px; }
article ul { margin: 8px 0 18px; padding-left: 20px; }
article li { margin-bottom: 6px; }
.answer-box {
  margin: 18px 0 22px;
  padding: 16px 18px;
  border-radius: 12px;
  background: #f2f7ff;
  border: 1px solid #cfe0ff;
}
.answer-label {
  display: inline-block;
  font-size: 0.78rem;
  font-weight: 800;
  letter-spacing: 0.02em;
  color: #1d4ed8;
  margin-bottom: 6px;
}
.answer-box p { margin: 0; font-weight: 500; }
.facts-table {
  width: 100%;
  border-collapse: collapse;
  margin: 14px 0 22px;
  font-size: 0.94rem;
}
.facts-table th, .facts-table td {
  border: 1px solid var(--border);
  padding: 9px 12px;
  text-align: left;
  vertical-align: top;
}
.facts-table th {
  width: 28%;
  background: #f7f9fc;
  color: #334155;
  font-weight: 700;
}
.faq-list { margin-top: 12px; }
.faq-item {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px 16px;
  margin-bottom: 10px;
  background: #fbfcfd;
}
.faq-item dt { font-weight: 700; margin-bottom: 4px; color: var(--text); }
.faq-item dd { margin: 0; color: #334155; }
.keyword-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 20px;
}
.keyword-chip {
  font-size: 0.8rem;
  color: var(--muted);
  background: #f1f5f9;
  padding: 3px 10px;
  border-radius: 999px;
}
.source-box {
  margin-top: 32px;
  padding: 18px 20px;
  border-radius: 12px;
  background: var(--accent-soft);
  border: 1px solid #bfe5cf;
}
.source-box strong { display: block; margin-bottom: 6px; }
.source-btn {
  display: inline-block;
  margin-top: 8px;
  background: var(--accent);
  color: #fff;
  font-weight: 700;
  padding: 9px 16px;
  border-radius: 8px;
}
.source-btn:hover { background: var(--accent-dark); text-decoration: none; }
.empty-state {
  text-align: center;
  padding: 40px 24px;
  color: var(--muted);
}
footer.site-footer {
  margin-top: 40px;
  padding-top: 18px;
  border-top: 1px solid var(--border);
  font-size: 0.85rem;
  color: var(--muted);
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px;
}
@media (max-width: 600px) {
  .card { padding: 20px 18px; }
  article h1 { font-size: 1.4rem; }
}
"""


def load_config() -> dict:
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def normalize_site_url(raw: str) -> str:
    url = raw.strip().rstrip("/")
    return url


def to_mobile_naver_url(url: str) -> str:
    """Normalize Naver Blog PC URLs to clean iframe-free m.blog.naver.com URLs."""
    return url.replace("https://blog.naver.com/", "https://m.blog.naver.com/", 1)


def load_posts() -> list[dict]:
    if not POSTS_DIR.exists():
        return []
    posts: list[dict] = []
    for path in sorted(POSTS_DIR.glob("*.json")):
        post = json.loads(path.read_text(encoding="utf-8"))
        if not post.get("source_url"):
            raise ValueError(f"Post {path.name} is missing mandatory source_url.")
        post["source_url"] = to_mobile_naver_url(post["source_url"])
        posts.append(post)
    posts.sort(key=lambda p: (p.get("published_at", ""), p.get("id", "")), reverse=True)
    return posts


def verification_meta(token: str) -> str:
    if not token:
        return ""
    return f'  <meta name="google-site-verification" content="{html.escape(token)}" />\n'


def render_page(
    *,
    title: str,
    description: str,
    canonical_url: str,
    css_href: str,
    home_href: str,
    directory_href: str,
    config: dict,
    body_html: str,
    og_type: str = "website",
    extra_head: str = "",
    google_verification: str = "",
) -> str:
    site_title = html.escape(config["site_title"])
    naver_url = html.escape(to_mobile_naver_url(config["naver_blog_url"]))
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description)}" />
  <link rel="canonical" href="{html.escape(canonical_url)}" />
  <link rel="stylesheet" href="{html.escape(css_href)}" />
  <meta property="og:type" content="{html.escape(og_type)}" />
  <meta property="og:title" content="{html.escape(title)}" />
  <meta property="og:description" content="{html.escape(description)}" />
  <meta property="og:url" content="{html.escape(canonical_url)}" />
  <meta property="og:site_name" content="{site_title}" />
{verification_meta(google_verification)}{extra_head}</head>
<body>
  <div class="wrap">
    <header class="site-header">
      <div>
        <a class="site-brand" href="{html.escape(home_href)}">{site_title}</a>
        <p class="site-desc">{html.escape(config["site_description"])}</p>
      </div>
      <nav class="header-nav" aria-label="주요 메뉴">
        <a class="nav-link" href="{html.escape(directory_href)}">전체 원문 목차</a>
        <a class="naver-pill" href="{naver_url}" target="_blank" rel="noopener">네이버 블로그</a>
      </nav>
    </header>
    <main>
{body_html}
    </main>
    <footer class="site-footer">
      <span>&copy; {dt.datetime.now().year} {site_title}</span>
      <span><a href="{html.escape(directory_href)}">전체 원문 목차</a> · <a href="{naver_url}" target="_blank" rel="noopener">m.blog.naver.com/gungri_note</a></span>
    </footer>
  </div>
</body>
</html>
"""


def render_post_page(post: dict, site_url: str, config: dict, google_verification: str) -> str:
    canonical = f"{site_url}/posts/{post['id']}.html" if site_url else f"posts/{post['id']}.html"
    source_url = html.escape(post["source_url"])
    pub_date = html.escape(post.get("published_at", ""))
    category = html.escape(post.get("category", "블로그"))
    title = post["title"]
    description = post.get("description", title)

    keywords = [k.strip() for k in (post.get("keywords") or []) if k and k.strip()]
    keywords_meta = (
        f'  <meta name="keywords" content="{html.escape(", ".join(keywords))}" />\n'
        if keywords
        else ""
    )
    twitter_meta = (
        f'  <meta name="twitter:card" content="summary" />\n'
        f'  <meta name="twitter:title" content="{html.escape(title)}" />\n'
        f'  <meta name="twitter:description" content="{html.escape(description)}" />\n'
    )

    home_url = f"{site_url}/" if site_url else "../index.html"
    blog_posting_ld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": title,
        "description": description,
        "inLanguage": "ko",
        "datePublished": post.get("published_at", ""),
        "dateModified": post.get("published_at", ""),
        "keywords": ", ".join(keywords) if keywords else category,
        "author": {"@type": "Person", "name": config.get("author", "궁리노트")},
        "publisher": {"@type": "Organization", "name": config["site_title"]},
        "mainEntityOfPage": canonical,
        "isBasedOn": post["source_url"],
    }
    breadcrumb_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": config["site_title"], "item": home_url},
            {"@type": "ListItem", "position": 2, "name": title, "item": canonical},
        ],
    }

    schemas = [blog_posting_ld, breadcrumb_ld]
    faq_items = [
        f for f in (post.get("faq") or []) if f.get("question") and f.get("answer")
    ]
    if faq_items:
        schemas.append(
            {
                "@context": "https://schema.org",
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": f["question"],
                        "acceptedAnswer": {"@type": "Answer", "text": f["answer"]},
                    }
                    for f in faq_items
                ],
            }
        )

    schema_tags = "".join(
        '  <script type="application/ld+json">'
        + json.dumps(s, ensure_ascii=False)
        + "</script>\n"
        for s in schemas
    )
    extra_head = keywords_meta + twitter_meta + schema_tags

    answer_html = ""
    if post.get("answer_summary"):
        answer_html = f"""        <section class="answer-box" aria-label="핵심 요약">
          <span class="answer-label">핵심 요약</span>
          <p>{html.escape(post["answer_summary"])}</p>
        </section>"""

    facts = [
        f for f in (post.get("quick_facts") or []) if f.get("label") and f.get("value")
    ]
    facts_html = ""
    if facts:
        rows = "".join(
            f"<tr><th>{html.escape(f['label'])}</th><td>{html.escape(str(f['value']))}</td></tr>"
            for f in facts
        )
        facts_html = f'        <table class="facts-table" aria-label="한눈에 보는 정보"><tbody>{rows}</tbody></table>'

    sections_html = []
    for sec in post.get("sections", []):
        heading = html.escape(sec.get("heading", ""))
        body = sec.get("body", "")
        paragraphs = "".join(
            f"<p>{html.escape(p.strip())}</p>" for p in body.split("\n") if p.strip()
        )
        bullets = sec.get("bullets") or []
        bullet_html = ""
        if bullets:
            items = "".join(f"<li>{html.escape(b)}</li>" for b in bullets if b)
            bullet_html = f"<ul>{items}</ul>"
        if heading:
            sections_html.append(f"<h2>{heading}</h2>")
        sections_html.append(paragraphs + bullet_html)

    faq_html = ""
    if faq_items:
        faq_cards = "".join(
            f'<div class="faq-item"><dt>{html.escape(f["question"])}</dt><dd>{html.escape(f["answer"])}</dd></div>'
            for f in faq_items
        )
        faq_html = f'        <section aria-label="자주 묻는 질문"><h2>자주 묻는 질문</h2><dl class="faq-list">{faq_cards}</dl></section>'

    keyword_html = ""
    if keywords:
        chips = "".join(f'<span class="keyword-chip">#{html.escape(k)}</span>' for k in keywords)
        keyword_html = f'        <div class="keyword-list" aria-label="관련 키워드">{chips}</div>'

    intro_html = f"<p>{html.escape(post['intro'])}</p>" if post.get("intro") else ""
    closing_html = f"<p>{html.escape(post['closing'])}</p>" if post.get("closing") else ""

    body_html = f"""      <article class="card">
        <div class="post-meta">
          <span class="badge">{category}</span>
          <time datetime="{pub_date}">{pub_date}</time>
          <a href="{source_url}" target="_blank" rel="noopener">네이버 원문 보기</a>
        </div>
        <h1>{html.escape(title)}</h1>
        {answer_html}
        {facts_html}
        {intro_html}
        {"".join(sections_html)}
        {faq_html}
        {closing_html}
        {keyword_html}
        <aside class="source-box">
          <strong>네이버 블로그 원문 안내</strong>
          <span>이 글의 원본 포스트와 자세한 사진은 네이버 블로그 궁리노트에서 확인할 수 있습니다.</span><br />
          <a class="source-btn" href="{source_url}" target="_blank" rel="noopener">네이버 원문 바로가기 &rarr;</a>
        </aside>
      </article>
      <p><a href="../index.html">&larr; 전체 글 목록으로 돌아가기</a></p>"""

    return render_page(
        title=f"{title} | {config['site_title']}",
        description=description,
        canonical_url=canonical,
        css_href="../style.css",
        home_href="../index.html",
        directory_href="../directory.html",
        config=config,
        body_html=body_html,
        og_type="article",
        extra_head=extra_head,
        google_verification=google_verification,
    )


def render_index_page(posts: list[dict], site_url: str, config: dict, google_verification: str) -> str:
    canonical = f"{site_url}/" if site_url else "index.html"
    if not posts:
        body_html = f"""      <section class="card empty-state">
        <p><strong>자동 동기화 준비 완료</strong></p>
        <p>GitHub Actions가 실행되면 네이버 블로그 궁리노트의 새 글이 이곳에 자동으로 정리되어 게시됩니다.</p>
        <p><a class="source-btn" href="{html.escape(config['naver_blog_url'])}" target="_blank" rel="noopener">네이버 블로그 궁리노트 방문하기 &rarr;</a></p>
      </section>"""
    else:
        cards = []
        for post in posts:
            href = f"posts/{post['id']}.html"
            cards.append(
                f"""      <section class="card">
        <div class="post-meta">
          <span class="badge">{html.escape(post.get("category", "블로그"))}</span>
          <time datetime="{html.escape(post.get("published_at", ""))}">{html.escape(post.get("published_at", ""))}</time>
        </div>
        <h2 class="post-list-title"><a href="{href}">{html.escape(post["title"])}</a></h2>
        <p>{html.escape(post.get("description", ""))}</p>
        <div class="post-meta">
          <a href="{href}">정리 글 읽기 &rarr;</a>
          <a href="{html.escape(post['source_url'])}" target="_blank" rel="noopener">네이버 원문 보기</a>
        </div>
      </section>"""
            )
        body_html = "\n".join(cards)

    return render_page(
        title=config["site_title"],
        description=config["site_description"],
        canonical_url=canonical,
        css_href="style.css",
        home_href="index.html",
        directory_href="directory.html",
        config=config,
        body_html=body_html,
        og_type="website",
        google_verification=google_verification,
    )


def render_directory_page(
    posts: list[dict], site_url: str, config: dict, google_verification: str
) -> str:
    """Render a clean crawlable directory linking every post directly to m.blog.naver.com."""
    canonical = f"{site_url}/directory.html" if site_url else "directory.html"
    title = f"전체 원문 목차 ({len(posts)}개) | {config['site_title']}"
    description = (
        f"네이버 블로그 궁리노트(m.blog.naver.com/gungri_note)에 작성된 "
        f"전체 글 {len(posts)}개의 원문 바로가기 목차입니다."
    )

    item_list_ld = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": f"{config['site_title']} 전체 원문 목차",
        "numberOfItems": len(posts),
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": idx,
                "name": post.get("original_title") or post["title"],
                "url": post["source_url"],
            }
            for idx, post in enumerate(posts, start=1)
        ],
    }
    extra_head = (
        '  <script type="application/ld+json">'
        + json.dumps(item_list_ld, ensure_ascii=False)
        + "</script>\n"
    )

    if not posts:
        list_html = "<p>아직 등록된 글이 없습니다.</p>"
    else:
        rows = []
        for post in posts:
            orig_title = html.escape(post.get("original_title") or post["title"])
            source_url = html.escape(post["source_url"])
            pub_date = html.escape(post.get("published_at", ""))
            category = html.escape(post.get("category", "블로그"))
            summary_href = f"posts/{post['id']}.html"
            rows.append(
                f"""        <li class="dir-item">
          <a class="dir-title" href="{source_url}" target="_blank" rel="noopener">{orig_title}</a>
          <span class="dir-meta">
            <span class="badge">{category}</span>
            <time datetime="{pub_date}">{pub_date}</time>
            <a href="{summary_href}">요약 보기</a>
          </span>
        </li>"""
            )
        list_html = '      <ul class="dir-list">\n' + "\n".join(rows) + "\n      </ul>"

    body_html = f"""      <article class="card">
        <h1>궁리노트 전체 원문 목차 ({len(posts)}개)</h1>
        <p>아래 제목을 누르면 네이버 블로그 궁리노트 모바일 원문(<code>m.blog.naver.com/gungri_note</code>)으로 바로 이동합니다.</p>
{list_html}
      </article>
      <p><a href="index.html">&larr; 요약 글 목록으로 돌아가기</a></p>"""

    return render_page(
        title=title,
        description=description,
        canonical_url=canonical,
        css_href="style.css",
        home_href="index.html",
        directory_href="directory.html",
        config=config,
        body_html=body_html,
        og_type="website",
        extra_head=extra_head,
        google_verification=google_verification,
    )


def build_sitemap(posts: list[dict], site_url: str) -> str:
    base = site_url or "https://example.github.io/gungri-note-pages"
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    entries = [
        f"""  <url>
    <loc>{xml_escape(base + '/')}</loc>
    <lastmod>{today}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>1.0</priority>
  </url>""",
        f"""  <url>
    <loc>{xml_escape(base + '/directory.html')}</loc>
    <lastmod>{today}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.9</priority>
  </url>""",
    ]
    for post in posts:
        loc = f"{base}/posts/{post['id']}.html"
        lastmod = post.get("published_at") or today
        entries.append(
            f"""  <url>
    <loc>{xml_escape(loc)}</loc>
    <lastmod>{xml_escape(lastmod)}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>"""
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(entries)
        + "\n</urlset>\n"
    )


def build_rss(posts: list[dict], site_url: str, config: dict) -> str:
    base = site_url or "https://example.github.io/gungri-note-pages"
    items_xml = []
    for post in posts[:30]:
        loc = f"{base}/posts/{post['id']}.html"
        try:
            d = dt.datetime.strptime(post.get("published_at", ""), "%Y-%m-%d").replace(
                tzinfo=dt.timezone.utc
            )
            pub_rfc = email.utils.format_datetime(d)
        except Exception:
            pub_rfc = email.utils.format_datetime(dt.datetime.now(dt.timezone.utc))
        desc = f"{post.get('description', '')} (원문: {post['source_url']})"
        items_xml.append(
            f"""    <item>
      <title>{xml_escape(post["title"])}</title>
      <link>{xml_escape(loc)}</link>
      <guid>{xml_escape(loc)}</guid>
      <pubDate>{xml_escape(pub_rfc)}</pubDate>
      <description>{xml_escape(desc)}</description>
    </item>"""
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n'
        "  <channel>\n"
        f"    <title>{xml_escape(config['site_title'])}</title>\n"
        f"    <link>{xml_escape(base + '/')}</link>\n"
        f"    <description>{xml_escape(config['site_description'])}</description>\n"
        "    <language>ko</language>\n"
        + "\n".join(items_xml)
        + "\n  </channel>\n</rss>\n"
    )


def build_llms_txt(posts: list[dict], site_url: str, config: dict) -> str:
    """Generate /llms.txt for AI answer/generative engines (GEO)."""
    base = site_url or "https://example.github.io/gungri-note-pages"
    lines = [
        f"# {config['site_title']}",
        "",
        f"> {config['site_description']}",
        "",
        f"- 원본 네이버 블로그: {to_mobile_naver_url(config['naver_blog_url'])}",
        f"- 전체 원문 목차: {base}/directory.html",
        f"- RSS 피드: {base}/rss.xml",
        f"- 사이트맵: {base}/sitemap.xml",
        "",
        "## 게시물 목록",
    ]
    if not posts:
        lines.append("- (아직 동기화된 게시물이 없습니다.)")
    else:
        for post in posts:
            url = f"{base}/posts/{post['id']}.html"
            summary = post.get("answer_summary") or post.get("description", "")
            lines.append(
                f"- [{post['title']}]({url}) ({post.get('published_at', '')}): {summary} | 원문: {post['source_url']}"
            )
    return "\n".join(lines) + "\n"


def build_robots(site_url: str) -> str:
    base = site_url or "https://example.github.io/gungri-note-pages"
    # Explicitly allow standard search engines and AI search/citation crawlers for SEO/AEO/GEO.
    return (
        "User-agent: *\nAllow: /\n\n"
        "User-agent: Googlebot\nAllow: /\n\n"
        "User-agent: Google-Extended\nAllow: /\n\n"
        "User-agent: OAI-SearchBot\nAllow: /\n\n"
        "User-agent: GPTBot\nAllow: /\n\n"
        "User-agent: PerplexityBot\nAllow: /\n\n"
        "User-agent: ClaudeBot\nAllow: /\n\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )


def main() -> int:
    config = load_config()
    site_url = normalize_site_url(os.environ.get("SITE_URL", ""))
    google_verification = os.environ.get("GOOGLE_SITE_VERIFICATION", "").strip()
    posts = load_posts()

    OUT_POSTS_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "style.css").write_text(STYLE_CSS, encoding="utf-8")
    (OUT_DIR / "index.html").write_text(
        render_index_page(posts, site_url, config, google_verification), encoding="utf-8"
    )
    (OUT_DIR / "directory.html").write_text(
        render_directory_page(posts, site_url, config, google_verification), encoding="utf-8"
    )

    for post in posts:
        (OUT_POSTS_DIR / f"{post['id']}.html").write_text(
            render_post_page(post, site_url, config, google_verification), encoding="utf-8"
        )

    (OUT_DIR / "sitemap.xml").write_text(build_sitemap(posts, site_url), encoding="utf-8")
    (OUT_DIR / "rss.xml").write_text(build_rss(posts, site_url, config), encoding="utf-8")
    (OUT_DIR / "llms.txt").write_text(build_llms_txt(posts, site_url, config), encoding="utf-8")
    (OUT_DIR / "robots.txt").write_text(build_robots(site_url), encoding="utf-8")
    (OUT_DIR / ".nojekyll").write_text("", encoding="utf-8")

    print(f"Built site into {OUT_DIR} with {len(posts)} post(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
