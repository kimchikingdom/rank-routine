"""추가 테스트 — genrank_api.py(API 호출·오류·캐시·스냅샷), 데이터 발견 계산, .ics, 링크·화면 검증."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import config  # noqa: E402
import derive  # noqa: E402
import genrank_api  # noqa: E402
from genrank_api import (  # noqa: E402
    GenRankAPIError,
    GenRankAuthError,
    GenRankClient,
    GenRankEmptyResultError,
    GenRankRateLimitError,
    read_snapshot,
    write_snapshot,
)

DOCS = ROOT / "docs"
SNAPSHOT = json.loads((ROOT / "data" / "snapshot.json").read_text(encoding="utf-8"))
CATS = SNAPSHOT["categories"]


def read(rel: str) -> str:
    return (DOCS / rel).read_text(encoding="utf-8")


# ── 가짜 세션으로 API 클라이언트 검증 ────────────────────────────────
class FakeResponse:
    def __init__(self, status=200, payload=None, headers=None, text=""):
        self.status_code = status
        self._payload = payload
        self.headers = headers or {}
        self.text = text or (json.dumps(payload) if payload is not None else "")

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.headers = {}
        self.requests = []

    def get(self, url, params=None, timeout=None):
        self.requests.append({"url": url, "params": params, "timeout": timeout})
        r = self.responses.pop(0) if self.responses else FakeResponse(500)
        if isinstance(r, Exception):
            raise r
        return r


class Sleeps:
    def __init__(self):
        self.calls = []

    def __call__(self, seconds):
        self.calls.append(seconds)


def make_client(responses, **kwargs):
    sleeps = Sleeps()
    session = FakeSession(responses)
    kwargs.setdefault("cache_dir", None)
    client = GenRankClient("test-key", session=session, sleep=sleeps, **kwargs)
    return client, session, sleeps


def test_genrank_api_is_at_repo_root_and_fetch_data_imports_it():
    assert (ROOT / "genrank_api.py").is_file()
    src = (ROOT / "genrank_api.py").read_text(encoding="utf-8")
    assert "https://www.genrank.com/api/v2" in src
    assert "Authorization" in src and "Bearer {key}" in src
    assert "GENRANK_API_KEY" in src
    assert "requests.Session()" in src
    fetch_src = (ROOT / "scripts" / "fetch_data.py").read_text(encoding="utf-8")
    assert "from genrank_api import" in fetch_src and "GenRankClient" in fetch_src
    # 호출 코드를 두 곳에 중복하지 않는다 (단일 소스)
    assert "requests.Session" not in fetch_src and "Authorization" not in fetch_src
    assert "genrank_api.py" in fetch_src


def test_client_requires_key(monkeypatch):
    monkeypatch.delenv("GENRANK_API_KEY", raising=False)
    with pytest.raises(GenRankAuthError):
        GenRankClient()
    monkeypatch.setenv("GENRANK_API_KEY", "   ")
    with pytest.raises(GenRankAuthError):
        GenRankClient()


def test_client_sends_bearer_header_and_base_url():
    client, session, _ = make_client([FakeResponse(200, {"models": []})])
    assert client.session.headers["Authorization"] == "Bearer test-key"
    assert genrank_api.API_BASE == "https://www.genrank.com/api/v2"
    client.get("/models", {"language": "ko"})
    req = session.requests[0]
    assert req["url"] == "https://www.genrank.com/api/v2/models"
    assert req["params"] == {"language": "ko"} and req["timeout"] == genrank_api.DEFAULT_TIMEOUT
    assert client.calls == 1


def test_client_retries_network_error_and_timeout_with_exponential_backoff():
    ok = FakeResponse(200, {"models": [{"name": "m"}]})
    client, session, sleeps = make_client([requests.Timeout("slow"), requests.ConnectionError("down"), ok])
    data = client.get("/models")
    assert data == {"models": [{"name": "m"}]}
    assert sleeps.calls == [2.0, 4.0]
    assert len(session.requests) == 3


def test_client_retries_429_and_honours_retry_after():
    ok = FakeResponse(200, {"rankings": [1]})
    client, session, sleeps = make_client([FakeResponse(429, headers={"Retry-After": "7"}), ok])
    assert client.get("/categories/x/rankings") == {"rankings": [1]}
    assert sleeps.calls == [7.0]


def test_client_retries_5xx_then_gives_up_with_rate_limit_error():
    client, session, sleeps = make_client([FakeResponse(503), FakeResponse(502), FakeResponse(500), FakeResponse(500)])
    with pytest.raises(GenRankRateLimitError) as exc:
        client.get("/models")
    assert exc.value.status == 500
    assert len(session.requests) == 4
    assert sleeps.calls == [2.0, 4.0, 8.0]


def test_client_timeout_exhausts_retries():
    client, _, sleeps = make_client([requests.Timeout("t")] * 4)
    with pytest.raises(GenRankAPIError):
        client.get("/models")
    assert sleeps.calls == [2.0, 4.0, 8.0]


def test_client_auth_errors_401_403_are_clear_and_not_retried():
    for status in (401, 403):
        client, session, sleeps = make_client([FakeResponse(status, text="no")])
        with pytest.raises(GenRankAuthError) as exc:
            client.get("/models")
        assert str(status) in str(exc.value) and "GENRANK_API_KEY" in str(exc.value)
        assert len(session.requests) == 1 and sleeps.calls == []


def test_client_404_is_api_error_without_retry():
    client, session, sleeps = make_client([FakeResponse(404, text="not found")])
    with pytest.raises(GenRankAPIError) as exc:
        client.get("/nope")
    assert exc.value.status == 404
    assert len(session.requests) == 1 and sleeps.calls == []


def test_client_empty_and_invalid_json_are_rejected():
    client, _, _ = make_client([FakeResponse(200, {})])
    with pytest.raises(GenRankEmptyResultError):
        client.get("/models")
    client, _, _ = make_client([FakeResponse(200, [])])
    with pytest.raises(GenRankEmptyResultError):
        client.get("/models")
    client, _, _ = make_client([FakeResponse(200, ValueError("bad json"), text="not json")])
    with pytest.raises(GenRankAPIError):
        client.get("/models")


def test_client_cache_avoids_second_call_and_refresh_ignores_it(tmp_path):
    payload = {"models": [{"name": "m"}]}
    client, session, _ = make_client([FakeResponse(200, payload)], cache_dir=tmp_path)
    assert client.get("/models", {"language": "ko"}) == payload
    assert client.calls == 1
    client2 = GenRankClient("test-key", session=FakeSession([FakeResponse(500)]), cache_dir=tmp_path, sleep=Sleeps())
    assert client2.get("/models", {"language": "ko"}) == payload
    assert client2.calls == 0 and client2.cached == 1
    # 다른 파라미터는 다른 캐시 키
    client3 = GenRankClient("test-key", session=FakeSession([FakeResponse(200, {"other": 1})]), cache_dir=tmp_path, sleep=Sleeps())
    assert client3.get("/models", {"language": "en"}) == {"other": 1}
    # refresh=True 면 캐시를 건너뛴다
    client4 = GenRankClient("test-key", session=FakeSession([FakeResponse(200, {"fresh": 1})]), cache_dir=tmp_path, refresh=True, sleep=Sleeps())
    assert client4.get("/models", {"language": "ko"}) == {"fresh": 1}
    assert client4.calls == 1 and client4.cached == 0


def test_client_throttle_waits_when_minute_limit_reached():
    now = [100.0]
    sleeps = Sleeps()
    client = GenRankClient(
        "k", session=FakeSession([FakeResponse(200, {"a": 1}), FakeResponse(200, {"b": 2})]),
        sleep=sleeps, clock=lambda: now[0], cache_dir=None, max_per_minute=1,
    )
    client.get("/one")
    client.get("/two")
    assert sleeps.calls and sleeps.calls[0] >= 60.0


def test_client_rejects_relative_path_without_slash():
    client, _, _ = make_client([])
    with pytest.raises(ValueError):
        client.get("models")


def test_write_and_read_snapshot_roundtrip_and_guards(tmp_path):
    p = tmp_path / "snap.json"
    snap = {"week_start": "2026-12-27", "categories": {"x": {"rankings": []}}}
    write_snapshot(snap, p)
    assert read_snapshot(p) == snap
    with pytest.raises(GenRankEmptyResultError):
        write_snapshot({}, tmp_path / "empty.json")
    with pytest.raises(GenRankEmptyResultError):
        write_snapshot({"week_start": "x"}, tmp_path / "nocat.json")
    with pytest.raises(GenRankEmptyResultError):
        read_snapshot(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(GenRankEmptyResultError):
        read_snapshot(bad)
    p.write_text(json.dumps({"categories": {}}), encoding="utf-8")
    with pytest.raises(GenRankEmptyResultError):
        read_snapshot(p)


def test_fetch_data_make_client_uses_root_client(monkeypatch):
    import fetch_data

    monkeypatch.setenv("GENRANK_API_KEY", "unit-test-key")
    client = fetch_data.make_client()
    assert isinstance(client, GenRankClient)
    assert client.base_url == config.API_BASE
    assert client.session.headers["Authorization"] == "Bearer unit-test-key"
    assert client.cache_dir == config.DATA_DIR / "raw"


# ── 데이터 발견 계산 ─────────────────────────────────────────────────
def test_consensus_overview_matches_snapshot():
    ov = derive.consensus_overview(CATS)
    entries = [e for c in CATS.values() for e in c["rankings"]]
    assert ov["entries"] == len(entries) == 160
    expected_unanimous = sum(
        1 for c in CATS.values() for r in c["rankings"]
        if c["consensus"][r["id"]]["surfaces"] == c["consensus"][r["id"]]["total_surfaces"]
    )
    expected_divided = sum(
        1 for c in CATS.values() for r in c["rankings"]
        if c["consensus"][r["id"]]["surfaces"] <= c["consensus"][r["id"]]["total_surfaces"] / 2
    )
    assert ov["unanimous"] == expected_unanimous == 95
    assert ov["divided"] == expected_divided == 7
    assert ov["unanimous_pct"] == round(100 * expected_unanimous / 160, 1)
    assert ov["avg_surfaces"] == 5.4 and ov["avg_pct"] == 90.4
    assert sum(d["count"] for d in ov["distribution"]) == 160
    assert all(e["surfaces"] <= e["total"] / 2 for e in ov["divided_entries"])
    assert len(ov["divided_entries"]) == 7
    assert ov["most_divided_top1"]["name"] == "빵" and ov["most_divided_top1"]["top1_surfaces"] == 4
    assert ov["most_unanimous"]["name"] == "한국 영화" and ov["most_unanimous"]["unanimous"] == 10
    for c in ov["by_category"]:
        assert c["unanimous"] + c["divided"] <= c["entries"] == 10


def test_streak_board_uses_history_response():
    board = derive.streak_board(CATS)
    assert len(board["rows"]) == 16
    assert board["longest"]["streak"] == 8 and board["max_streak"] == 8
    assert board["at_max"] == 5
    streaks = [r["streak"] for r in board["rows"]]
    assert streaks == sorted(streaks, reverse=True)
    for r in board["rows"]:
        cat = CATS[r["key"]]
        assert r["streak"] == derive.top1_streak(cat["history"], cat["rankings"][0]["id"])
        assert r["weeks_measured"] == len(cat["history"]["weeks"])
        assert r["entity"] == cat["rankings"][0]["name"]


def test_top2_gaps_tightest_and_widest():
    gaps = derive.top2_gaps(CATS)
    assert len(gaps["rows"]) == 16
    t = gaps["tightest_one"]
    assert t["name"] == "커피" and t["first"]["name"] == "스타벅스" and t["second"]["name"] == "모모스커피"
    assert abs(t["gap"] - (79.1798 - 79.1379)) < 1e-4
    assert t["gap_text"] == "0.04점"
    w = gaps["widest_one"]
    assert w["name"] == "언어 학습 앱" and w["first"]["name"] == "듀오링고"
    assert w["gap_text"] == "157.1점" and w["ratio"] == 1.96
    assert gaps["rows_by_gap"][0]["gap"] <= gaps["rows_by_gap"][-1]["gap"]
    for r in gaps["rows"]:
        assert r["gap"] >= 0 and r["first"]["score"] >= r["second"]["score"]
    assert derive.format_gap(0.0419) == "0.04점" and derive.format_gap(12.34) == "12.3점"


def test_question_agreement_counts_from_model_picks():
    qa = derive.question_agreement(CATS)
    assert qa["total"] == 48 and qa["evaluated"] == 38 and qa["missing"] == 10
    assert len(qa["unanimous"]) == 3 and len(qa["all_different"]) == 6
    assert qa["split"] == qa["evaluated"] - len(qa["unanimous"]) - len(qa["all_different"])
    assert all(q["distinct"] == 1 for q in qa["unanimous"])
    assert all(q["distinct"] == 6 for q in qa["all_different"])
    assert any(q["first_pick"] == "기생충" for q in qa["unanimous"])
    assert all(len(q["picks"]) == 6 for q in qa["unanimous"] + qa["all_different"])


def test_all_climbs_are_real_positive_moves():
    climbs = derive.all_climbs(CATS, 8)
    assert climbs[0]["entity"]["name"] == "CU" and climbs[0]["move"]["delta"] == 15
    deltas = [c["move"]["delta"] for c in climbs]
    assert deltas == sorted(deltas, reverse=True)
    for c in climbs:
        assert c["entity"]["previous_rank"] > c["entity"]["rank"]


# ── .ics 생성 ────────────────────────────────────────────────────────
def test_build_ics_structure_folding_and_escaping():
    events = [
        {
            "date": "2026-12-31",
            "summary": "커피: 스타벅스, 1위; 오늘의 커피",
            "description": "첫 줄\n둘째 줄, 쉼표; 세미콜론 " + "가" * 60,
            "url": "https://www.genrank.com/ko-kr/e/x",
            "category": "오늘의 커피",
            "uid": "2026-12-31-coffee@rank-routine",
        },
        {"date": "2027-01-01", "summary": "점심: 맘스터치 (1위)", "description": "2일차"},
        {"date": "invalid", "summary": "should be skipped"},
    ]
    ics = derive.build_ics(events, "랭크 루틴 테스트", dtstamp="20261231T000000Z")
    assert ics.startswith("BEGIN:VCALENDAR\r\n")
    assert ics.endswith("END:VCALENDAR\r\n")
    assert ics.count("BEGIN:VEVENT") == 2 and ics.count("END:VEVENT") == 2
    assert "DTSTAMP:20261231T000000Z" in ics
    assert "DTSTART;VALUE=DATE:20261231\r\n" in ics
    assert "DTEND;VALUE=DATE:20270101\r\n" in ics
    assert "DTSTART;VALUE=DATE:20270101\r\n" in ics
    assert "SUMMARY:커피: 스타벅스\\, 1위\\; 오늘의 커피" in ics
    assert "DESCRIPTION:첫 줄\\n둘째 줄\\, 쉼표\\; 세미콜론" in ics
    assert "URL:https://www.genrank.com/ko-kr/e/x" in ics
    assert "UID:2026-12-31-coffee@rank-routine" in ics
    assert "should be skipped" not in ics
    # RFC 5545: 줄당 75 옥텟 이하, 이어지는 줄은 공백으로 시작
    for line in ics.split("\r\n"):
        assert len(line.encode("utf-8")) <= 75
    assert "\r\n " in ics
    unfolded = ics.replace("\r\n ", "")
    assert "가" * 60 in unfolded
    assert "\n" not in ics.replace("\r\n", "")


def test_build_ics_handles_empty_events():
    ics = derive.build_ics([], "빈 달력")
    assert ics.count("BEGIN:VEVENT") == 0
    assert "X-WR-CALNAME:빈 달력" in ics


def test_static_routine_ics_is_valid_and_built_in_docs():
    raw = (DOCS / "routine.ics").read_bytes()
    assert b"\r\n" in raw and not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert text.count("BEGIN:VEVENT") == 21  # 기본 3칸 × 7일
    assert text.count("DTSTART;VALUE=DATE:20261227") == 3
    assert text.count("DTSTART;VALUE=DATE:20270102") == 3
    assert "출처: GenRank.com" in text
    assert "SUMMARY:커피: 스타벅스 (1위)" in text
    assert "https://www.genrank.com/ko-kr/e/" in text
    for line in raw.split(b"\r\n"):
        assert len(line) <= 75


# ── 화면: GenRank.com 연결 · 데이터 발견 · 기능 버튼 ─────────────────
GENRANK_URL_OK = re.compile(
    r"^https://www\.genrank\.com/ko-kr"
    r"(?:/c/[a-z0-9\-]+"
    r"|/e/[A-Za-z0-9%._~\-]+"
    r"|/q/[a-z0-9\-]+"
    r"|/w/\d{4}-\d{2}/c/[a-z0-9\-]+"
    r"|/contest)?$"
)


def test_all_genrank_links_use_verified_patterns_only():
    urls = []
    for p in DOCS.rglob("*.html"):
        for m in re.finditer(r'href="(https://www\.genrank\.com[^"]*)"', p.read_text(encoding="utf-8")):
            urls.append((str(p.relative_to(DOCS)), m.group(1).replace("&amp;", "&")))
    assert len(urls) > 3000
    bad = [(p, u) for p, u in urls if not GENRANK_URL_OK.match(u)]
    assert not bad, bad[:10]
    kinds = {u.split("?")[0] for _, u in urls}
    assert any("/c/" in u for u in kinds)
    assert any("/e/" in u for u in kinds)
    assert any("/q/" in u for u in kinds)
    assert any("/w/" in u for u in kinds)


def test_home_links_every_data_block_to_genrank_source():
    html = read("index.html")
    # 오늘의 카드 원문(브랜드) + 카테고리 + 에디션 + 질문/인사이트 원문
    assert "https://www.genrank.com/ko-kr/e/" in html
    assert "https://www.genrank.com/ko-kr/c/products-food-coffee" in html
    assert "https://www.genrank.com/ko-kr/w/2026-53/c/products-food-coffee" in html
    assert "https://www.genrank.com/ko-kr/q/" in html
    assert len(re.findall(r'href="https://www\.genrank\.com/ko-kr/e/', html)) >= 30
    assert "GenRank.com 원문 보기" in html
    assert "GenRank ↗" in html


def test_category_brand_question_pages_link_genrank_pages():
    cat_html = read("c/products-food-coffee/index.html")
    assert len(re.findall(r'href="https://www\.genrank\.com/ko-kr/e/', cat_html)) >= 10
    assert 'href="https://www.genrank.com/ko-kr/w/2026-53/c/products-food-coffee"' in cat_html
    assert 'href="https://www.genrank.com/ko-kr/q/food-coffee-best-capsule-coffee"' in cat_html
    brand = read("b/스타벅스/index.html")
    assert 'href="https://www.genrank.com/ko-kr/e/%EC%8A%A4%ED%83%80%EB%B2%85%EC%8A%A4"' in brand
    assert 'href="https://www.genrank.com/ko-kr/c/products-food-coffee"' in brand
    assert 'href="https://www.genrank.com/ko-kr/w/2026-53/c/products-food-coffee"' in brand
    q = read("q/food-coffee-best-capsule-coffee/index.html")
    assert 'href="https://www.genrank.com/ko-kr/q/food-coffee-best-capsule-coffee"' in q
    assert 'href="https://www.genrank.com/ko-kr/c/products-food-coffee"' in q
    assert len(re.findall(r'href="https://www\.genrank\.com/ko-kr/e/', q)) >= 1


def test_home_shows_discoveries_with_real_numbers():
    html = read("index.html")
    cons = derive.consensus_overview(CATS)
    assert "순위표 뒤에 숨은 발견" in html
    assert f"{cons['entries']}곳 중 {cons['unanimous']}곳은 만장일치, {cons['divided']}곳은 의견 갈림" in html
    assert f"{cons['unanimous_pct']}%" in html and f"{cons['avg_pct']}%" in html
    gaps = derive.top2_gaps(CATS)
    assert gaps["tightest_one"]["gap_text"] == "0.04점" and "0.04점 차" in html
    assert gaps["widest_one"]["gap_text"] == "157.1점" and "157.1점 차" in html
    streak = derive.streak_board(CATS)
    assert f"{streak['max_streak']}주 연속 1위인 카테고리가 {streak['at_max']}곳" in html
    assert "이번 주 급상승" in html and "장기 집권" in html
    assert "질문 하나를 AI 6곳에 물으면" in html
    # 인사이트 페이지
    ins = read("insights/index.html")
    for phrase in ["AI 6곳 만장일치 vs 의견 갈림", "이번 주 급상승", "장기 집권 — 연속 1위", "1·2위 초박빙 vs 독주", "질문 하나를 AI 6곳에 물으면"]:
        assert phrase in ins
    assert "https://www.genrank.com/ko-kr/w/2026-53/c/products-food-coffee" in ins
    assert "https://www.genrank.com/ko-kr/q/" in ins
    assert 'rel="canonical" href="https://kimchikingdom.github.io/rank-routine/insights/"' in ins
    assert "og:image" in ins and "noindex" not in ins.lower()


def test_home_has_four_clear_actions_per_today_card():
    html = read("index.html")
    today = html.split('id="today-list"', 1)[1].split("</ol>", 1)[0]
    assert today.count("해냈어요<br>도장") == 3
    assert today.count(">다른 순위로 바꾸기</button>") == 3
    assert today.count(">캘린더(.ics) 추가</button>") == 3
    assert today.count(">GenRank.com 원문 보기</a>") == 3
    assert 'href="routine.ics"' in html and 'data-action="ics-week"' in html
    assert 'id="heatmap"' in html and 'id="streak-current"' in html
    assert 'id="notice-area"' in html


def test_frontend_handles_ics_streak_and_errors():
    js = read("assets/app.js")
    for needle in ["BEGIN:VCALENDAR", "buildIcs", "downloadIcs", "ics-today", "ics-week", "hm-cell hm-l",
                   "연속 달성", "알아볼 수 없어", "연결되어 있지 않아요", "불러오지 못했어요",
                   "다른 순위로 바꾸기", "캘린더(.ics) 추가", "GenRank.com 원문 보기"]:
        assert needle in js, needle
    assert js.count("BEGIN:VEVENT") == 1
    css = read("assets/style.css")
    assert ".notice-warn" in css and ".hm-l3" in css and ".action-row" in css
    assert "@media (max-width: 680px)" in css


def test_about_page_documents_genrank_api_module_and_endpoints():
    about = read("about/index.html")
    assert "genrank_api.py" in about
    assert "https://github.com/kimchikingdom/rank-routine/blob/main/genrank_api.py" in about
    assert "/categories/{key}/rankings" in about and "/categories/{key}/matrix" in about
    assert "지수 백오프" in about and "401/403" in about and "빈 응답" in about


# ── README · 스크린샷 · 금지 이름 ─────────────────────────────────────
def test_readme_top_has_genrank_api_link_endpoints_and_screenshots():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    head = "\n".join(readme.splitlines()[:14])
    assert "genrank_api.py" in head
    assert "genrank_api.py" in readme and ("https://github.com/kimchikingdom/rank-routine/blob/main/genrank_api.py" in head or "genrank_api.py" in head)
    for endpoint in ["/categories/", "/history", "/matrix", "/questions", "/models"]:
        assert endpoint in head, endpoint
    assert "screenshots/" in readme
    for name in ["home-mobile-390x844.png", "home-desktop-1280x720.png"]:
        assert name in readme
    low = readme.lower()
    for banned in ["claude", "anthropic", "gemini", "pickle"]:
        assert banned not in low, banned


def test_screenshots_exist_and_are_png():
    shots = ROOT / "screenshots"
    assert shots.is_dir()
    names = {p.name for p in shots.glob("*.png")}
    for required in ["home-mobile-390x844.png", "home-desktop-1280x720.png",
                     "category-mobile-390x844.png", "category-desktop-1280x720.png",
                     "insights-desktop-1280x720.png", "insights-mobile-390x844.png"]:
        assert required in names, required
    for p in shots.glob("*.png"):
        raw = p.read_bytes()
        assert raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) > 10_000, p.name


def test_no_internal_names_in_readme_or_meta():
    readme = (ROOT / "README.md").read_text(encoding="utf-8").lower()
    for banned in ["claude", "anthropic", "gemini", "pickle"]:
        assert banned not in readme, banned
    # 화면 메타(타이틀·설명)에도 내부 도구 이름이 없다
    for rel in ["index.html", "insights/index.html", "about/index.html", "categories/index.html"]:
        html = read(rel).lower()
        for banned in ["claude", "anthropic", "gemini", "pickle"]:
            assert banned not in html, (rel, banned)
