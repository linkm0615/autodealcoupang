"""'3줄 특가' 스레드 글 (2026-12-29 사장님 결정, 노션 '10트만 쓰레드 X 쿠파스 멀티플' 형식 응용).

본문에는 링크를 넣지 않는다. 구매는 스레드 프로필 링크(특가 사이트)로 받는다.
형식:
    [광고] 쿠팡 파트너스 활동으로 일정액의 수수료를 받습니다.

    생활비 아끼자 🔥
    이 정도면 육개장 컵라면 득템이지~~ 1개에 793원 !! (6개 4,760원)
    이런 거 내가 매일 찾아서 프로필 링크에 모아둬

원문과 달리 '월30만원'처럼 근거 없는 숫자는 쓰지 않고, 최저가·가격 오류는 단정하지 않는다.
"""
import re

from . import compliance, config, store
from .writer import request_copy, short_name, variant

AD_LINE = "[광고] 쿠팡 파트너스 활동으로 일정액의 수수료를 받습니다."  # 쿠팡 기본값. 실제 글은 store.of(p)["ad"]
OPENER = "생활비 아끼자 🔥"  # 생필품·식품 기본값
# 12/30 사장님 지적: 폰·가전까지 '생활비 아끼자'는 어색하다 → 상품 종류별 첫 줄(앞에서부터 처음 맞는 것)
OPENERS = (
    (r"갤럭시|아이폰|iphone|폴드|플립|스마트폰|자급제", ("폰 바꿀 타이밍 보는 중이면 📱", "기변 고민 중이면 이거 봐 📱")),
    (r"에어팟|버즈|이어폰|헤드폰|충전기|어댑터|케이블|노트북|태블릿|아이패드|워치|모니터|키보드|마우스",
     ("전자기기 살 거면 이 가격일 때 💻", "눈여겨보던 사람 여기 👀")),
    (r"캐리어|여행|입장권|호텔|리조트|숙박", ("여행 준비 중이면 ✈️",)),
    (r"패딩|조끼|발열|데님|청바지|니트|코트|운동화|신발|양말|깔창|바라클라바|백팩|가방",
     ("겨울 준비 아직이면 🧥", "이건 쟁여둘 만해 👀")),
    (r"다이어리|만년필|문구|노트", ("새해 준비 중이면 📒",)),
    (r"가전|청소기|가습기|전기요|에어프라이어|밥솥|냉장고|세탁기|건조기|선풍기|히터", ("살림 장만할 때 봐둘 것 🏠",)),
)


def opener(p: dict) -> str:
    name = (p.get("name") or "").lower()
    for pat, lines in OPENERS:
        if re.search(pat, name, re.I):
            return variant({"id": f"{p.get('id')}-o"}, lines)
    if (p.get("price") or 0) >= 100_000:
        return "살 거면 이 가격일 때 👀"
    return OPENER
HOOKS = ("이 정도면 {call} 득템이지~~ {price}",
         "오늘 {call} 가격 좀 봐~~ {price}",
         "{call} 지금 이 가격이야~~ {price}")
# 가격을 확인한 날이 오늘이 아니면 '오늘·지금'을 쓰지 않고 확인 날짜를 붙인다
STALE_HOOKS = ("이 정도면 {call} 득템이지~~ {price}",)
CLOSERS = ("이런 거 내가 매일 찾아서 프로필 링크에 모아둬",
           "좋은 가격 내가 대신 찾아서 프로필 링크에 모아둘게",
           "이런 거 매일 찾아서 프로필 링크에 올려둬")

# 상품명 끝의 수량 표기: "104g, 6개" / "30롤" / "x 12캔"
_QTY_END = re.compile(r"(?:[,x×*]\s*)?(\d{1,3})\s*(개입|개|입|캔|병|팩|봉|롤|구|매|포)\s*$")
_QTY_CELL = re.compile(r"^\s*(\d{1,3})\s*(개입|개|입|캔|병|팩|봉|롤|구|매|포)?\s*$")
_UNIT_WORD = {"개입": "개", "입": "개", "구": "알"}


def unit(p: dict) -> tuple[int, str] | None:
    """(수량, 단위). 시트 '수량' 칸이 우선, 없으면 상품명 끝에서 찾는다. 불확실하면 None → 총액만 쓴다."""
    m = _QTY_CELL.match(str(p.get("qty") or ""))
    if not m:
        if "+" in p["name"]:  # 1+1 같은 묶음 구성은 낱개 수가 모호하다
            return None
        head = re.split(r"[(\[]", p["name"])[0].strip()
        m = _QTY_END.search(head)
        if m and m.group(1) == "1":  # "특란, 15구, 1개"처럼 끝이 1개면 앞 칸의 묶음 수를 본다
            m = _QTY_END.search(re.sub(r",\s*1\s*(개입|개)\s*$", "", head)) or m
    if not m:
        return None
    n = int(m.group(1))
    if not 2 <= n <= 200:
        return None
    return n, _UNIT_WORD.get(m.group(2) or "개", m.group(2) or "개")


def price_parts(p: dict) -> dict:
    """글·카드·사이트에 같은 숫자를 쓰도록 한 곳에서 계산한다."""
    total = compliance.won(p["price"])
    u = unit(p)
    if not u:
        return {"big": total, "label": "", "sub": "", "line": f"{total} !!"}
    n, w = u
    each = compliance.won(round(p["price"] / n))
    return {"big": each, "label": f"1{w}", "sub": f"{n}{w} {total}",
            "line": f"1{w}에 {each} !! ({n}{w} {total})", "qty": n, "unit_price": round(p["price"] / n)}


CALL_SYSTEM = """너는 쇼핑몰 상품명을 사람들이 평소 부르는 짧은 이름으로 바꾼다.
- 2~12자, 한국어 명사구 하나. 예: '오뚜기 육개장 컵 104g, 6개' → '육개장 컵라면', '핀즈 외풍차단 비닐 창문 방풍비닐' → '방풍비닐'.
- 상품명에 없는 특징·효능·수식어를 붙이지 않는다. 숫자·용량·수량은 넣지 않는다.
- 유명 브랜드명은 넣어도 되지만 없어도 된다."""
CALL_SCHEMA = {"type": "object", "properties": {"call": {"type": "string"}},
               "required": ["call"], "additionalProperties": False}


def _fallback_call(p: dict) -> str:
    words = short_name(p["name"]).split()
    call = ""
    for w in words[:3]:
        if len(call) + len(w) + 1 > 14:
            break
        call = f"{call} {w}".strip()
    return call or words[0][:14]


CALL_BANNED = ("최저", "최고", "역대", "1등", "대박", "특가", "할인")


def call_ok(call: str, p: dict) -> bool:
    call = (call or "").strip()
    return (not any(w in call for w in CALL_BANNED) and 2 <= len(call) <= 14 and not re.search(r"\d", call) and "\n" not in call
            and not compliance.check(call, p) and not compliance.risky_name(call))


def nickname(p: dict) -> tuple[str, str]:
    """(호칭, 작성자). Claude는 호칭만 짓는다 — 숫자·문장은 전부 코드가 쓴다."""
    if not config.MOCK_LLM:
        try:
            out = request_copy(f"상품명: {p['name']}", CALL_SYSTEM, CALL_SCHEMA)
            if call_ok(out.get("call"), p):
                return out["call"].strip(), "claude(call)"
            print(f"[info] 호칭 검수 반려: {out.get('call')!r}")
        except Exception as e:
            print(f"[warn] Claude 호칭 실패: {e}")
    return _fallback_call(p), "template"


def checked_date(p: dict):
    from datetime import date
    try:
        return date.fromisoformat(p.get("checked") or "")
    except ValueError:
        return None


def today_kst():
    from datetime import datetime, timedelta, timezone
    return datetime.now(timezone(timedelta(hours=9))).date()


def price_age(p: dict, today=None) -> int | None:
    """가격 확인 뒤 지난 날수. 확인 날짜가 없으면 None."""
    d = checked_date(p)
    return None if d is None else ((today or today_kst()) - d).days


def write(p: dict, today=None) -> dict:
    today = today or today_kst()
    call, writer = nickname(p)
    parts = price_parts(p)
    d = checked_date(p)
    hooks = HOOKS if d == today else STALE_HOOKS
    if d and d != today:
        parts = {**parts, "line": f"{parts['line']} ({d.month}/{d.day} 확인)"}
    hook = variant(p, hooks).format(call=call, price=parts["line"])
    closer = variant({"id": f"{p.get('id')}-c"}, CLOSERS)
    post = "\n".join([store.of(p)["ad"], "", opener(p), hook, closer])
    checked = {**p, **{k: parts[k] for k in ("qty", "unit_price") if k in parts}}
    problems = compliance.check(post, checked)
    if problems:  # 호칭 때문이면 안전한 이름으로 한 번 더
        call, writer = _fallback_call(p), "template(fallback)"
        hook = variant(p, hooks).format(call=call, price=parts["line"])
        post = "\n".join([store.of(p)["ad"], "", opener(p), hook, closer])
        problems = compliance.check(post, checked)
    return {"post": post, "call": call, "writer": writer, "hook": "3줄 특가",
            "parts": parts, "problems": problems}
