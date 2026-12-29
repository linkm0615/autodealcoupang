"""구글 시트(웹에 게시한 CSV)에서 사장님이 직접 고른 상품을 읽는다.
쿠팡 API 최종 승인 전 '반자동' 모드용. 쿠팡 상품 페이지는 읽지 않는다(정책 위반·계정 정지 위험)."""
import csv
import html
import io
import re
from pathlib import Path

import requests

from . import config

# 시트 첫 줄(제목 행)의 이름 → 내부 키. 띄어쓰기·괄호 설명은 무시하고 앞부분으로 찾는다.
COLUMNS = {
    "링크": "url", "파트너스상품링크": "url", "상품명": "name", "가격": "price", "정가": "original_price",
    "이미지": "image", "수량": "qty", "확인일": "checked", "로켓": "rocket", "카테고리": "category", "메모": None,
}


def _num(v: str) -> int:
    digits = re.sub(r"[^\d]", "", v or "")
    return int(digits) if digits else 0


def checked_iso(v: str, today=None) -> str | None:
    """가격을 확인한 날짜: '2026-12-29' · '12/29' · '12.29' → '2026-12-29'. 없거나 이상하면 None."""
    from datetime import date, datetime, timedelta, timezone
    v = (v or "").strip()
    today = today or datetime.now(timezone(timedelta(hours=9))).date()
    m = re.match(r"^(\d{4})[-./](\d{1,2})[-./](\d{1,2})$", v)
    try:
        if m:
            return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        m = re.match(r"^(\d{1,2})[-./](\d{1,2})$", v)
        if m:
            d = date(today.year, int(m[1]), int(m[2]))
            return (d if d <= today + timedelta(days=1) else d.replace(year=d.year - 1)).isoformat()
    except ValueError:
        return None
    return None


def _key(header: str):
    h = header.lstrip("\ufeff").replace(" ", "")
    for k, v in COLUMNS.items():
        if h.startswith(k):
            return v
    return None


_HREF = re.compile(r'href\s*=\s*"([^"]+)"', re.I)
_ALT = re.compile(r'alt\s*=\s*"([^"]*)"', re.I)
_SRC = re.compile(r'<img[^>]+src\s*=\s*"(https://[a-z0-9.]*coupangcdn\.com/image/affiliate/banner/[^"]+)"', re.I)


def from_html(cell: str) -> tuple[str, str]:
    """파트너스 '이미지+텍스트' HTML 코드에서 (링크, 상품명)을 뽑는다. 쿠팡 페이지는 읽지 않는다.
    이미지 주소는 가격이 박힌 배너일 수 있어 쓰지 않는다."""
    href, alt = _HREF.search(cell or ""), _ALT.search(cell or "")
    return (html.unescape(href.group(1)).strip() if href else "",
            html.unescape(alt.group(1)).strip() if alt else "")


def parse(text: str) -> list[dict]:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return []
    keys = [_key(h) for h in rows[0]]
    items = []
    for row in rows[1:]:
        r = {k: (row[i].strip() if i < len(row) else "") for i, k in enumerate(keys) if k}
        # 링크 칸에 파트너스 HTML 코드를 통째로 붙여넣은 경우: 링크·상품명을 코드에서 꺼낸다
        code = next((c for c in row if "<a" in c and "href" in c), "")
        if code:
            href, alt = from_html(code)
            if href.startswith("https://link.coupang.com/") or href.startswith("https://coupa.ng/"):
                r["url"] = href
                r["name"] = r.get("name") or alt
                src = _SRC.search(code)
                if src:
                    r["banner"] = html.unescape(src.group(1))  # 가격이 박힌 배너 → 위쪽 사진 부분만 잘라 쓴다(card.py)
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
            "qty": r.get("qty", ""),  # 묶음 낱개 수(예: 6). 비우면 상품명 끝에서 찾고, 없으면 총액만 쓴다
            "banner": r.get("banner"),
            "checked": checked_iso(r.get("checked", "")),  # 가격을 확인한 날(없으면 날짜를 쓰지 않음)
            "source": "sheet",
        })
    return items


def local_items() -> list[dict]:
    """저장소의 data/products.csv(채팅으로 받은 상품). 구글시트와 같은 칸을 쓴다."""
    p = config.LOCAL_PRODUCTS_FILE
    return parse(p.read_text(encoding="utf-8-sig")) if p.exists() else []


def merge(*groups: list[dict]) -> list[dict]:
    seen, out = set(), []
    for group in groups:
        for item in group:
            if item["id"] not in seen:
                seen.add(item["id"])
                out.append(item)
    return out


def fetch() -> list[dict]:
    src = config.SHEET_CSV_URL
    remote = []
    try:
        if src.startswith("http"):
            r = requests.get(src, timeout=20)
            r.raise_for_status()
            r.encoding = "utf-8"
            remote = parse(r.text)
        elif src:
            remote = parse(Path(src).read_text(encoding="utf-8"))  # 로컬 테스트용 경로
    except Exception as e:
        print(f"[warn] 구글시트를 읽지 못했습니다(저장소 상품 목록만 사용): {e}")
    return merge(local_items(), remote)
