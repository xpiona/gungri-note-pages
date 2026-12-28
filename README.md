# 궁리노트 자동 구글 SEO 아카이브 (GitHub Pages)

네이버 블로그(`https://blog.naver.com/gungri_note`)에 새 글이 올라오면 **GitHub Actions가 자동으로 감지 → Gemini API로 구글 SEO용 재작성 → GitHub Pages 자동 발행 → `sitemap.xml` / `rss.xml` 갱신**까지 처리하는 완전 자동 파이프라인입니다.

> 모든 게시물에는 **네이버 블로그 원문 링크**가 필수로 포함됩니다.

## SEO · AEO · GEO 적용 내역
- **SEO (구글 검색 최적화):** 시맨틱 HTML5, `canonical`, Open Graph / Twitter Card, `BlogPosting` & `BreadcrumbList` JSON-LD, `sitemap.xml`, `rss.xml`, `robots.txt`
- **AEO (답변엔진 / AI Overview 최적화):** 글 최상단 **핵심 요약(`answer_summary`)** 박스, 정보형·질문형 H2 소제목, **자주 묻는 질문(`FAQ`)** 섹션 + `FAQPage` JSON-LD 자동 생성
- **GEO (생성형 AI 검색 인용 최적화):** **`/llms.txt`** 자동 생성(전체 글·요약·원문 URL 인덱스), **`robots.txt`에서 AI 검색 크롤러 명시 허용**(`Google-Extended`, `OAI-SearchBot`, `GPTBot`, `PerplexityBot`, `ClaudeBot`), **`quick_facts` 표**, 원문 출처(`isBasedOn`) 명시

## 구조
- `scripts/sync_naver.py` — 네이버 RSS(`https://rss.blog.naver.com/gungri_note.xml`) 확인, 본문 추출, Gemini API로 SEO/AEO/GEO 구조화 재작성, `data/posts/*.json` 저장 (표준 라이브러리만 사용)
- `scripts/build_site.py` — 정적 HTML, `sitemap.xml`, `rss.xml`, `llms.txt`, `robots.txt` 생성 (`docs/`)
- `.github/workflows/sync-and-deploy.yml` — 매주 월·목 오전 9시(KST) 자동 실행 + 수동 실행 + GitHub Pages 배포
- `site_config.json` — 블로그 제목, 설명, 네이버 블로그 ID 설정

## 최초 1회 설정 방법

### 1. GitHub 저장소에 올리기
1. GitHub에서 새 저장소 생성 (예: `gungri-note-pages`, **Public** 권장 — 무료 GitHub Pages 사용)
2. 이 폴더의 파일들을 저장소 `main` 브랜치에 push (또는 업로드)

### 2. GitHub Secrets 등록
저장소 **Settings → Secrets and variables → Actions → New repository secret**에서 추가:
- `GEMINI_API_KEY`: [Google AI Studio](https://aistudio.google.com/apikey)에서 발급받은 무료 Gemini API 키
- `GOOGLE_SITE_VERIFICATION` *(선택)*: Google Search Console 소유권 확인용 HTML 메타 태그의 `content` 값

### 3. GitHub Pages 켜기
저장소 **Settings → Pages → Build and deployment → Source**를 **`GitHub Actions`**로 선택

### 4. 첫 실행 & 구글 서치콘솔 등록
1. 저장소 **Actions** 탭 → **Sync Naver Blog & Deploy GitHub Pages** → **Run workflow** 클릭
2. 배포 완료 후 생성된 주소(`https://<GitHub아이디>.github.io/<저장소명>/`)를 [Google Search Console](https://search.google.com/search-console)에 등록
3. 서치콘솔 **Sitemaps** 메뉴에 아래 두 개 제출:
   - `sitemap.xml`
   - `rss.xml`

이후에는 네이버 블로그에 글만 발행하면 **자동으로 재작성·배포·구글 색인**됩니다.

## 로컬 테스트
```bash
python scripts/build_site.py
```
`GEMINI_API_KEY`가 없으면 원문 요약 fallback 모드로 동작하며, 키를 설정하면 Gemini API로 재작성합니다.
