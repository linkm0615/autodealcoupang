"""Claude로 스레드 카피를 쓰고, 검수에 통과하지 못하면 다시 쓰거나 안전한 템플릿으로 대체한다."""
import hashlib
import json
import subprocess

from . import compliance, config

SYSTEM = """너는 스레드(Threads)에서 '오늘 괜찮은 특가'를 친구에게 알려주듯 공유하는 계정의 카피라이터다.

[글쓰기 원칙]
- 첫 줄에서 바로 가격 메리트나 상황 공감으로 시선을 잡는다. 인사말, "여러분" 같은 서두는 쓰지 않는다.
- 광고 문구처럼 보이지 않게, 실제 사람이 쓴 짧은 구어체로 쓴다. 3~5줄, 줄바꿈으로 리듬을 만든다.
- 이모지는 최대 1개, 해시태그는 쓰지 않는다.
- "최고의", "강력 추천", "역대급", "인생템" 같은 뻔한 과장 표현은 쓰지 않는다.
- 누가 언제 쓰면 좋은지(구체적인 생활 장면)로 가치를 보여준다.

[사실 규칙 - 반드시 지킨다]
- 입력된 상품 정보에 있는 사실만 쓴다. 성분, 효능, 후기, 판매량, 순위, 재고, 마감 시간을 지어내지 않는다.
- 숫자는 입력에 있는 숫자(가격, 정가, 할인율, 상품명 속 용량·수량)만 쓴다.
- 건강·질병·다이어트 효과를 암시하지 않는다. "최저가", "1위", "100%" 같은 단정 표현을 쓰지 않는다.
- 가격은 쓰는 시점 기준이며 바뀔 수 있으니 "지금" 정도로만 표현한다.
- 배송 도착일(내일 도착 등)을 약속하지 않는다."""

SCHEMA = {
    "type": "object",
    "properties": {
        "post": {"type": "string", "description": "본문. 링크 없음. 300자 이내."},
        "reply_line": {"type": "string", "description": "링크 댓글 첫 줄. 한 문장, 40자 이내."},
    },
    "required": ["post", "reply_line"],
    "additionalProperties": False,
}


def _product_brief(p: dict) -> str:
    lines = [f"상품명: {p['name']}", f"현재 가격: {compliance.won(p['price'])}"]
    if p.get("original_price") and p["original_price"] > p["price"]:
        lines.append(f"정가: {compliance.won(p['original_price'])}")
        lines.append(f"할인 금액: {compliance.won(p['original_price'] - p['price'])}")
    if p.get("discount_rate"):
        lines.append(f"할인율: {p['discount_rate']}%")
    if p.get("rocket"):
        lines.append("로켓배송 상품")
    if p.get("free_shipping"):
        lines.append("무료배송")
    if p.get("category"):
        lines.append(f"카테고리: {p['category']}")
    if p.get("source") == "goldbox":
        lines.append("오늘의 골드박스(하루 특가) 상품")
    return "\n".join(lines)


def variant(p: dict, choices):
    key = str(p.get("id") or p["name"]).encode("utf-8")
    return choices[int.from_bytes(hashlib.sha256(key).digest()[:4], "big") % len(choices)]


CHECKS = (
    (("밀대", "걸레", "청소솔", "브러쉬", "클리너"), "청소할 표면에 쓸 수 있는지 확인해 보세요.", "사용 가능한 표면과 교체용품을 살펴보세요."),
    (("선반", "트롤리", "수납"), "놓아둘 곳의 폭과 깊이를 재 보세요.", "본체 크기와 이동에 필요한 공간을 비교해 보세요."),
    (("감귤", "고구마", "과일"), "중량과 구성, 보관 방법을 확인해 보세요.", "먹을 양에 맞는 중량과 상품 구성을 비교해 보세요."),
    (("강아지", "고양이", "반려"), "반려동물에 맞는 치수인지 확인해 보세요.", "판매 페이지의 치수표와 실측값을 비교해 보세요."),
)


def purchase_checks(p: dict) -> tuple[str, str]:
    return next(((first, second) for words, first, second in CHECKS if any(w in p["name"] for w in words)),
                ("필요한 옵션과 구성품이 들어 있는지 확인해 보세요.", "배송비를 포함한 결제 금액을 비교해 보세요."))


THREAD_FORMATS = ("가격부터", "질문과 답", "구매 체크", "비교 기준", "상품명부터")


def _template(p: dict, with_link: bool) -> dict:
    """Claude가 실패하거나 검수를 통과하지 못할 때 쓰는, 사실만 담은 안전한 문구."""
    name = p["name"]
    price = f"수집 기준 {compliance.won(p['price'])}"
    if p.get("original_price") and p["original_price"] > p["price"]:
        price += f" (정가 {compliance.won(p['original_price'])})"
    first, second = purchase_checks(p)
    layout = {
        "가격부터": [price, name, first],
        "질문과 답": ["주문 전에 뭘 확인할까요?", name, second, price],
        "구매 체크": [name, "구매 전 체크", first, price],
        "비교 기준": [second, name, price],
        "상품명부터": [name, price, second],
    }
    lines = layout[variant(p, THREAD_FORMATS)]
    if p.get("rocket"):
        lines.append("로켓배송 상품이에요.")
    if not with_link:
        lines.append("자세한 조건은 쿠팡 상품 페이지에서 확인하세요.")
    return {"post": "\n".join(lines), "reply_line": "쿠팡에서 옵션과 결제 가격 확인"}


def _ask_claude(p: dict, with_link: bool, feedback: str | None) -> dict:
    mode = (
        "본문에는 링크를 넣지 않는다. 링크는 바로 아래 댓글에 따로 단다."
        if with_link
        else "이 글에는 링크를 달지 않는다. 궁금하면 쿠팡에서 상품명으로 찾아보라는 식으로 마무리한다. reply_line은 빈 문자열로 둔다."
    )
    user = f"[상품 정보]\n{_product_brief(p)}\n\n[이번 글 형식]\n구성: {variant(p, THREAD_FORMATS)}\n{mode}"
    if feedback:
        user += f"\n\n[이전 시안이 검수에서 반려된 이유 - 고쳐서 다시 써라]\n{feedback}"

    return request_copy(user, SYSTEM, SCHEMA)


def request_copy(user: str, system: str, schema: dict) -> dict:
    """채널별 프롬프트와 스키마를 공통 Claude 백엔드로 보낸다."""
    if config.CLAUDE_BACKEND == "subscription":
        return _ask_claude_code(user, system, schema)

    import anthropic  # 필요할 때만 import

    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": config.CLAUDE_EFFORT,
                       "format": {"type": "json_schema", "schema": schema}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # 안전 분류기가 거절하면 서버가 다른 모델로 자동 재시도
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("Claude가 요청을 거절했습니다.")
    text = next(b.text for b in resp.content if b.type == "text")
    return json.loads(text)


def _ask_claude_code(user: str, system: str = SYSTEM, schema: dict = SCHEMA) -> dict:
    """Claude 구독(Pro/Max)으로 글쓰기: Claude Code CLI를 도구 없이 한 번만 호출한다.
    추가 결제 없이 구독 사용량 안에서 처리된다."""
    cmd = ["claude", "-p", user,
           "--output-format", "json",
           "--tools", "",                       # 파일·명령 실행 도구 없이 글만 쓰게 함
           "--system-prompt", system,
           "--json-schema", json.dumps(schema, ensure_ascii=False)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        raise RuntimeError(f"claude CLI 실패: {r.stderr[-300:] or r.stdout[-300:]}")
    data = json.loads(r.stdout)
    if data.get("is_error"):
        raise RuntimeError(f"claude CLI 오류: {data.get('result')}")
    out = data.get("structured_output") or json.loads(data["result"])
    if schema is SCHEMA:
        return {"post": out["post"], "reply_line": out.get("reply_line", "")}
    return out


def write(p: dict, with_link: bool, channel: str = "threads") -> dict:
    if channel != "threads":
        from .channels import CHANNELS

        return CHANNELS[channel].write(p, with_link)
    if config.MOCK_LLM:
        out = _template(p, with_link)
        out["writer"] = "template(mock)"
        return out

    feedback = None
    for attempt in range(2):
        try:
            out = _ask_claude(p, with_link, feedback)
        except Exception as e:
            print(f"[warn] Claude 호출 실패: {e}")
            break
        problems = compliance.check(out["post"] + "\n" + out.get("reply_line", ""), p)
        if not problems:
            out["writer"] = f"claude(try {attempt + 1})"
            return out
        print(f"[info] 검수 반려 → 재작성: {problems}")
        feedback = "\n".join(problems)

    out = _template(p, with_link)
    out["writer"] = "template(fallback)"
    return out
