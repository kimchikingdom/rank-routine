# 랭크 루틴 — AI 6곳 눈치 게임 (5라운드 블라인드 예측)

GenRank.com이 AI 6곳에 실제로 묻는 질문 48개(16개 주제 × 3개)에서 5문제를 골라, 내가 먼저 **“AI가 1순위로 꼽았을 이름”**을 찍는 블라인드 예측 게임입니다. 한 번 탭하면 그 자리에서 **AI 6곳의 실제 1순위 분포와 GenRank.com 공식 1위**가 공개되고, 5라운드 뒤에는 **나와 가장 닮은/가장 다른 AI 모델·편향 진단·결과 카드 PNG·친구 도전장(`?r=`)·다음 주 `.ics`·위키백과 요약**이 이어집니다. 질문 48개 중 **32개(66.7%)에서 공식 1위는 AI 6곳 어느 곳의 1순위도 아니었습니다.**

> **GenRank.com API v2 호출 코드: [`genrank_api.py`](https://github.com/kimchikingdom/rank-routine/blob/main/genrank_api.py) (저장소 최상위)** — `requests`로 `https://www.genrank.com/api/v2`를 부르고 `Authorization: Bearer $GENRANK_API_KEY`로 인증합니다. 쓰는 경로: `GET /categories/{key}/rankings` · `GET /categories/{key}/history` · `GET /categories/{key}/matrix` · `GET /categories/{key}/questions` · `GET /questions/{slug}/results` · `GET /models` · `GET /runs`.
>
> **실행 방법(요약)** — `pip install requests jinja2 pillow pytest` → `python scripts/build_site.py` → `python -m http.server 8000 -d docs` → <http://localhost:8000/>. 새 데이터를 읽을 때만 `GENRANK_API_KEY=... python scripts/fetch_data.py` (키는 환경변수로만). 자세한 절차는 아래 **실행 방법** 절.
>
> 배포 주소: <https://kimchikingdom.github.io/rank-routine/> · 데이터 발견: <https://kimchikingdom.github.io/rank-routine/insights/> · **출처: GenRank.com**

| 휴대폰 390×844 — 첫 화면(1라운드) | 데스크톱 1280×720 — 첫 화면 |
| --- | --- |
| ![휴대폰 홈 첫 화면](screenshots/home-mobile-390x844.png) | ![데스크톱 홈](screenshots/home-desktop-1280x720.png) |
| ![휴대폰 공개(리빌)](screenshots/reveal-mobile-390x844.png) | ![휴대폰 결과](screenshots/result-mobile-390x844.png) |
| ![데스크톱 결과](screenshots/result-desktop-1280x720.png) | ![결과 카드 PNG](screenshots/result-card-1080x1350.png) |
| ![휴대폰 카테고리](screenshots/category-mobile-390x844.png) | ![데스크톱 카테고리](screenshots/category-desktop-1280x720.png) |
| ![데스크톱 데이터 발견](screenshots/insights-desktop-1280x720.png) | ![휴대폰 데이터 발견](screenshots/insights-mobile-390x844.png) |

---

## 무엇을 하나요

1. **첫 화면에서 바로 1라운드** — 소개 문단 없이 질문과 선택지 3~4개가 먼저 나옵니다. AI 1순위가 3곳 이상으로 뚜렷한 질문 중 서로 다른 주제 5개를 오늘의 seed(YYYYMMDD)로 고르고, 선택지 순서는 seed 해시(FNV-1a)만큼 돌려 정답 위치 편향을 없앱니다. 하루가 지나면 같은 날짜 seed 로 다른 5문제가 나옵니다.
2. **선택 → 즉시 공개(리빌)** — 내가 고른 이름과 AI 6곳의 실제 1순위 표가 이름별 막대(득표/응답 수)로, 각 표가 어느 AI 모델의 것인지 모델 칩으로 보입니다. 같은 자리에서 GenRank.com 공식 1위도 공개합니다. “정작 GenRank.com 1위 ○○는 AI 6곳 중 0곳의 1순위에도 없었습니다”가 핵심 장면입니다. 효과음(Web Audio, 끄기 토글)·진동(지원 기기)이 있고 `prefers-reduced-motion`에서 움직임을 줄입니다.
3. **5라운드 결과 = 나의 AI 궁합·편향 진단** — 라운드마다 내 선택과 각 AI 모델의 1순위가 같은 횟수를 세어 **나와 가장 닮은 AI 모델**과 **가장 다른 AI 모델**을 보여 줍니다(동률 표시). 공식 1위 선택 횟수, AI 다수 적중 횟수, AI·공식 1위가 갈린 라운드 적중 횟수로 “AI 눈치 백단 / 공식 1위 신봉자 / 역주행 예언가 …” 같은 진단을 냅니다. 모든 숫자는 방금 플레이한 선택과 스냅샷에서만 계산합니다.
4. **결과 카드 PNG 저장** — 1080×1350 캔버스에 진단·점수·모델 궁합·편향 막대·5라운드 되짚기를 그려 `rank-routine-game-YYYY-MM-DD.png`로 내려받습니다(외부 라이브러리 없이 브라우저 `canvas.toBlob`).
5. **친구 도전장 링크(`?r=`) — 같은 5문제로 겨루기** — 결과 화면에서 `?r=seed-선택5자리` 링크를 복사합니다. 링크를 연 사람은 같은 seed·같은 문제·같은 선택지 순서로 플레이하고, 시작 배너에 친구 점수(예: 3/5)가 떠서 나와 비교합니다.
6. **외부 데이터·기능 연결** — 결과 화면이 한국어 위키백과 REST API(`ko.wikipedia.org`)에서 정답 이름의 요약과 대표 이미지를 불러옵니다. 문서가 없는 이름은 `opensearch`로 먼저 확인해 404 없이 검색 링크로 대체하고, 동음이의 문서(예: 명량 → 명량 (영화))는 다음 후보를 골라 읽습니다. Google 검색·네이버 검색, 음식·외식 주제는 네이버 지도 검색 링크도 붙습니다. **다음 주 새 문제 알림은 RFC 5545 `.ics`**(`buildIcs`, 75옥텟 줄 접기·CRLF)로 내려받아 폰 캘린더에 넣습니다.
7. **질문 48개는 각각 따로 열리는 주소** — `/q/{질문-slug}/` 정적 HTML 페이지마다 고유 `<title>`·설명·canonical·OG 이미지가 있고 `sitemap.xml`에 들어갑니다. 홈의 “질문 48개 — 각각 따로 열리는 주소” 목록에서 48개 `/q/…/` 링크를 한눈에 봅니다. 관계없는 주소로 들어와도 질문을 그대로 열 수 있습니다.
8. **주변 페이지** — `/c/{key}/`(주제별 순위 1~10·최근 8주 1위·질문 3개), `/b/{slug}/`(브랜드), `/q/{slug}/`(질문), `/insights/`(이번 주 데이터 발견), `/about/`(계산·디자인·안정성).

개인 기록(게임 결과 20개, 최고 점수, 소리 설정)은 서버로 보내지 않고 브라우저의 `localStorage`(`rank-routine:v3`)에만 남습니다. 모르는 `?q=`·`?c=`·`?r=` 값, 오프라인, 빈 결과, 느린 응답, 오류는 모두 화면 안내로 알립니다.

## 데이터에서 찾은 의외의 사실 (근거·링크 포함)

모든 숫자는 `data/snapshot.json`의 GenRank.com API v2 응답(`rankings`, `history`, `matrix`, `questions`, `question_results`)만으로 계산했습니다. 지어낸 값은 없고, 각 숫자 옆에 GenRank.com 원문 링크가 있습니다.

1. **질문 48개 중 32개(66.7%)에서, 이번 주 공식 1위는 AI 6곳 어느 곳의 1순위도 아니었다.**  
   질문 결과 `model_picks[].picks[0]`(모델별 1순위)을 세어 같은 주제 `rankings[0]`과 비교했습니다. 공식 1위가 1순위 표를 하나라도 받은 질문은 16개뿐입니다. 다른 이름이 과반 이상 1순위를 가져간 “뒤집힘” 질문은 **19개**, AI 5곳 이상이 서로 다른 이름을 1순위로 꼽은 질문은 **8개**입니다. 게임의 마지막 라운드 공개 장면도 이 사실에서 나옵니다.  
   근거: [데이터 발견 페이지](https://kimchikingdom.github.io/rank-routine/insights/)의 “질문이 1위를 뒤집는다” 표 48행 · 예: [GenRank.com 한국 영화 순위](https://www.genrank.com/ko-kr/w/2026-53/c/content-film-korean) · [질문 “천만 관객 넘은 한국 영화 뭐 있어?”](https://www.genrank.com/ko-kr/q/film-korean-best-general)
2. **같은 카테고리, 질문만 바꿨더니 AI 6곳이 만장일치로 다른 이름을 꼽았다 — 한국 영화.**  
   “국제적으로 인정받은 한국 영화는?” → **6곳 모두 기생충**. “천만 관객 넘은 한국 영화 뭐 있어?” → **6곳 모두 명량**(공식 1위 기생충은 0곳). “역대 최고의 한국 영화는?” → 하녀 2 · 명량 2 · 버닝 1 · 기생충 1로 갈렸습니다.  
   근거: [질문 “천만 관객 넘은 한국 영화 뭐 있어?”](https://www.genrank.com/ko-kr/q/film-korean-best-general) · [질문 “국제적으로 인정받은 한국 영화는?”](https://www.genrank.com/ko-kr/q/korean-movies-internationally-acclaimed-ko) · [질문 “역대 최고의 한국 영화는?”](https://www.genrank.com/ko-kr/q/korean-films-all-time-ko) · [한국 영화 순위](https://www.genrank.com/ko-kr/c/content-film-korean)
3. **클래식 1위 모차르트는 “입문자에게” 질문엔 6곳 중 4곳, “역대 최고” 질문엔 1곳.**  
   “역대 최고의 클래식 작곡가는 누구인가?” → **5곳이 바흐**, 모차르트는 1곳. “입문자에게 추천할 클래식 작곡가는?” → **4곳이 모차르트**, 비발디 2곳. 같은 주제 1위가 질문에 따라 4표와 1표를 오갑니다.  
   근거: [질문 “역대 최고의 클래식 작곡가는 누구인가?”](https://www.genrank.com/ko-kr/q/greatest-classical-composers-all-time-ko) · [질문 “입문자에게 추천할 클래식 작곡가는?”](https://www.genrank.com/ko-kr/q/classical-composers-newcomers-ko) · [클래식 순위](https://www.genrank.com/ko-kr/c/content-music-classical)
4. **팝 1위 Taylor Swift는 “영향력” 질문엔 6곳 만장일치, “한국에서 인기” 질문엔 0곳.**  
   “오늘날 가장 영향력 있는 팝 스타는?” → **6곳 모두 Taylor Swift**. “한국에서 인기 많은 팝 가수 누구야?” → **방탄소년단 4곳**, Bruno Mars 2곳, Taylor Swift는 0곳.  
   근거: [질문 “한국에서 인기 많은 팝 가수 누구야?”](https://www.genrank.com/ko-kr/q/music-pop-best-general) · [질문 “오늘날 가장 영향력 있는 팝 스타는?”](https://www.genrank.com/ko-kr/q/pop-stars-influential-today-ko) · [팝 아티스트 순위](https://www.genrank.com/ko-kr/c/content-music-pop)

보조 발견(같은 스냅샷에서 계산): AI 6곳 만장일치 95/160곳(59.4%) · 이번 주 급상승 1위 CU 23→8위(▲15) · 8주 연속 1위 카테고리 5곳 · 1·2위 점수 차 최소 커피 0.04점 / 최대 언어 학습 앱 157.1점 · 질문 하나에 6곳 모두 다른 1순위를 꼽은 질문 8개.

## 화면 안정성 — 빈 결과 · 느린 응답 · API 오류를 화면에서 알립니다

페이지를 열면 첫 HTML의 저장된 스냅샷으로 1라운드를 즉시 그리고, 같은 사이트의 `docs/data/week.json`을 `fetch(..., {cache:"no-store"})`로 다시 읽어 최신 측정을 확인합니다(`scripts/assets/app.js`의 `loadWeek`).

| 상태 | 언제 | 화면에서 보이는 것 |
| --- | --- | --- |
| **느린 응답** | `data/week.json` 응답이 **1.2초**를 넘김 | 상태줄이 “응답이 느립니다 — 저장된 스냅샷으로 먼저 보여드리는 중”으로 바뀌고 `.notice-slow` 배너 표시. 게임은 저장본으로 바로 진행 |
| **API·네트워크 오류** | **6초** 시간 초과(`AbortController`), HTTP 4xx/5xx, 네트워크 끊김 | “최신 데이터를 불러오지 못했어요 (응답 시간 초과(6초) / HTTP 500 / 네트워크 오류)” 패널 + **다시 시도** 버튼(`data-action="retry-fetch"`) + GenRank.com 링크. 저장본으로 계속 게임 |
| **빈 결과** | 응답 카드 배열이 비었거나 JSON이 잘못됨 | “이번 주 질문 카드가 비어 있어요” 또는 오류 패널(잘못된 형식) + 다시 시도 버튼. 첫 HTML에 내장된 데이터가 없으면 같은 자리에 빈 결과 안내 |
| **오프라인** | `navigator.onLine === false` / `offline` 이벤트 | “인터넷에 연결되어 있지 않아요” 배너, 저장본으로 게임 계속, 위키 요약은 검색 링크로 대체. 온라인으로 돌아오면 자동으로 다시 확인 |
| **모르는 주소 값** | `?q=`·`?c=`·`?r=`에 없는 값 | “주소의 질문/주제/도전장 값을 알아볼 수 없어 오늘의 5문제로 시작했어요” 배너 후 첫 라운드 표시 |
| **새 주차** | 다시 읽은 `week_start`가 내장 값보다 새로움 | 문제를 새 주차로 갈아 끼우고 “새 주차(YYYY-MM-DD) 측정을 불러와 갱신했습니다” 배너. 새 주차가 아직 안 올라왔으면 “아직 반영되지 않았습니다” 안내 |

서버 쪽(`genrank_api.py`): 타임아웃 30초, 분당 한도 준수, 네트워크 오류·HTTP 429/5xx에 2s→4s→8s 지수 백오프(`Retry-After` 존중), 401/403은 `GenRankAuthError`, 404·기타는 `GenRankAPIError`, 빈 응답(`{}`·`[]`)·잘못된 JSON은 `GenRankEmptyResultError`, `write_snapshot()` 원자적 저장·`read_snapshot()` 검증.

## 실행 방법

```bash
# 1) 의존성 (Python 3.10+)
pip install requests jinja2 pillow pytest

# 2) 저장된 스냅샷(data/snapshot.json)으로 정적 사이트 빌드 → docs/
python scripts/build_site.py

# 3) 테스트 + 브라우저 코드 동작 점검
pytest scripts/tests -q
python scripts/tests/js_harness_check.py

# 4) 미리보기 (정적 서버)
python -m http.server 8000 -d docs
# → http://localhost:8000/ , http://localhost:8000/insights/ , http://localhost:8000/c/products-food-coffee/

# 5) (선택) GenRank.com API에서 새 데이터 읽기 — 키는 환경변수로만, 저장소에 적지 않는다
export GENRANK_API_KEY=...
python genrank_api.py --check      # GET /models 로 연결·인증 확인
python scripts/fetch_data.py       # 16개 주제 순위·히스토리·매트릭스·질문·질문 결과 → data/snapshot.json
python scripts/weekly_update.py    # 새 주차(일요일 00:00 KST)일 때만 다시 읽고 docs/ 재빌드
python scripts/fetch_site_audit.py # (선택) 상위 브랜드 공식 사이트의 AI 크롤러 개방 현황 → data/site_audit.json
```

`docs/data/week.json`은 `build_site.py`가 만들고, 페이지의 “최신 측정 확인”이 이 파일을 다시 읽습니다.

## 사용한 GenRank.com API 경로

호출 코드는 저장소 최상위 **`genrank_api.py`** (`GenRankClient`) 한 곳에 있고, `scripts/fetch_data.py`가 이를 import해 스냅샷으로 정리합니다. 키는 환경변수 `GENRANK_API_KEY`로만 받습니다.

| 경로 | 쓰는 곳 |
| --- | --- |
| `GET /categories/{key}/rankings?language=ko&limit=10` | 이번 주 순위 1~10위, 점수, 지난주 순위 → 게임 선택지의 **공식 1위** 후보 |
| `GET /categories/{key}/history?language=ko&weeks=8&top=10` | 최근 8주 1위·주별 순위 → 연속 1위, 8주 기록 |
| `GET /categories/{key}/matrix?language=ko&limit=10` | AI 6곳 중 N곳 언급(만장일치·의견 갈림) |
| `GET /categories/{key}/questions?language=ko&limit=8` | 카테고리가 AI 6곳에 묻는 질문 목록 |
| `GET /questions/{slug}/results?language=ko` | 질문별 최근 4주 집계와 **모델별 1순위 추천**(`model_picks`) → 게임의 **AI 1순위 분포·모델별 궁합** |
| `GET /models?language=ko` · `GET /runs?language=ko&weeks=1` | AI 6곳 패널과 주간 측정 상태 |

GenRank.com 원문 링크는 실제 페이지에서 확인한 패턴만 씁니다: 카테고리 `/ko-kr/c/{key}` · 브랜드 `/ko-kr/e/{URL 인코딩 slug}` · 질문 `/ko-kr/q/{slug}` · 주간 에디션 `/ko-kr/w/{YYYY-NN}/c/{key}`.

### 응답 캐시와 주간 자동 갱신

- **저장**: `genrank_api.GenRankClient`가 응답을 `data/raw/`에 요청별 JSON으로 캐시하고(한 주 동안 재사용), `scripts/fetch_data.py`가 `data/snapshot.json`으로, `build_site.py`가 `docs/data/week.json`으로 저장합니다. 화면은 저장본으로 먼저 그리고, 새 주차가 나오면 다시 읽습니다.
- **주간 갱신**: `scripts/weekly_update.py` — KST 기준 새 주간(일요일 00:00 시작)이면 API에서 다시 읽어 스냅샷을 바꾸고 `docs/`를 재빌드합니다. 이미 이번 주 스냅샷이 있으면 API를 부르지 않고, 갱신 실패 시 저장 스냅샷을 유지합니다(종료 코드 1). `scripts/workflow/build.yml.example`을 `.github/workflows/build.yml`로 복사하고 저장소 비밀값 `GENRANK_API_KEY`를 넣으면 매주 일요일 15:20 UTC(월요일 00:20 KST)에 같은 일을 합니다.
- **브라우저 쪽 갱신**: 페이지를 열 때마다 `data/week.json?t=…`을 캐시 무시로 다시 읽어 `week_start`를 비교합니다. 더 새 주차면 문제·주제·주차 표기를 갈아 끼우고(새 주차 알림), 지금 시각이 속한 주가 저장 주차보다 앞서면 “아직 반영되지 않았습니다” 안내를 띄웁니다.
- 한 주 동안 API 응답은 바뀌지 않으므로 전체 지수를 받지 않고 이 앱이 쓰는 16개 카테고리·질문·상위권만 읽습니다.

## 디자인 — 이 서비스를 위해 정한 것 (흔한 AI 디자인을 쓰지 않습니다)

- **색 4가지 고체색만**: 종이 `#f3ecdf` · 먹 `#1a1713` · 주홍 `#c63f23`(강조·빗나감) · 소나무 `#1f4a44`(적중·공식 1위). 선 `#d2c5ad`·`#a89a82`.
  - **쓰지 않은 것**: 그라데이션 0개(테스트가 `linear-gradient` 부재를 검사), 보라·파랑 계열 0개, 빛나는 유리 상자 0개, 이모지 아이콘 0개, 왼쪽 색 띠 카드 0개, 비슷한 카드·숫자 상자 격자 없음.
- **인라인 핵심 CSS**: 홈 `docs/index.html`의 `<style id="rr-home-style">` 안에 `scripts/assets/home.css` 전체(색·타이포·모바일 `@media`·게임·결과 규칙)를 그대로 넣었습니다. 외부 CSS(`assets/style.css`)를 읽지 않아도 첫 화면 게임과 결과가 그대로 보입니다. HTML 주석에도 모바일 배치 규칙을 적어 두었습니다.
- **글꼴**: 제목 Noto Serif KR 900/700, 본문 Noto Sans KR 400/500/700, 라운드·점수는 시스템 고정폭(`--mono`). 크기 계단 11.5 → 13.5 → 15.5 → 18 → 22 → clamp.
- **여백**: 4px 눈금. 좌우 16px(휴대폰) → 28px(760px 이상). 선택지 버튼 높이 58px(휴대폰)·68px(넓은 화면), 모든 버튼 터치 영역 44px 이상.
- **휴대폰 우선(mobile-first)**: 기본 규칙이 390×844 한 손 조작용, `@media (min-width: 760px)`에서 선택지 2열·넓은 여백, `@media (max-width: 380px)`에서 작은 화면 보정, `prefers-reduced-motion`에서 전환을 끕니다.
- **첫 화면 정보 순서**: 1라운드 질문(무엇) → 선택지(즉시 행동) → 선택 즉시 AI 분포·공식 1위 공개(놀라움) → 결과·다음 행동(궁합·편향·PNG·도전장·.ics·위키·검색·지도) → 아래쪽에 48개 질문 표·개별 주소(검색 노출).
- **실제 화면 캡처**: `screenshots/home-mobile-390x844.png` · `home-desktop-1280x720.png` · `reveal-mobile-390x844.png` · `result-mobile-390x844.png` · `result-desktop-1280x720.png` · `result-card-1080x1350.png` · `category-mobile-390x844.png` · `category-desktop-1280x720.png` · `insights-mobile-390x844.png` · `insights-desktop-1280x720.png` — 배포된 GitHub Pages를 실제로 열어 캡처했습니다.

## 게임 규칙과 공유

- **5라운드 고르기**: `scripts/derive.py`의 `game_rounds()`와 `app.js`의 `buildRoundIds()`가 같은 FNV-1a 해시로 같은 5문제를 고릅니다(주제 5개가 서로 다르게). 오늘 seed는 KST 날짜 `YYYYMMDD`, 도전장은 `?r=seed-선택5자리`.
- **선택지**: AI 1순위 득표 상위 3개 + GenRank.com 공식 1위(빠졌으면 추가), 3개 미만이면 그 주제 순위 2~4위로 채워 항상 3~4개. 순서는 `seed|문제id` 해시만큼 회전합니다. 공개 막대는 선택지 밖의 1순위 표까지 모두 보여 합이 응답 수와 같습니다.
- **AI 다수 정답**: 그 라운드에서 AI 1순위 표를 가장 많이 받은 이름. 공식 1위와 같으면 “더블 정답”, 다르면 각각 따로 표시합니다.
- **모델 궁합**: 모델별 `(내 선택 == 모델 1순위인 라운드 수) / (그 모델이 1순위를 꼽은 라운드 수)`. 응답하지 않은 모델은 분모에서 빠집니다. 동률이면 “동률”이라고 표시합니다.
- **.ics**: 다음 주 새 문제 알림은 `data.week.nextEdition`(일요일 00:00 KST) 종일 일정으로 `rank-routine-next-YYYY-MM-DD.ics`가 됩니다. 이번 주 질문 7장 달력 `docs/flip-week.ics`도 그대로 있습니다.
- **기록**: 게임 결과는 `localStorage`의 `rank-routine:v3`에 최근 20개·최고 점수·소리 설정만 남습니다. 서버로 보내지 않습니다.

## 폴더 구조

```
genrank_api.py        ★ GenRank.com API v2 클라이언트 (저장소 최상위 · 단일 소스)
scripts/
  config.py           16개 주제(짧은 이름·GenRank 카테고리 key)
  fetch_data.py       genrank_api → data/snapshot.json
  fetch_site_audit.py (선택) /entities/{id}/overview → data/site_audit.json
  weekly_update.py    주간 갱신 (새 주차일 때만 다시 읽고 빌드)
  derive.py           이동·연속 1위·인사이트·질문 뒤집기 + 게임(fnv1a, game_rounds, game_question_cards)·.ics
  build_site.py       snapshot → docs/ (HTML 228쪽, OG 이미지, data/week.json, flip-week.ics, sitemap)
  assets/             home.css(홈 인라인) · style.css(하위 페이지) · app.js(5라운드 게임) · favicon.svg
  templates/          base / index / categories / category / brand / question / insights / about / 404
  tests/              pytest (67개) · js_harness_check.py (app.js 5라운드·오류 상태 점검)
data/snapshot.json    이번 주 캐시 (API 응답에서 추린 것)
data/site_audit.json  (선택) 상위 브랜드 공식 사이트 AI 크롤러 개방 현황
docs/                 정적 빌드 산출물 (GitHub Pages 가 이 폴더를 배포)
screenshots/          실제 배포 화면 캡처 (휴대폰 390×844·데스크톱 1280×720·결과 카드 1080×1350)
```

## 검색 노출

- 정적 생성: 질문 48개·1순위·공식 1위·16개 주제 1위·설명이 첫 HTML에 들어 있습니다.
- 페이지마다 내용에 맞는 `<title>`, `meta description`, `og:image`(1200×630 PNG), canonical.
- **질문마다 독립 주소**: `/q/{slug}/index.html` 48쪽 — 홈의 “질문 48개 · 각각 따로 열리는 주소” 목록과 48행 표에서 모두 링크합니다.
- 브랜드 `/b/{slug}/` · 카테고리 `/c/{key}/` · 질문 `/q/{slug}/` · 데이터 발견 `/insights/` · 소개 `/about/` · `sitemap.xml` · `robots.txt`(차단 없음), `noindex` 없음.
- `.ics`(`flip-week.ics`)·`data/week.json`도 정적 파일로 제공합니다.

## 출처와 라이선스

- 데이터: **출처: GenRank.com** — AI 6곳이 같은 질문에 답한 내용에서 이름이 나온 정도를 점수로 만든 순위입니다. 점수는 같은 주·같은 카테고리 안에서만 비교합니다. AI가 추천한 순위를 품질이나 판매 순위처럼 말하지 않습니다.
- 위키백과 요약·대표 이미지: 한국어 위키백과 REST API(`ko.wikipedia.org/api/rest_v1`), CC BY-SA 4.0.
- 글꼴: Noto Sans KR, Noto Serif KR (Google Fonts, SIL Open Font License 1.1)
- 코드: MIT License (`LICENSE`) · 이 저장소는 GenRank.com 공모전(2027) 개발 트랙 출품작입니다.
