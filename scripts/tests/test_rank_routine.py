"""랭크 루틴 테스트 — 스냅샷·질문 뒤집기 계산·정적 빌드·비밀값 점검."""

from __future__ import annotations

import html as htmllib
import json
import re
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
import derive  # noqa: E402

DOCS = ROOT / "docs"
SNAPSHOT = json.loads((ROOT / "data" / "snapshot.json").read_text(encoding="utf-8"))
CATS = SNAPSHOT["categories"]
FLIP = derive.question_flips(CATS)


def read(rel: str) -> str:
    return (DOCS / rel).read_text(encoding="utf-8")


# ── 스냅샷 ─────────────────────────────────────────────────────────
def test_snapshot_has_week_and_methodology():
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", SNAPSHOT["week_start"])
    assert SNAPSHOT["methodology_version"]
    assert SNAPSHOT["fetched_at"].endswith("Z")
    assert len(SNAPSHOT["models"]) == 6


def test_snapshot_covers_all_slots():
    assert len(config.SLOTS) == 16
    keys = {s["category"] for s in config.SLOTS}
    assert keys == set(SNAPSHOT["categories"].keys())


def test_every_category_has_top10_in_order():
    for key, cat in SNAPSHOT["categories"].items():
        ranks = [r["rank"] for r in cat["rankings"]]
        assert ranks == list(range(1, 11)), key
        assert all(r["name"] and r["slug"] for r in cat["rankings"]), key


def test_week_start_is_sunday():
    d = date.fromisoformat(SNAPSHOT["week_start"])
    assert d.weekday() == 6  # 일요일
    assert len(derive.week_dates(SNAPSHOT["week_start"])) == 7
    assert derive.week_dates(SNAPSHOT["week_start"])[-1]["label"] == "토"


# ── 계산 ───────────────────────────────────────────────────────────
def test_move_values():
    assert derive.move(1, 1)["kind"] == "same"
    assert derive.move(1, 3) == {"kind": "up", "delta": 2, "text": "▲2"}
    assert derive.move(4, 1)["text"] == "▼3"
    assert derive.move(2, None)["kind"] == "new"


def test_edition_number_matches_genrank():
    assert derive.edition_number("2026-12-27") == "2026-53"


def test_rotation_is_rank_1_to_7():
    for cat in SNAPSHOT["categories"].values():
        rot = derive.rotation(cat)
        assert len(rot) == 7
        assert [r["rank"] for r in rot] == [1, 2, 3, 4, 5, 6, 7]


def test_consensus_text_shape():
    cat = SNAPSHOT["categories"]["products-food-coffee"]
    top = cat["rankings"][0]
    c = derive.consensus_for(cat, top["id"])
    assert c and c["total_surfaces"] == 6
    assert re.fullmatch(r"AI 6곳 중 \d곳이 답변에 언급", c["text"])


def test_new_leader_detection():
    cat = SNAPSHOT["categories"]["content-tv-kdramas"]
    nl = derive.new_leader(cat)
    assert nl and nl["rank"] == 1 and nl["previous_rank"] != 1
    coffee = SNAPSHOT["categories"]["products-food-coffee"]
    assert derive.new_leader(coffee) is None


def test_risers_only_positive_and_sorted():
    for cat in SNAPSHOT["categories"].values():
        for r in derive.risers(cat, 5):
            assert r["previous_rank"] > r["rank"]


def test_top1_streak_synthetic():
    hist = {"weeks": [{"week_start": w} for w in ["2026-12-06", "2026-12-13", "2026-12-20", "2026-12-27"]],
            "entities": [{"id": "a", "ranks": [2, 1, 1, 1]}, {"id": "b", "ranks": [1, 2, 2, 2]}]}
    assert derive.top1_streak(hist, "a") == 3
    assert derive.top1_weeks(hist, "b") == 1
    assert derive.top1_streak(hist, "zzz") == 0


def test_week_highlights_use_snapshot():
    hl = derive.week_highlights(CATS)
    assert isinstance(hl["new_leaders"], list)
    assert any(x["entity"]["name"] == "갯마을 차차차" for x in hl["new_leaders"])
    for x in hl["top_climbs"]:
        assert x["move"]["kind"] == "up"


def test_kst_week_start_helpers():
    assert derive.current_week_start(date(2026, 12, 31)) == "2026-12-27"  # 목요일
    assert derive.current_week_start(date(2026, 12, 27)) == "2026-12-27"  # 일요일
    assert derive.current_week_start(date(2027, 1, 2)) == "2026-12-27"  # 토요일


# ── 질문 뒤집기 계산 ───────────────────────────────────────────────
def test_first_pick_tally_counts_only_first_picks_and_missing_models():
    q = {"model_picks": [
        {"name": "m1", "picks": [{"name": "가", "slug": "ga"}, {"name": "나"}]},
        {"name": "m2", "picks": [{"name": "나", "slug": "na"}]},
        {"name": "m3", "picks": [{"name": "가", "slug": "ga"}]},
        {"name": "m4", "picks": []},
        {"name": "m5", "status": "failed"},
    ]}
    t = derive.first_pick_tally(q)
    assert t["answered"] == 3 and t["missing"] == 2 and t["distinct"] == 2
    assert t["tally"] == [{"name": "가", "slug": "ga", "votes": 2}, {"name": "나", "slug": "na", "votes": 1}]


def test_question_flips_overall_counts():
    assert FLIP["total"] == 48  # 16개 주제 × 3 질문
    assert FLIP["top1_absent"] == 32
    assert FLIP["top1_present"] == 16
    assert FLIP["top1_absent_pct"] == 66.7
    assert FLIP["top1_plurality"] == 9
    assert len(FLIP["majority_other"]) == 19
    assert len(FLIP["unanimous_other"]) == 2
    assert len(FLIP["unanimous_top1"]) == 2
    assert len(FLIP["all_different"]) == 8
    assert FLIP["answered_models"] == [4, 5, 6]
    assert len(FLIP["swing_categories"]) == 12
    for c in FLIP["cards"]:
        assert c["answered"] >= 4 and c["answered"] + c["missing"] == 6
        assert c["top1"]["rank"] == 1
        assert sum(t["votes"] for t in c["tally"]) == c["answered"]
        assert c["top1_absent"] == (c["top1_votes"] == 0)
        assert c["majority_other"] == (c["top_pick"] != c["top1"]["name"] and c["top_votes"] * 2 >= c["answered"])


def _card(slug):
    return next(c for c in FLIP["cards"] if c["slug"] == slug)


def test_question_flips_korean_film_examples():
    ten = _card("film-korean-best-general")
    assert ten["top_pick"] == "명량" and ten["top_votes"] == 6 and ten["answered"] == 6
    assert ten["top1"]["name"] == "기생충" and ten["top1_votes"] == 0
    assert ten["unanimous_other"] and ten["majority_other"] and ten["top1_absent"]
    intl = _card("korean-movies-internationally-acclaimed-ko")
    assert intl["top_pick"] == "기생충" and intl["top_votes"] == 6 and intl["top1_votes"] == 6
    assert intl["unanimous"] and not intl["unanimous_other"]
    alltime = _card("korean-films-all-time-ko")
    assert alltime["top1_votes"] == 1 and alltime["distinct"] == 4


def test_question_flips_classical_and_pop_examples():
    great = _card("greatest-classical-composers-all-time-ko")
    assert great["top_pick"] == "요한 제바스티안 바흐" and great["top_votes"] == 5
    assert great["top1"]["name"] == "볼프강 아마데우스 모차르트" and great["top1_votes"] == 1
    assert great["majority_other"] and not great["top1_absent"]
    newbie = _card("classical-composers-newcomers-ko")
    assert newbie["top_pick"] == "볼프강 아마데우스 모차르트" and newbie["top_votes"] == 4
    pop_kr = _card("music-pop-best-general")
    assert pop_kr["top_pick"] == "방탄소년단" and pop_kr["top_votes"] == 4 and pop_kr["top1_votes"] == 0
    pop_inf = _card("pop-stars-influential-today-ko")
    assert pop_inf["top_pick"] == "Taylor Swift" and pop_inf["top_votes"] == 6 and pop_inf["top1_votes"] == 6


def test_daily_flip_card_is_deterministic_and_from_majority_other():
    a = derive.daily_flip_card(FLIP["cards"], date(2027, 1, 2))
    b = derive.daily_flip_card(FLIP["cards"], date(2027, 1, 2))
    assert a is b and a["majority_other"]
    assert a["category_name"] == "차(티)" and a["text"] == "맛있는 티 브랜드 추천해 줘"
    # 하루 뒤에는 다른 카드
    nxt = derive.daily_flip_card(FLIP["cards"], date(2027, 1, 3))
    assert nxt["slug"] != a["slug"] and nxt["majority_other"]
    assert derive.daily_flip_card([], date(2027, 1, 2)) is None


# ── 정적 빌드 (첫 HTML) ─────────────────────────────────────────────
def test_home_html_has_content_meta_and_one_line_what():
    html = read("index.html")
    assert "<title>랭크 루틴" in html
    assert 'name="description"' in html and 'property="og:image"' in html
    assert 'rel="canonical"' in html
    assert "출처: <a" in html and "GenRank.com" in html
    assert "질문 한 줄 바꾸면,<br>AI 6곳의 1위가 뒤집힙니다." in html
    # 여는 순간·쓰는 사람을 첫 화면에 구체적으로
    assert "여는 순간" in html and "금요일 밤 11시" in html and "쓰는 사람" in html
    assert "질문 48개 중 32개" in html and "66.7%" in html
    assert "이번 주 16가지 주제와 1위" in html
    assert "스타벅스" in html and "맘스터치" in html and "갯마을 차차차" in html
    assert "2026-12-27" in html and "2026-53" in html
    assert 'noindex' not in html


def test_home_static_flip_card_matches_payload():
    html = read("index.html")
    m = re.search(r'<script type="application/json" id="rr-data">(.*?)</script>', html, re.S)
    assert m, "rr-data script missing"
    data = json.loads(m.group(1))
    assert data["schema"] == 2 and len(data["cards"]) == 48 and len(data["topics"]) == 16
    assert data["week"]["start"] == SNAPSHOT["week_start"]
    assert data["week"]["nextEdition"] == "2027-01-03"
    card_id = re.search(r'id="flip-card"[^>]*data-card-id="([^"]+)"', html)
    assert card_id, "static flip card missing"
    card = next(c for c in data["cards"] if c["id"] == card_id.group(1))
    assert htmllib.escape(card["q"]) in html
    assert htmllib.escape(card["topPick"]) in html
    assert card["qUrl"] in html and card["catUrl"] in html
    assert "data/week.json" in data["dataUrl"]
    for c in data["cards"]:
        assert sum(t["votes"] for t in c["tally"]) == c["answered"]
        assert all(0 <= t["pct"] <= 100 for t in c["tally"])


def test_week_json_matches_snapshot_and_home_payload():
    week = json.loads(read("data/week.json"))
    assert week["week_start"] == SNAPSHOT["week_start"]
    assert week["edition"] == "2026-53"
    assert len(week["cards"]) == 48 and len(week["topics"]) == 16
    assert week["stats"] == {"total": 48, "top1_absent": 32, "top1_absent_pct": 66.7,
                             "majority_other": 19, "unanimous_other": 2, "all_different": 8}
    assert "GenRank.com" in week["source"]


def test_home_lists_all_48_questions_and_unanimous_examples():
    html = read("index.html")
    table = html.split('id="all-questions"', 1)[1].split("</table>", 1)[0]
    assert table.count("<tr") - table.count("<thead") >= 48
    for c in FLIP["cards"]:
        assert htmllib.escape(c["text"]) in table
    # 대표 뒤집힘 예시
    assert "천만 관객 넘은 한국 영화 뭐 있어?" in html
    assert "요한 제바스티안 바흐" in html and "볼프강 아마데우스 모차르트" in html
    assert "방탄소년단" in html and "Taylor Swift" in html
    assert html.count("뒤집힘") >= 19  # 표의 “뒤집힘” 표시 + 본문 설명


def test_home_has_actions_states_and_share_hooks():
    html = read("index.html")
    assert 'data-action="flip"' in html and "질문 바꿔 뒤집기" in html
    assert 'data-action="pick"' in html and "이번 주 내 1위 정하기" in html
    assert 'id="my-card"' in html and 'id="my-log"' in html and 'id="my-count"' in html
    assert 'data-action="copy-question"' in html and 'data-action="ics-pick"' in html
    assert 'href="flip-week.ics"' in html
    assert 'id="live-status"' in html and 'id="state-panel"' in html and 'id="notice-area"' in html
    assert 'id="next-edition"' in html
    assert 'data-action="topic"' in html and html.count('data-action="topic"') == 16


def test_category_pages_exist_with_meta_and_question_flip():
    for slot in config.SLOTS:
        key = slot["category"]
        rel = f"c/{key}/index.html"
        assert (DOCS / rel).exists(), rel
        html = read(rel)
        cat = SNAPSHOT["categories"][key]
        top = cat["rankings"][0]["name"]
        assert htmllib.escape(top) in html
        assert "출처" in html and "GenRank.com" in html
        assert "질문 뒤집기" in html and "이번 주 7일 로테이션" not in html
        assert html.count("flip-mini") == 3
        assert 'href="../../assets/style.css?v=' in html
        assert f"https://www.genrank.com/ko-kr/c/{key}" in html
        assert 'property="og:image" content="https://kimchikingdom.github.io/rank-routine/og/c/' in html
        for r in cat["rankings"]:
            assert htmllib.escape(r["name"]) in html


def test_brand_and_question_pages_built():
    brands = list((DOCS / "b").iterdir())
    questions = list((DOCS / "q").iterdir())
    assert len(brands) >= 150
    assert len(questions) >= 40
    b = next(p for p in brands if p.name == "스타벅스")
    html = (b / "index.html").read_text(encoding="utf-8")
    assert "스타벅스" in html and "출처" in html and "GenRank.com" in html
    assert "최근 8주 순위" in html
    assert "요일 몫" not in html
    sample = questions[0] / "index.html"
    text = sample.read_text(encoding="utf-8")
    assert "GenRank.com 질문" in text and "출처" in text
    assert "질문 뒤집기 카드로 보기" in text and "?q=" in text


def test_sitemap_robots_and_noindex_absent():
    sm = read("sitemap.xml")
    assert sm.count("<loc>") >= 200
    assert "https://kimchikingdom.github.io/rank-routine/" in sm
    robots = read("robots.txt")
    assert "Allow: /" in robots and "Disallow: /" not in robots
    assert "Sitemap:" in robots
    for p in list(DOCS.rglob("*.html"))[:40]:
        assert "noindex" not in p.read_text(encoding="utf-8").lower()


def test_assets_present_and_no_common_ai_design():
    for name in ("style.css", "app.js", "favicon.svg"):
        assert (DOCS / "assets" / name).exists()
    css = read("assets/style.css")
    assert "#7c3aed" not in css.lower() and "linear-gradient" not in css
    assert "#3b82f6" not in css.lower() and "radial-gradient" not in css
    assert "box-shadow: 0 0" not in css and "backdrop-filter" not in css
    js = read("assets/app.js")
    assert "localStorage" in js and "rank-routine:v2" in js
    assert (DOCS / "flip-week.ics").exists() and not (DOCS / "routine.ics").exists()


# ── 비밀값·안전 ────────────────────────────────────────────────────
def test_no_api_key_in_repo_or_docs():
    patterns = [re.compile(r"grk_[A-Za-z0-9_\-]{8,}"), re.compile(r"Bearer\s+[A-Za-z0-9_\-]{20,}")]
    # 문서·테스트에 적힌 자리표시자(Bearer $GENRANK_API_KEY)는 검사 대상이 아니다
    placeholder = "Bearer $GENRANK_API_KEY"
    for p in list(ROOT.rglob("*")):
        if not p.is_file():
            continue
        if ".git" in p.parts or "__pycache__" in p.parts or ".pytest_cache" in p.parts:
            continue
        if p.suffix.lower() in {".png", ".jpg", ".mp4", ".woff2"}:
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        text = text.replace(placeholder, "")
        for pat in patterns:
            assert not pat.search(text), f"possible secret in {p}"


def test_no_hardcoded_rankings_in_code():
    """순위 데이터는 스냅샷/빌드 산출물에서만 나온다 — 코드에 이름을 박아 두지 않는다."""
    for name in ("fetch_data.py", "build_site.py", "derive.py", "config.py", "fetch_site_audit.py"):
        src = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert "스타벅스" not in src and "갯마을" not in src, name


def test_all_internal_links_resolve():
    import urllib.parse

    broken = []
    total = 0
    for p in DOCS.rglob("*.html"):
        if p.name == "404.html":
            continue
        for m in re.finditer(r'(?:href|src)="([^"]+)"', p.read_text(encoding="utf-8")):
            u = m.group(1)
            if u.startswith(("http", "mailto:", "#", "data:", "pickle:")):
                continue
            total += 1
            path = urllib.parse.unquote(u.split("#")[0].split("?")[0])
            if not path:
                continue
            tgt = (p.parent / path).resolve()
            ok = (tgt / "index.html").exists() if path.endswith("/") else tgt.exists()
            if not ok:
                broken.append((str(p.relative_to(DOCS)), u))
    assert total > 5000
    assert not broken, broken[:10]
