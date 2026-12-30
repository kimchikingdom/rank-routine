# 랭크 루틴 (Rank Routine)

**AI 6곳이 매주 뽑은 GenRank.com 순위 1~7위를 일요일부터 토요일까지 하나씩 배치해, 이번 주의 작은 선택을 미리 정해 두는 주간 루틴 플래너.**

- 배포 주소: <https://kimchikingdom.github.io/rank-routine/>
- 만든 것: 커피·점심·볼거리 같은 매주 반복되는 고민을 GenRank.com 주간 순위로 대신 정해 주고, 해낸 날에는 도장을 찍는 정적 웹 앱.
- 출처: **출처: GenRank.com** (화면 곳곳과 바닥글에 표기)

## 무엇을 하나요

1. **슬롯 고르기** — 16가지 루틴 칸(커피, 점심, 빵, 간식, 한 잔, 간편식, 아이스크림, 차, K-드라마, 애니, 웹툰, 한국영화, 클래식, 팝, 공부 앱, 식물) 중 원하는 칸만 켭니다. 칸마다 GenRank.com 카테고리 하나가 붙습니다.
2. **7일 로테이션** — GenRank.com 주간 에디션은 일요일 00:00(KST)에 시작합니다. 그래서 일요일이 그 카테고리의 1위, 월요일이 2위, … 토요일이 7위입니다.
3. **오늘의 루틴** — 오늘 날짜의 몫만 크게 보여 줍니다. “해냈어요” 도장을 누르면 오늘 완료, 이번 주 진행(7일 × 슬롯 수)이 쌓입니다.
4. **바꾸기** — 그날 몫이 마음에 안 들면 10위 안의 다른 순위로 바꿉니다. 이번 주 다른 요일에 이미 배정된 순위는 건너뜁니다.
5. **근거와 원본** — 카테고리·브랜드·질문마다 따로 열리는 페이지에 이번 주 순위 1~10, 최근 8주 1주, 이번 주 상승, “AI 6곳 중 몇 곳이 답변에 언급했나”, 질문별 최근 4주 답변 등장 횟수가 있습니다.

개인 기록(슬롯·바꾸기·도장)은 서버가 아니라 브라우저의 `localStorage`에만 남습니다. 내 루틴 링크(`/?slots=coffee,lunch,kdrama`)를 복사해 친구에게 보낼 수 있습니다.

## GenRank.com API v2 경로

모든 순위·점수·이동·질문·답변 집계는 [GenRank.com API v2](https://www.genrank.com/data/api) 에서 읽습니다. 스크립트는 `scripts/fetch_data.py` 입니다.

| 경로 | 쓰는 곳 |
| --- | --- |
| `GET /categories/{key}/rankings?language=ko&limit=10` | 이번 주 순위 1~10위, 지난주 순위(`previous_rank`), 점수 |
| `GET /categories/{key}/history?language=ko&weeks=8&top=10` | 최근 8주 1위와 주별 순위, 연속 1위 주 수 |
| `GET /categories/{key}/matrix?language=ko&limit=10` | “AI 6곳 중 N곳이 답변에 언급” 계산 |
| `GET /categories/{key}/questions?language=ko&limit=8` | 카테고리가 AI 6곳에 묻는 질문 목록 |
| `GET /questions/{slug}/results?language=ko` | 질문별 최근 4주 답변 등장 횟수, 모델별 첫 추천 |
| `GET /models?language=ko` | AI 6곳 패널과 가중치 |
| `GET /runs?language=ko&weeks=1` | 주간 측정 상태 |

### 파생 계산 (지어낸 데이터 없음)

- **이동 ▲▼** = 지난주 순위 − 이번 주 순위 (`previous_rank`). 지난주에 없던 이름은 “신규”.
- **AI 6곳 중 N곳** = 매트릭스 응답의 6개 표면 중 최근 4주 답변에서 이 이름이 한 번 이상 나온 표면 수.
- **N주 연속 1위** = 히스토리 응답에서 최신 주부터 이어지는 1위 주 수.
- **새로 1위 / 가장 많이 오른 곳** = 지난주·이번 주 순위 비교.
- **질문 페이지의 등장 횟수** = 질문 결과 응답의 최근 4주 셀(mentions) 합과, 답변에 포함한 표면 수.

## 저장·갱신 (응답 캐시)

- `scripts/fetch_data.py` 가 위 응답을 읽어 `data/snapshot.json` 에 저장합니다. 사이트는 이 스냅샷으로 정적 HTML을 만듭니다.
- **API 키는 저장소에 없습니다.** 키는 실행하는 사람(또는 에이전트)의 비밀 보관함/환경변수 `GENRANK_API_KEY` 로만 넘어가며, 화면·HTML·스냅샷 어디에도 들어가지 않습니다.
- 매주 월요일 00:20 KST(일요일 15:20 UTC)에 새 에디션을 읽어 `docs/` 와 `data/snapshot.json` 을 다시 만들고 커밋합니다. 그사이 방문자는 저장해 둔 응답으로 응답합니다.
- 이 저장소를 포크해 GitHub Actions로 돌리려면 `scripts/workflow/build.yml.example` 을 `.github/workflows/build.yml` 로 복사하고 저장소 비밀값에 `GENRANK_API_KEY` 를 넣으면 됩니다(이 저장소 자체의 주간 갱신은 별도 예약 작업이 같은 일을 합니다).
- 한 주 동안 API 응답은 바뀌지 않으므로 빈도를 줄이고, 전체 지수가 아니라 이 앱이 쓰는 16개 카테고리와 상위권만 읽습니다(전체 지수 재배포 없음).
- `data/raw/` 는 개발 중 응답 캐시이며 저장소에 커밋하지 않습니다.

## 폴더 구조

```
scripts/
  config.py        슬롯 16종(제목·GenRank 카테고리 key)
  fetch_data.py    GenRank API v2 → data/snapshot.json
  derive.py        순위 이동·연속 1위·로테이션·하이라이트 계산 (순수 함수)
  build_site.py    snapshot → docs/ (HTML 227쪽, OG 이미지, sitemap)
  assets/          style.css · app.js · favicon.svg
  templates/       base / index / categories / category / brand / question / about / 404
  tests/           pytest
data/snapshot.json 이번 주 캐시 (API 응답에서 추린 것)
docs/              정적 빌드 산출물 (GitHub Pages 가 이 폴더를 배포)
```

## 직접 실행하기

```bash
# 1) 의존성
pip install requests jinja2 pillow pytest

# 2) (선택) 새 데이터 읽기 — 환경변수로만 키를 받는다
export GENRANK_API_KEY=...        # 저장소·채팅·로그에 남기지 않는다
python scripts/fetch_data.py      # data/snapshot.json 갱신 (분당 30회 한도 지킴)

# 3) 정적 사이트 빌드
python scripts/build_site.py      # docs/ 생성

# 4) 테스트
pytest scripts/tests -q

# 5) 미리보기
python -m http.server 8000 -d docs
```

## 검색 노출

- 정적 생성: 모든 순위·이름·설명이 첫 HTML에 들어 있습니다.
- 페이지마다 그 내용에 맞는 `<title>`, `meta description`, `og:image`(1200×630 PNG), canonical.
- 브랜드(`/b/{slug}/`) · 카테고리(`/c/{key}/`) · 질문(`/q/{slug}/`) 마다 따로 열리는 주소, `sitemap.xml`, `robots.txt`(차단 없음).
- OG 이미지는 `scripts/build_site.py` 가 같은 스냅샷으로 생성합니다(Noto Serif/Sans KR, SIL OFL).

## 출처와 라이선스

- 데이터: **출처: GenRank.com** — AI 6곳이 같은 질문에 답한 내용에서 이름이 나온 정도를 점수로 만든 순위입니다. 점수는 같은 주·같은 카테고리 안에서만 비교합니다.
- AI가 추천한 순위를 품질이나 판매 순위처럼 말하지 않습니다.
- 글꼴: Noto Sans KR, Noto Serif KR (Google Fonts, SIL Open Font License 1.1)
- 코드: MIT License (`LICENSE`)
- 이 저장소는 GenRank.com 공모전(2027) 개발 트랙 출품작입니다.

## 시연 영상

- 1920×1080 · 89초 · 한국어 나레이션: `downloads/랭크루틴_시연영상_1080p.mp4` (YouTube 공개 업로드)
