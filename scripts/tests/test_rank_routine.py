"""랭크 루틴 테스트 — 스냅샷·계산·정적 빌드·비밀값 점검."""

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

import config  # noqa: E402
import derive  # noqa: E402

DOCS = ROOT / "docs"
SNAPSHOT = json.loads((ROOT / "data" / "snapshot.json").read_text(encoding="utf-8"))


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
    hl = derive.week_highlights(SNAPSHOT["categories"])
    assert isinstance(hl["new_leaders"], list)
    assert any(x["entity"]["name"] == "갯마을 차차차" for x in hl["new_leaders"])
    for x in hl["top_climbs"]:
        assert x["move"]["kind"] == "up"


def test_kst_week_start_helpers():
    assert derive.current_week_start(date(2026, 12, 31)) == "2026-12-27"  # 목요일
    assert derive.current_week_start(date(2026, 12, 27)) == "2026-12-27"  # 일요일
    assert derive.current_week_start(date(2027, 1, 2)) == "2026-12-27"  # 토요일


# ── 정적 빌드 (첫 HTML) ─────────────────────────────────────────────
def test_home_html_has_content_and_meta():
    html = read("index.html")
    assert "<title>랭크 루틴" in html
    assert 'name="description"' in html and 'property="og:image"' in html
    assert 'rel="canonical"' in html
    assert "출처: <a" in html and "GenRank.com" in html
    assert "이번 주 7일" in html
    assert "스타벅스" in html and "맘스터치" in html and "갯마을 차차차" in html
    assert "2026-12-27" in html
    assert 'noindex' not in html


def test_home_embedded_data_is_valid():
    html = read("index.html")
    m = re.search(r'<script type="application/json" id="rr-data">(.*?)</script>', html, re.S)
    assert m, "rr-data script missing"
    data = json.loads(m.group(1))
    assert set(data["slots"]) == {s["id"] for s in config.SLOTS}
    assert all(len(v["items"]) == 10 for v in data["slots"].values())
    assert data["defaultSlots"] == ["coffee", "lunch", "kdrama"]
    assert data["week"]["start"] == SNAPSHOT["week_start"]
    assert len(data["week"]["dates"]) == 7


def test_category_pages_exist_with_meta_and_source():
    for slot in config.SLOTS:
        key = slot["category"]
        rel = f"c/{key}/index.html"
        assert (DOCS / rel).exists(), rel
        html = read(rel)
        cat = SNAPSHOT["categories"][key]
        top = cat["rankings"][0]["name"]
        assert top in html
        assert "출처" in html and "GenRank.com" in html
        assert "이번 주 7일 로테이션" in html
        assert 'href="../../assets/style.css"' in html
        assert f"https://www.genrank.com/ko-kr/c/{key}" in html
        assert 'property="og:image" content="https://kimchikingdom.github.io/rank-routine/og/c/' in html
        # 1~10위가 모두 첫 HTML에 있다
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
    qpaths = list((DOCS / "q").iterdir())
    sample = qpaths[0] / "index.html"
    text = sample.read_text(encoding="utf-8")
    assert "GenRank.com 질문" in text and "출처" in text


def test_sitemap_robots_and_noindex_absent():
    sm = read("sitemap.xml")
    assert sm.count("<loc>") >= 200
    assert "https://kimchikingdom.github.io/rank-routine/" in sm
    robots = read("robots.txt")
    assert "Allow: /" in robots and "Disallow: /" not in robots
    assert "Sitemap:" in robots
    for p in list(DOCS.rglob("*.html"))[:40]:
        assert "noindex" not in p.read_text(encoding="utf-8").lower()


def test_assets_present():
    for name in ("style.css", "app.js", "favicon.svg"):
        assert (DOCS / "assets" / name).exists()
    css = read("assets/style.css")
    assert "#7c3aed" not in css.lower() and "linear-gradient" not in css
    js = read("assets/app.js")
    assert "localStorage" in js and "rank-routine:v1" in js


# ── 비밀값·안전 ────────────────────────────────────────────────────
def test_no_api_key_in_repo_or_docs():
    patterns = [re.compile(r"grk_[A-Za-z0-9_\-]{8,}"), re.compile(r"Bearer\s+[A-Za-z0-9_\-]{20,}")]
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
        for pat in patterns:
            assert not pat.search(text), f"possible secret in {p}"


def test_no_hardcoded_rankings_in_code():
    """순위 데이터는 스냅샷/빌드 산출물에서만 나온다 — 코드에 이름을 박아 두지 않는다."""
    for name in ("fetch_data.py", "build_site.py", "derive.py", "config.py"):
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
