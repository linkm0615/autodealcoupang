"""제휴 쇼핑몰 구분(12/30): 링크 주소로 쿠팡·네이버·컬리를 가려 광고 표기와 버튼 문구를 맞춘다.
공정위 추천·보증 심사지침: 어느 제휴 활동으로 수수료를 받는지 글마다 정확히 밝힌다."""
from urllib.parse import urlparse

STORES = {
    "coupang": {"name": "쿠팡", "program": "쿠팡 파트너스",
                "ad": "[광고] 쿠팡 파트너스 활동으로 일정액의 수수료를 받습니다.",
                "disclosure": "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."},
    "naver": {"name": "네이버", "program": "네이버 쇼핑커넥트",
              "ad": "[광고] 네이버 쇼핑커넥트 활동으로 일정액의 수수료를 받습니다.",
              "disclosure": "이 포스팅은 네이버 쇼핑커넥트 활동의 일환으로, 판매 시 일정액의 수수료를 제공받습니다."},
    "kurly": {"name": "컬리", "program": "컬리 큐레이터",
              "ad": "[광고] 컬리 큐레이터 활동으로 일정액의 수수료를 받습니다.",
              "disclosure": "이 포스팅은 컬리 큐레이터 활동의 일환으로, 판매 시 일정액의 수수료를 제공받습니다."},
}


def key(url: str | None) -> str:
    host = (urlparse(url or "").hostname or "").lower()
    if "naver" in host:
        return "naver"
    if "kurly" in host:
        return "kurly"
    return "coupang"


def of(p: dict | str) -> dict:
    url = p if isinstance(p, str) else (p.get("url") if p else "")
    return {"key": key(url), **STORES[key(url)]}


_OG_CACHE: dict[str, str | None] = {}


def og_image(url: str) -> str | None:
    """네이버·컬리 링크의 대표 사진(og:image). 쿠팡 페이지는 읽지 않는다(사장님 지시·정책)."""
    import html
    import re
    import requests
    if key(url) == "coupang":
        return None
    if url in _OG_CACHE:
        return _OG_CACHE[url]
    found = None
    try:
        r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0 (compatible; autodeal)"})
        m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', r.text) or \
            re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image', r.text)
        if m and m.group(1).startswith("http"):
            found = html.unescape(m.group(1))
    except Exception as e:
        print(f"[warn] 대표 사진을 찾지 못했습니다: {e}")
    _OG_CACHE[url] = found
    return found


def fill(items: list[dict], state: dict | None, today_iso: str) -> list[dict]:
    """시트에 확인일·이미지 칸이 없는 상품 보완(12/30):
    - 확인일이 없으면 시트에서 처음 본 날을 가격 확인일로 쓴다(올린 날 가격이라고 보고, 7일 뒤 자동 제외).
    - 네이버·컬리 상품은 이미지가 없으면 링크의 대표 사진을 쓴다."""
    seen = state.setdefault("first_seen", {}) if state is not None else {}
    for p in items:
        if p.get("source") != "sheet":
            continue
        if not p.get("checked"):
            p["checked"] = seen.setdefault(p["id"], today_iso)
        if not p.get("image") and not p.get("banner") and key(p.get("url")) != "coupang":
            p["image"] = og_image(p["url"])
    return items
