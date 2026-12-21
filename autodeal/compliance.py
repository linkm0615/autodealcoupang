"""발행 전 자동 검수: 허위·과대광고 표현, AI가 지어낸 숫자, 글자 수 제한.

영상 실험에서 AI가 '없는 내용까지 지어내는' 문제가 있었기 때문에,
사람 검수 대신 이 단계가 마지막 안전장치 역할을 한다.
"""
import re

# 식품·건강·일반 표시광고 리스크 표현 (필요하면 계속 추가)
BANNED = [
    # 질병 치료·예방 암시 (식품표시광고법)
    "치료", "완치", "예방", "항암", "혈당", "혈압", "당뇨", "면역력 강화", "면역력 증진",
    "해독", "디톡스", "독소 배출", "염증", "효능", "특효",
    # 다이어트·체형 효과 단정
    "살 빠", "체지방 감소", "다이어트 효과", "붓기 제거",
    # 근거 없는 최상급·단정 (표시광고법)
    "역대 최저가", "최저가 보장", "100%", "무조건", "부작용 없", "완벽", "1위",
    "의사 추천", "약사 추천", "식약처 인증",
    # 입력 데이터에 없는 정보라 쓰는 순간 지어낸 말이 되는 표현
    "팔린", "판매량", "리뷰", "후기", "별점", "평점", "재고", "품절 임박", "마감 임박", "곧 끝",
]

NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?(?:만|천|억)?")  # "2만"은 "2"와 다른 숫자로 취급
THREADS_LIMIT = 500


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in NUM_RE.findall(text or "")}


def allowed_numbers(product: dict) -> set[str]:
    src = " ".join(str(v) for v in product.values() if v is not None and not isinstance(v, (dict, list)))
    nums = _numbers(src)
    p, op = product.get("price"), product.get("original_price")
    if p and op and op > p:  # 할인 금액·할인율은 코드에서 계산해 허용
        nums.add(str(op - p))
        nums.add(str(round((op - p) / op * 100)))
    nums |= {str(i) for i in range(0, 11)}  # "1개", "2인분" 같은 작은 수는 허용
    return nums


def check(text: str, product: dict) -> list[str]:
    problems = []
    for w in BANNED:
        if w in text:
            problems.append(f"금지 표현: '{w}'")
    invented = _numbers(text) - allowed_numbers(product)
    if invented:
        problems.append(f"근거 없는 숫자: {sorted(invented)}")
    if len(text) > THREADS_LIMIT:
        problems.append(f"글자 수 초과: {len(text)}자")
    return problems


def won(n: int) -> str:
    return f"{n:,}원"


# 상품명에 들어 있으면 상품 자체를 다루지 않는 표현(확인할 수 없는 기간·수량 한정 주장)
NAME_BANNED = ("오늘만", "한정", "마감", "품절임박", "품절 임박", "단하루", "단 하루", "선착순", "마지막 기회", "타임딜 종료")


def risky_name(name: str) -> bool:
    return any(w in name for w in BANNED) or any(w in name.replace(" ", "") for w in (x.replace(" ", "") for x in NAME_BANNED))
