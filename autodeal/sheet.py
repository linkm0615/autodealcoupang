"""구글 시트(웹에 게시한 CSV)에서 사장님이 직접 고른 상품을 읽는다.
쿠팡 API 최종 승인 전 '반자동' 모드용. 쿠팡 상품 페이지는 읽지 않는다(정책 위반·계정 정지 위험)."""
import csv
import io
import re
from pathlib import Path

import requests

from . import config

# 시트 첫 줄(제목 행)의 이름 → 내부 키. 띄어쓰기·괄호 설명은 무시하고 앞부분으로 찾는다.
COLUMNS = {
    "링크": "url", "파트너스상품링크": "url", "상품명": "name", "가격": "price", "정가": "original_price",
    "이미지": "image", "로켓": "rocket", "카테고리": "category", "메모": None,
}


def _num(v: str) -> int:
    digits = re.sub(r"[^\d]", "", v or "")
    return int(digits) if digits else 0


def _key(header: str):
    h = header.lstrip("\ufeff").replace(" ", "")
    for k, v in COLUMNS.items():
        if h.startswith(k):
            return v
    return None


def parse(text: str) -> list[dict]:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return []
    keys = [_key(h) for h in rows[0]]
    items = []
    for row in rows[1:]:
        r = {k: (row[i].strip() if i < len(row) else "") for i, k in enumerate(keys) if k}
        url = r.get("url", "")
        if not url.startswith("http") or not r.get("name") or not _num(r.get("price")):
            continue  # 예시 행·빈 행·덜 채운 행은 건너뜀
        op = _num(r.get("original_price"))
        price = _num(r.get("price"))
        items.append({
            "id": url,  # 같은 링크는 다시 올리지 않는다
            "name": r["name"],
            "price": price,
            "original_price": op if op > price else None,
            "discount_rate": round((op - price) / op * 100) if op > price else None,
            "image": r.get("image") if (r.get("image") or "").startswith("http") else None,
            "url": url,
            "rocket": (r.get("rocket") or "").upper() in ("O", "Y", "YES", "TRUE", "1", "ㅇ"),
            "free_shipping": False,
            "category": r.get("category", ""),
            "source": "sheet",
        })
    return items


def fetch() -> list[dict]:
    src = config.SHEET_CSV_URL
    if src.startswith("http"):
        r = requests.get(src, timeout=20)
        r.raise_for_status()
        r.encoding = "utf-8"
        return parse(r.text)
    return parse(Path(src).read_text(encoding="utf-8"))  # 로컬 테스트용 경로
