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
