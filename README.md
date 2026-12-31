# 랭크 루틴 (Rank Routine)

**AI 6곳이 매주 뽑은 GenRank.com 순위 1~7위를 일요일부터 토요일까지 하나씩 배치해, 이번 주의 작은 선택을 미리 정해 두는 주간 루틴 플래너.**

> **GenRank.com API v2 호출 코드: [`genrank_api.py`](https://github.com/kimchikingdom/rank-routine/blob/main/genrank_api.py) (저장소 최상위)** — `requests` 로 `https://www.genrank.com/api/v2` 를 부르고 `Authorization: Bearer $GENRANK_API_KEY` 로 인증합니다. 쓰는 엔드포인트: `GET /models` · `GET /runs` · `GET /categories/{key}/rankings` · `GET /categories/{key}/history` · `GET /categories/{key}/matrix` · `GET /categories/{key}/questions` · `GET /questions/{slug}/results`.
>
> - 배포 주소: <https://kimchikingdom.github.io/rank-routine/> · 데이터 발견: <https://kimchikingdom.github.io/rank-routine/insights/>
> - 출처: **출처: GenRank.com** (화면 곳곳과 바닥글에 표기)

| 모바일 390×844 | 데스크톱 1280×720 |
| --- | --- |
| ![모바일 홈](screenshots/home-mobile-390x844.png) | ![데스크톱 홈](screenshots/home-desktop-1280x720.png) |
| ![모바일 카테고리](screenshots/category-mobile-390x844.png) | ![데스크톱 데이터 발견](screenshots/insights-desktop-1280x720.png) |

## 무엇을 하나요

1. **슬롯 고르기** — 16가지 루틴 칸(커피, 점심, 빵, 간식, 한 잔, 간편식, 아이스크림, 차, K-드라마, 애니, 웹툰, 한국영화, 클래식, 팝, 공부 앱, 식물) 중 원하는 칸만 켭니다. 칸마다 GenRank.com 카테고리 하나가 붙습니다.
2. **7일 로테이션** — GenRank.com 주간 에디션은 일요일 00:00(KST)에 시작합니다. 그래서 일요일이 그 카테고리의 1위, 월요일이 2위, … 토요일이 7위입니다.
3. **오늘의 루틴** — 오늘 날짜의 몫만 크게 보여 주고, 카드마다 바로 이어지는 네 가지 액션을 둡니다: **해냈어요 도장** · **다른 순위로 바꾸기** · **캘린더(.ics) 추가** · **GenRank.com 원문 보기**.
4. **바꾸기** — 그날 몫이 마음에 안 들면 10위 안의 다른 순위로 바꿉니다. 이번 주 다른 요일에 이미 배정된 순위는 건너뜁니다.
5. **캘린더(.ics)로 내보내기** — 오늘 카드의 `.ics`, 7일 칸의 `.ics`, “이번 주 7일 캘린더(.ics)로 저장” 버튼이 RFC 5545 종일 일정 파일을 만들어 외부 캘린더 앱에 넣을 수 있습니다. 기본 루틴은 정적 파일 [`docs/routine.ics`](docs/routine.ics) 로도 받습니다.
6. **도장 기록** — 해낸 날에 도장을 찍으면 브라우저 `localStorage` 에만 기록되어 **연속 달성일 · 최장 기록 · 최근 5주 히트맵**으로 보입니다.
7. **데이터 발견** — 이 서비스에서만 계산하는 다섯 가지 발견을 홈과 [`/insights/`](https://kimchikingdom.github.io/rank-routine/insights/) 에 정리합니다 (아래 참고).
8. **근거와 원본** — 홈 카드·7일 표·카테고리·브랜드·질문 화면의 모든 데이터 옆에 그 값이 나온 **GenRank.com 원문 페이지** 링크를 답니다.

개인 기록(슬롯·바꾸기·도장)은 서버가 아니라 브라우저의 `localStorage`에만 남습니다. 내 루틴 링크(`/?slots=coffee,lunch,kdrama`)를 복사해 친구에게 보낼 수 있고, 잘못된 `?slots=` 값·빈 데이터·오프라인 상태는 안내 배너로 알려 줍니다.

## 데이터 발견 (이 서비스에서만 보이는 사실)

모두 `data/snapshot.json` 의 GenRank.com API v2 응답(`rankings`, `history`, `matrix`, `questions`, `question_results`)만 계산한 값이며, 각 숫자 옆에 원문 링크가 있습니다.

- **AI 6곳 만장일치 vs 의견 갈림** — 상위 10위 160곳의 `surfaces / total_surfaces` 로 계산. 이번 주 95곳(59.4%)은 6곳 모두 언급(만장일치), 7곳(4.4%)은 3곳 이하만 언급(의견 갈림), 평균 합의도 90.4%. 가장 갈린 1위는 빵·성심당(6곳 중 4곳), 가장 단단한 합의는 한국 영화(상위 10곳 모두 만장일치).
- **이번 주 급상승** — `previous_rank − rank` 가 양수인 이름(예: 아이스크림 CU 23위→8위 ▲15).
- **장기 집권(연속 1위)** — `history` 최신 주부터 이어지는 1위 주 수. 8주 연속 1위 카테고리 5곳.
- **1·2위 초박빙 vs 독주** — 1위 점수 − 2위 점수. 커피는 스타벅스 79.18 vs 모모스커피 79.14로 **0.04점 차**, 언어 학습 앱은 듀오링고가 2위와 157.1점 차(1.96배).
- **질문 하나를 AI 6곳에 물으면** — 질문 결과의 `model_picks` 에서 6곳 모두 첫 추천을 꼽은 38개 질문 중 3개는 6곳이 같은 이름, 6개는 6곳이 모두 다른 이름을 1순위로 꼽았습니다.

## GenRank.com API v2 경로

모든 순위·점수·이동·질문·답변 집계는 [GenRank.com API v2](https://www.genrank.com/data/api) 에서 읽습니다. 호출 코드는 저장소 최상위 **`genrank_api.py`** (`GenRankClient`), 스냅샷 모양으로 정리하는 코드는 `scripts/fetch_data.py` 입니다.

| 경로 | 쓰는 곳 |
| --- | --- |
| `GET /categories/{key}/rankings?language=ko&limit=10` | 이번 주 순위 1~10위, 지난주 순위(`previous_rank`), 점수 |
| `GET /categories/{key}/history?language=ko&weeks=8&top=10` | 최근 8주 1위와 주별 순위, 연속 1위 주 수 |
| `GET /categories/{key}/matrix?language=ko&limit=10` | “AI 6곳 중 N곳이 답변에 언급”과 만장일치·의견 갈림 계산 |
| `GET /categories/{key}/questions?language=ko&limit=8` | 카테고리가 AI 6곳에 묻는 질문 목록 |
| `GET /questions/{slug}/results?language=ko` | 질문별 최근 4주 답변 등장 횟수, 모델별 첫 추천 |
| `GET /models?language=ko` | AI 6곳 패널과 가중치 |
| `GET /runs?language=ko&weeks=1` | 주간 측정 상태 |

### `genrank_api.py` 가 처리하는 것

- **실제 호출**: `requests.Session` 으로 `https://www.genrank.com/api/v2` 를 부르고 `Authorization: Bearer $GENRANK_API_KEY` 헤더를 붙입니다. 키는 환경변수로만 받고 저장소·HTML·스냅샷·로그에 남기지 않습니다.
- **캐시**: 응답을 `data/raw/` 에 요청별 JSON 으로 저장해 한 주 동안 재사용합니다 (`refresh=True` 면 무시).
- **분당 제한**: 기본 29 요청/분 (GenRank 한도 30/분에 여유).
- **지수 백오프 재시도**: 타임아웃·네트워크 오류·HTTP 429/5xx 에 2s→4s→8s 로 재시도하고 `Retry-After` 를 존중합니다.
- **명확한 오류**: 401/403 은 `GenRankAuthError`, 404·기타 HTTP 오류는 `GenRankAPIError`, 빈 응답(`{}`·`[]`)·잘못된 JSON 은 `GenRankEmptyResultError`, 재시도 후에도 429/5xx 면 `GenRankRateLimitError`.
- **스냅샷 저장**: `write_snapshot()` 이 검사 후 임시 파일에 쓰고 원자적으로 바꿔 끼우며, `read_snapshot()` 이 없거나 빈 스냅샷을 걸러 냅니다. `python genrank_api.py --check` 로 연결을 확인할 수 있습니다.

### 파생 계산 (지어낸 데이터 없음)

- **이동 ▲▼** = 지난주 순위 − 이번 주 순위 (`previous_rank`). 지난주에 없던 이름은 “신규”.
- **AI 6곳 중 N곳** = 매트릭스 응답의 6개 표면 중 최근 4주 답변에서 이 이름이 한 번 이상 나온 표면 수.
- **N주 연속 1위** = 히스토리 응답에서 최신 주부터 이어지는 1위 주 수.
- **만장일치 / 의견 갈림** = `surfaces == total_surfaces` / `surfaces <= total_surfaces / 2`.
- **질문 페이지의 등장 횟수** = 질문 결과 응답의 최근 4주 셀(mentions) 합과, 답변에 포함한 표면 수.

## 저장·갱신 (응답 캐시)

- `scripts/fetch_data.py` 가 `genrank_api.GenRankClient` 로 위 응답을 읽어 `data/snapshot.json` 에 저장합니다. 사이트는 이 스냅샷으로 정적 HTML을 만듭니다.
- **API 키는 저장소에 없습니다.** 키는 실행하는 사람(또는 에이전트)의 비밀 보관함/환경변수 `GENRANK_API_KEY` 로만 넘어가며, 화면·HTML·스냅샷 어디에도 들어가지 않습니다.
- **`scripts/weekly_update.py`** — 새 주차(일요일 00:00 KST 시작)가 되면 API에서 다시 읽어 스냅샷을 저장하고 `docs/` 를 다시 빌드합니다. 이번 주 스냅샷이 이미 있으면 API를 부르지 않고, API 오류로 갱신하지 못하면 저장된 스냅샷을 그대로 두고 사이트를 다시 만듭니다(종료 코드 1). 매주 월요일 00:20 KST 예약 실행이 같은 일을 합니다.
- 이 저장소를 포크해 GitHub Actions로 돌리려면 `scripts/workflow/build.yml.example` 을 `.github/workflows/build.yml` 로 복사하고 저장소 비밀값에 `GENRANK_API_KEY` 를 넣으면 됩니다.
- 한 주 동안 API 응답은 바뀌지 않으므로 빈도를 줄이고, 전체 지수가 아니라 이 앱이 쓰는 16개 카테고리와 상위권만 읽습니다(전체 지수 재배포 없음).
- `data/raw/` 는 응답 캐시이며 저장소에 커밋하지 않습니다.

## GenRank.com 연결 (검증한 링크 패턴)

GenRank.com의 실제 페이지에서 확인한 패턴만 씁니다.

| 대상 | 패턴 |
| --- | --- |
| 카테고리 | `https://www.genrank.com/ko-kr/c/{key}` |
| 브랜드(엔티티) | `https://www.genrank.com/ko-kr/e/{URL 인코딩 slug}` |
| 질문 | `https://www.genrank.com/ko-kr/q/{slug}` |
| 주간 에디션(영구 주소) | `https://www.genrank.com/ko-kr/w/{YYYY-NN}/c/{key}` |

홈의 오늘 카드·7일 칸·슬롯 목록·바뀐 것·데이터 발견, 카테고리 순위 행·로테이션·연속 1위·질문, 브랜드/질문 페이지의 모든 데이터 행에 해당 원문 링크가 붙습니다.

## 화면 안정성

- **프런트엔드**: 잘못된 `?slots=`(모르는 슬롯·빈 값·중복), 내장 데이터 누락·손상, 슬롯별 빈 순위, 오프라인 상태, 새 주차 미반영을 친절한 안내 배너로 알리고 화면은 깨지지 않습니다. JavaScript가 없어도 정적 HTML의 순위·원문 링크는 그대로 보입니다.
- **백엔드**: 타임아웃(30초)·429/5xx 지수 백오프·401/403 구분·빈 응답 방어·원자적 스냅샷 저장(위 `genrank_api.py`).
- **모바일**: 390×844에서 가로 넘침 없음, 주요 버튼 터치 영역 44px 이상 (`screenshots/` 참고).
- **테스트**: `pytest scripts/tests -q` — **55개 통과** (API 오류·캐시·스냅샷, 인사이트 계산, `.ics` 생성·줄깼기, GenRank 링크 패턴, 비밀값 검사, 스크린샷).

## 폴더 구조

```
genrank_api.py     ★ GenRank.com API v2 클라이언트 (저장소 최상위 · 단일 소스)
scripts/
  config.py        슬롯 16종(제목·GenRank 카테고리 key)
  fetch_data.py    genrank_api → data/snapshot.json
  weekly_update.py 주간 갱신 (새 주차일 때만 다시 읽고 빌드)
  derive.py        이동·연속 1위·로테이션·인사이트·.ics 계산 (순수 함수)
  build_site.py    snapshot → docs/ (HTML 228쪽, OG 이미지, routine.ics, sitemap)
  assets/          style.css · app.js · favicon.svg
  templates/       base / index / categories / category / brand / question / insights / about / 404
  tests/           pytest
data/snapshot.json 이번 주 캐시 (API 응답에서 추린 것)
docs/              정적 빌드 산출물 (GitHub Pages 가 이 폴더를 배포)
screenshots/       모바일(390×844)·데스크톱(1280×720) 실제 페이지 스크린샷
```

## 직접 실행하기

```bash
# 1) 의존성
pip install requests jinja2 pillow pytest

# 2) (선택) 새 데이터 읽기 — 환경변수로만 키를 받는다
export GENRANK_API_KEY=...        # 저장소·채팅·로그에 남기지 않는다
python genrank_api.py --check     # 연결 확인
python scripts/fetch_data.py      # data/snapshot.json 갱신 (캐시·분당 29회 제한·재시도)
python scripts/weekly_update.py   # 새 주차일 때만 다시 읽고 빌드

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
- 브랜드(`/b/{slug}/`) · 카테고리(`/c/{key}/`) · 질문(`/q/{slug}/`) · 데이터 발견(`/insights/`) 마다 따로 열리는 주소, `sitemap.xml`, `robots.txt`(차단 없음).
- OG 이미지는 `scripts/build_site.py` 가 같은 스냅샷으로 생성합니다(Noto Serif/Sans KR, SIL OFL).

## 출처와 라이선스

- 데이터: **출처: GenRank.com** — AI 6곳이 같은 질문에 답한 내용에서 이름이 나온 정도를 점수로 만든 순위입니다. 점수는 같은 주·같은 카테고리 안에서만 비교합니다.
- AI가 추천한 순위를 품질이나 판매 순위처럼 말하지 않습니다.
- 글꼴: Noto Sans KR, Noto Serif KR (Google Fonts, SIL Open Font License 1.1)
- 코드: MIT License (`LICENSE`)
- 이 저장소는 GenRank.com 공모전(2027) 개발 트랙 출품작입니다.

## 시연 영상

- 1920×1080 · 89초 · 한국어 나레이션: `downloads/랭크루틴_시연영상_1080p.mp4` (YouTube 공개 업로드)
