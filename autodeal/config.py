"""모든 설정은 환경변수(GitHub Secrets / Variables)에서 읽습니다. 코드 수정 없이 운영 값만 바꿀 수 있습니다."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT / "data" / "state.json"
SITE_DIR = ROOT / "docs"


def _env(name, default=None):
    v = os.environ.get(name)
    return v if v not in (None, "") else default


# --- 실행 모드 ---
DRY_RUN = _env("DRY_RUN", "1") != "0"         # 기본은 테스트 모드. DRY_RUN=0 일 때만 스레드에 실제 발행
MOCK_LLM = _env("MOCK_LLM", "0") == "1"          # 1이면 Claude 호출 없이 템플릿 문구 사용(테스트용)
USE_FIXTURES = _env("USE_FIXTURES", "0") == "1"  # 1이면 쿠팡 API 대신 fixtures/ 샘플 상품 사용

# --- 쿠팡 파트너스 ---
COUPANG_ACCESS_KEY = _env("COUPANG_ACCESS_KEY")
COUPANG_SECRET_KEY = _env("COUPANG_SECRET_KEY")
COUPANG_SUB_ID = _env("COUPANG_SUB_ID", "autodeal")  # 리포트에서 채널별 성과를 구분하는 값

# 베스트 상품을 가져올 카테고리 (쿠팡 카테고리 ID, 쉼표 구분)
# 1012 식품 / 1013 주방용품 / 1014 생활용품 / 1016 가전디지털 / 1010 뷰티 / 1029 반려동물 / 1024 헬스·건강식품
CATEGORY_IDS = [c.strip() for c in _env("CATEGORY_IDS", "1012,1013,1014,1016,1029").split(",") if c.strip()]
MIN_PRICE = int(_env("MIN_PRICE", "9900"))       # 너무 싼 상품은 수수료가 거의 0원
MAX_PRICE = int(_env("MAX_PRICE", "300000"))
ROCKET_ONLY = _env("ROCKET_ONLY", "1") == "1"    # 로켓배송 상품만 (구매 전환율 높음)
REPOST_AFTER_DAYS = int(_env("REPOST_AFTER_DAYS", "14"))
# 시트 상품 재활용(스레드 전용): 새 상품이 없을 때만, 다른 훅 유형으로 최대 3회
REUSE_MAX_POSTS = int(_env("REUSE_MAX_POSTS", "3"))       # 같은 링크 최대 발행 횟수(첫 글 포함)
REUSE_GAP_DAYS = int(_env("REUSE_GAP_DAYS", "3"))         # 같은 링크 재발행 최소 간격
REUSE_WINDOW_DAYS = int(_env("REUSE_WINDOW_DAYS", "7"))   # 첫 글 뒤 이 기간 안에서만 재활용(가격 변동 대비)

# --- 구글 시트 (쿠팡 API 승인 전 반자동 모드) ---
# 시트를 '웹에 게시(CSV)'한 주소. 쿠팡 키가 없으면 이 시트에서 상품을 가져온다.
_sheet_file = ROOT / "data" / "sheet_url.txt"  # 시트 주소는 비밀값이 아니라 파일로 둬도 됨
SHEET_CSV_URL = _env("SHEET_CSV_URL") or (_sheet_file.read_text().strip() if _sheet_file.exists() else "")
# 채팅으로 받은 상품을 넣는 저장소 안 목록(구글시트와 같은 칸). 구글시트보다 먼저 쓴다.
LOCAL_PRODUCTS_FILE = ROOT / "data" / "products.csv"
SHEET_POSTS_PER_DAY = int(_env("SHEET_POSTS_PER_DAY", "10"))
POST_START_HOUR = int(_env("POST_START_HOUR", "7"))   # 한국시간 발행 시작 시각 (12/24부터 7시, 사장님 요청)
POST_END_HOUR = int(_env("POST_END_HOUR", "23"))      # 이 시각대(23:00~23:59)까지 발행
MIN_GAP_MINUTES = int(_env("MIN_GAP_MINUTES", "95"))  # 스레드 글 사이 최소 간격(분): 7~23시에 10개를 고르게 분산
API_POSTS_PER_DAY = int(_env("API_POSTS_PER_DAY", "10"))

# --- 운영 전략 (영상 실험에서 얻은 교훈 반영) ---
WARMUP_DAYS = int(_env("WARMUP_DAYS", "3"))      # 첫 N일은 링크 없는 글만 올려 계정 예열
LINK_RATIO = float(_env("LINK_RATIO", "0.7"))    # 예열 이후 링크 글 비율(나머지는 링크 없는 정보 글)
# 계정 노출 확보 기간(주간 보고 12/21 결정): 이 날짜(KST) 전까지 스레드 링크 비율을 낮춘다
# 일시 중지: 이 날짜(KST) 전까지 스레드·워드프레스 발행을 쉬고, 이 날짜부터 자동 재개 (사장님 요청 12/21)
PAUSE_UNTIL = _env("PAUSE_UNTIL", "2026-12-29T00:00")  # KST. 12/29 사장님 결정으로 3줄 특가 형식 재개(그 전 12/21~ 무기한 중지)
LOW_LINK_RATIO = float(_env("LOW_LINK_RATIO", "0.3"))
LOW_LINK_UNTIL = _env("LOW_LINK_UNTIL", "2027-01-04")

# 스레드 글 형식 (12/29 사장님 결정): deal3 = 링크 없는 '3줄 특가' 글 + 상품 카드 이미지, 구매는 프로필 링크(특가 사이트)
# classic = 예전 방식(Claude 글 + 일부 링크 댓글)
THREADS_STYLE = _env("THREADS_STYLE", "deal3")
DEAL3_POSTS_PER_DAY = int(_env("DEAL3_POSTS_PER_DAY", "5"))     # 3줄 특가 하루 발행 수(12/29 사장님 결정)
DEAL3_PRICE_MAX_DAYS = int(_env("DEAL3_PRICE_MAX_DAYS", "7"))  # 가격 확인 뒤 이 날수가 지나면 글로 올리지 않음
OTHER_STORE_PER_DAY = int(_env("OTHER_STORE_PER_DAY", "1"))  # 쿠팡 상품이 있을 때 네이버·컬리 하루 최대 개수
PRIORITY_PRICE = int(_env("PRIORITY_PRICE", "20000"))  # 이 가격 이상 상품을 스레드·사이트에서 먼저(12/30)
SITE_PRICE_DAYS = int(_env("SITE_PRICE_DAYS", "3"))  # 특가 사이트는 확인 뒤 이 날수까지만 가격 숫자를 보여 줌
DEAL3_LINK_REPLY = _env("DEAL3_LINK_REPLY", "1") == "1"  # 특가 글 첫 댓글에 쿠팡 링크(12/30)
DEAL3_MIN_GAP_MINUTES = int(_env("DEAL3_MIN_GAP_MINUTES", "180"))  # 7~23시에 5개를 고르게
CARD_DIR = Path(_env("CARD_DIR", os.path.join(__import__("tempfile").gettempdir(), "autodeal-cards")))  # 저장소 밖(커밋되지 않게)

# --- Claude ---
# subscription: Claude Pro/Max 구독으로 글쓰기 (CLAUDE_CODE_OAUTH_TOKEN 필요, 추가 비용 없음)
# api: Claude API 사용량 과금 (ANTHROPIC_API_KEY 필요)
CLAUDE_BACKEND = _env("CLAUDE_BACKEND",
                      "subscription" if _env("CLAUDE_CODE_OAUTH_TOKEN") and not _env("ANTHROPIC_API_KEY") else "api")
CLAUDE_MODEL = _env("CLAUDE_MODEL", "claude-opus-5-5")
CLAUDE_EFFORT = _env("CLAUDE_EFFORT", "low")     # 짧은 카피라 low로 충분, 비용 절감

# --- Threads ---
THREADS_ACCESS_TOKEN = _env("THREADS_ACCESS_TOKEN")
THREADS_USER_ID = _env("THREADS_USER_ID", "me")

# --- 사이트 ---
SITE_TITLE = _env("SITE_TITLE", "오늘의 핫딜 모음")
SITE_MAX_ITEMS = int(_env("SITE_MAX_ITEMS", "60"))

# 링크 글 본문 끝에 붙는 짧은 광고 표기 (본문만 보고도 광고임을 알 수 있게)
POST_AD_LABEL = _env("POST_AD_LABEL", "(광고 · 쿠팡 파트너스)")

# --- 법적 고지 (공정위 '추천·보증 등에 관한 표시·광고 심사지침') ---
DISCLOSURE = _env(
    "DISCLOSURE",
    "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
)

# 특가 사이트는 세 곳 상품이 섞이므로 모두 밝힌다(12/30)
SITE_DISCLOSURE = _env(
    "SITE_DISCLOSURE",
    "이 사이트는 쿠팡 파트너스·네이버 쇼핑커넥트·컬리 큐레이터 활동의 일환으로, 구매 시 일정액의 수수료를 제공받습니다.",
)


def paused(now) -> bool:
    from datetime import timedelta, timezone
    return now.astimezone(timezone(timedelta(hours=9))).strftime("%Y-%m-%dT%H:%M") < PAUSE_UNTIL
