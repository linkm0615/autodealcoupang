"""쿠팡 파트너스 Open API 클라이언트 (골드박스 특가 / 카테고리 베스트)."""
import hashlib
import hmac
import json
import time

import requests

from . import config

DOMAIN = "https://api-gateway.coupang.com"
BASE = "/v2/providers/affiliate_open_api/apis/openapi/v1"


def _authorization(method: str, path: str, query: str) -> str:
    gm = time.gmtime()
    signed_date = time.strftime("%y%m%d", gm) + "T" + time.strftime("%H%M%S", gm) + "Z"
    message = signed_date + method + path + query
    signature = hmac.new(
        config.COUPANG_SECRET_KEY.encode(), message.encode(), hashlib.sha256
    ).hexdigest()
    return (
        f"CEA algorithm=HmacSHA256, access-key={config.COUPANG_ACCESS_KEY}, "
        f"signed-date={signed_date}, signature={signature}"
    )


def _get(path: str, query: str = ""):
    if not (config.COUPANG_ACCESS_KEY and config.COUPANG_SECRET_KEY):
        raise RuntimeError("COUPANG_ACCESS_KEY / COUPANG_SECRET_KEY 가 설정되지 않았습니다.")
    full = BASE + path
    url = DOMAIN + full + (f"?{query}" if query else "")
    r = requests.get(
        url,
        headers={"Authorization": _authorization("GET", full, query),
                 "Content-Type": "application/json;charset=UTF-8"},
        timeout=20,
    )
    r.raise_for_status()
    body = r.json()
    if str(body.get("rCode")) != "0":
        raise RuntimeError(f"쿠팡 API 오류: {body.get('rCode')} {body.get('rMessage')}")
    return body.get("data")


def _normalize(item: dict, source: str) -> dict:
    return {
        "id": str(item.get("productId")),
        "name": item.get("productName", "").strip(),
        "price": int(item.get("productPrice") or 0),
        "original_price": int(item.get("originalPrice") or 0) or None,
        "discount_rate": int(item.get("discountRate") or 0) or None,
        "image": item.get("productImage"),
        "url": item.get("productUrl"),  # 파트너스 추적 링크가 이미 포함됨
        "rocket": bool(item.get("isRocket")),
        "free_shipping": bool(item.get("isFreeShipping")),
        "category": item.get("categoryName") or "",
        "source": source,
    }


def goldbox() -> list[dict]:
    data = _get("/products/goldbox", f"subId={config.COUPANG_SUB_ID}") or []
    return [_normalize(i, "goldbox") for i in data]


def best_in_category(category_id: str, limit: int = 20) -> list[dict]:
    data = _get(f"/products/bestcategories/{category_id}",
                f"limit={limit}&subId={config.COUPANG_SUB_ID}") or []
    return [_normalize(i, f"best:{category_id}") for i in data]


def fetch_candidates(rng) -> list[dict]:
    """골드박스(오늘의 특가) + 무작위 카테고리 베스트 1곳을 합쳐 후보를 만든다."""
    if config.USE_FIXTURES:
        with open(config.ROOT / "fixtures" / "sample_products.json", encoding="utf-8") as f:
            return [_normalize(i, "fixture") for i in json.load(f)]
    if not (config.COUPANG_ACCESS_KEY and config.COUPANG_SECRET_KEY):
        # 쿠팡 API 승인 전: 구글 시트에서 사장님이 고른 상품 사용
        if not config.SHEET_CSV_URL:
            print("[info] 쿠팡 키도, 구글 시트 주소도 없어 이번 회차는 건너뜁니다.")
            return []
        from . import sheet
        try:
            return sheet.fetch()
        except Exception as e:
            print(f"[warn] 구글 시트 읽기 실패: {e}")
            return []
    items = []
    try:
        items += goldbox()
    except Exception as e:  # 한 소스가 실패해도 나머지로 계속 진행
        print(f"[warn] goldbox 실패: {e}")
    if config.CATEGORY_IDS:
        cat = rng.choice(config.CATEGORY_IDS)
        try:
            items += best_in_category(cat)
        except Exception as e:
            print(f"[warn] 카테고리 {cat} 실패: {e}")
    return items
