"""랭크 루틴 — 설정 (슬롯·카테고리·사이트 상수).

모든 데이터는 GenRank.com API v2 에서 읽는다. 여기에는 손으로 적은 순위 데이터가 없고
슬롯(사람이 고르는 루틴 단위)과 GenRank 카테고리 key 만 연결해 둔다.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DOCS_DIR = ROOT / "docs"
SNAPSHOT_PATH = DATA_DIR / "snapshot.json"

API_BASE = "https://www.genrank.com/api/v2"
SITE_BASE = "https://kimchikingdom.github.io/rank-routine"
SITE_NAME = "랭크 루틴"
SITE_TAGLINE = "GenRank.com 순위로 만드는 주간 루틴"
REPO_URL = "https://github.com/kimchikingdom/rank-routine"
SOURCE_TEXT = "출처: GenRank.com"
LANGUAGE = "ko"

# 슬롯: 사람이 고르는 '루틴 한 칸'. 카테고리는 GenRank.com 의 key 와 1:1.
# default=True 인 세 개가 첫 화면의 기본 루틴이 된다.
SLOTS = [
    {
        "id": "coffee",
        "title": "오늘의 커피",
        "short": "커피",
        "category": "products-food-coffee",
        "tagline": "하루 한 잔. AI 6곳이 뽑은 커피 1~7위.",
        "default": True,
    },
    {
        "id": "lunch",
        "title": "오늘의 점심",
        "short": "점심",
        "category": "services-restaurant-brands",
        "tagline": "점심 고민 끝. 외식 프랜차이즈 1~7위.",
        "default": True,
    },
    {
        "id": "bread",
        "title": "오늘의 빵",
        "short": "빵",
        "category": "products-food-bread",
        "tagline": "빵집 고민 없이. 빵 1~7위.",
        "default": False,
    },
    {
        "id": "snack",
        "title": "오늘의 간식",
        "short": "간식",
        "category": "products-food-snacks",
        "tagline": "과자 코너에서 뭘 집을지. 스낵 1~7위.",
        "default": False,
    },
    {
        "id": "beer",
        "title": "오늘의 한 잔",
        "short": "한 잔",
        "category": "products-food-beer",
        "tagline": "저녁 한 잔. 맥주 1~7위.",
        "default": False,
    },
    {
        "id": "instant",
        "title": "오늘의 간편식",
        "short": "간편식",
        "category": "products-food-instant",
        "tagline": "라면·간편식 1~7위.",
        "default": False,
    },
    {
        "id": "icecream",
        "title": "오늘의 아이스크림",
        "short": "아이스크림",
        "category": "products-food-frozen",
        "tagline": "아이스크림·빙과 1~7위.",
        "default": False,
    },
    {
        "id": "tea",
        "title": "오늘의 차",
        "short": "차",
        "category": "products-food-tea",
        "tagline": "차 한 잔. 차(티) 1~7위.",
        "default": False,
    },
    {
        "id": "kdrama",
        "title": "오늘의 K-드라마",
        "short": "K-드라마",
        "category": "content-tv-kdramas",
        "tagline": "하루 한 화. K-드라마 1~7위.",
        "default": True,
    },
    {
        "id": "anime",
        "title": "오늘의 애니",
        "short": "애니",
        "category": "content-tv-anime",
        "tagline": "하루 한 편. 애니메이션 시리즈 1~7위.",
        "default": False,
    },
    {
        "id": "webtoon",
        "title": "오늘의 웹툰",
        "short": "웹툰",
        "category": "content-webtoons",
        "tagline": "하루 한 편. 웹툰 1~7위.",
        "default": False,
    },
    {
        "id": "kfilm",
        "title": "오늘의 한국영화",
        "short": "한국영화",
        "category": "content-film-korean",
        "tagline": "하루 한 편. 한국 영화 1~7위.",
        "default": False,
    },
    {
        "id": "classic",
        "title": "오늘의 클래식",
        "short": "클래식",
        "category": "content-music-classical",
        "tagline": "하루 한 곡. 클래식 작곡가·연주자 1~7위.",
        "default": False,
    },
    {
        "id": "pop",
        "title": "오늘의 팝",
        "short": "팝",
        "category": "content-music-pop",
        "tagline": "하루 한 곡. 팝 아티스트 1~7위.",
        "default": False,
    },
    {
        "id": "study",
        "title": "오늘의 공부 앱",
        "short": "공부 앱",
        "category": "software-education-languages",
        "tagline": "하루 5분. 언어 학습 앱 1~7위.",
        "default": False,
    },
    {
        "id": "plant",
        "title": "오늘의 식물",
        "short": "식물",
        "category": "animals-plants",
        "tagline": "하루 한 종. 식물 및 가드닝 1~7위.",
        "default": False,
    },
]

SLOT_BY_ID = {s["id"]: s for s in SLOTS}
SLOT_BY_CATEGORY = {s["category"]: s for s in SLOTS}
DEFAULT_SLOTS = [s["id"] for s in SLOTS if s["default"]]

# GenRank 주간 에디션은 일요일 00:00 KST 에 시작한다.
WEEKDAY_KO = ["일", "월", "화", "수", "목", "금", "토"]

# 화면에 붙이는 질문 수 (카테고리당) 와 질문 페이지에서 보여 줄 상위 브랜드 수
QUESTIONS_PER_CATEGORY = 8
QUESTION_RESULTS_PER_CATEGORY = 3
QUESTION_TOP_ENTITIES = 8
