"""Claude로 스레드 카피를 쓰고, 검수에 통과하지 못하면 다시 쓰거나 안전한 템플릿으로 대체한다."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

from . import compliance, config

SKILL_FILE = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "threads-deal-copy" / "SKILL.md"
PROMPT_MARK = "<!-- PROMPT START -->"

_FALLBACK_SYSTEM = """너는 스레드(Threads)에서 '오늘 괜찮은 특가'를 친구에게 알려주듯 공유하는 계정의 카피라이터다.
- 첫 줄은 가격 메리트나 생활 장면. 질문으로 시작하지 않는다. 존댓말 구어체 3~5줄, 이모지 최대 1개, 해시태그 없음.
- 입력에 있는 사실과 숫자만 쓴다. 효능·후기·판매량·순위·재고·최저가·배송일 약속 금지."""


def load_system() -> str:
    """글쓰기 지침은 스킬 파일(.claude/skills/threads-deal-copy/SKILL.md) 한 곳에서 관리한다."""
    try:
        text = SKILL_FILE.read_text(encoding="utf-8")
    except OSError:
        return _FALLBACK_SYSTEM
    return text.split(PROMPT_MARK, 1)[1].strip() if PROMPT_MARK in text else _FALLBACK_SYSTEM


SYSTEM = load_system()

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
    if p.get("reuse"):
        lines.append("[재소개 글] 이 상품은 며칠 전에 소개한 적이 있다. 가격은 그때 확인한 값이라 지금은 다를 수 있다. "
                     "'지금 ○원'이라고 쓰지 말고 '제가 봤을 땐 ○원이었어요'처럼 쓰고, 가격은 바뀔 수 있다고 한 줄 덧붙인다. "
                     "'다시', '또' 같은 말로 재소개임을 강조하지 않는다.")
    if p.get("source") == "goldbox":
        lines.append("오늘의 골드박스(하루 특가) 상품")
    return "\n".join(lines)


def variant(p: dict, choices):
    key = str(p.get("id") or p["name"]).encode("utf-8")
    return choices[int.from_bytes(hashlib.sha256(key).digest()[:4], "big") % len(choices)]


# (키워드, 생활 장면 한 줄, 판단 기준 한 줄) — 기본 문구(Claude 미사용 시)에 쓴다. 성능 주장 금지.
CHECKS = (
    (("밀대", "걸레", "청소솔", "브러쉬", "클리너"),
     "청소 도구는 바꿀 타이밍 놓치면 계속 미루게 돼요",
     "쓸 곳 표면에 맞는지만 확인해 보세요"),
    (("선반", "트롤리", "수납"),
     "틈새 공간 그냥 두기 아까울 때 보여서요",
     "놓을 자리 폭이랑 깊이부터 재 보세요"),
    (("감귤", "고구마", "과일", "사과", "귤"),
     "제철 먹거리는 장보기 전에 가격부터 보게 되더라고요",
     "중량이랑 구성부터 비교해 보세요"),
    (("강아지", "고양이", "반려"),
     "반려동물 용품은 사이즈가 제일 고민이에요",
     "치수표부터 확인해 보세요"),
)
DEFAULT_CHECK = ("필요할 때 가격 괜찮은 걸 보면 메모해 둬요",
                 "필요한 옵션이 들어 있는지 확인해 보세요")


def purchase_checks(p: dict) -> tuple[str, str]:
    return next(((scene, check) for words, scene, check in CHECKS if any(w in p["name"] for w in words)),
                DEFAULT_CHECK)


def short_name(name: str) -> str:
    """쇼핑몰 상품명을 사람이 부르는 이름으로 줄인다(첫 쉼표 앞, 최대 6단어). 새 단어는 만들지 않는다."""
    head = re.split(r"[,+(\[]", name)[0].strip()
    words = head.split()
    return " ".join(words[:6]) if words else name


# 스킬 파일의 '훅 유형 5가지'와 같은 이름을 쓴다. 질문형은 일부러 넣지 않는다.
THREAD_FORMATS = ("상황 공감", "가격 앵커", "이런 분께", "한 줄 발견", "고르는 기준")
REPLY_LINE = "옵션이랑 가격 여기서 볼 수 있어요"


def _template(p: dict, with_link: bool, fmt: str | None = None) -> dict:
    """Claude가 실패하거나 검수를 통과하지 못할 때 쓰는, 사실만 담은 안전한 문구."""
    short = short_name(p["name"])
    price = compliance.won(p["price"])
    has_anchor = bool(p.get("original_price") and p["original_price"] > p["price"])
    scene, check = purchase_checks(p)
    fmt = fmt or variant(p, THREAD_FORMATS)
    now = "봤을 땐" if p.get("reuse") else "지금"
    if fmt == "이런 분께" or (fmt == "가격 앵커" and not has_anchor):
        fmt = "상황 공감"  # 대상 설정은 Claude만 쓴다(기본 문구로 지어내지 않음)
    layout = {
        "상황 공감": [scene, f"{short}, {now} {price}", check],
        "가격 앵커": [f"정가 {compliance.won(p['original_price'])}인데 {now} {price}" if has_anchor else "",
                  short, check],
        "한 줄 발견": [f"{short} {price}에 보여서 공유해요", check],
        "고르는 기준": [f"고를 때는 {check}", f"{short}, {now} {price}"],
    }
    lines = [l for l in layout[fmt] if l]
    if p.get("reuse"):
        lines.append("가격은 바뀔 수 있어요")
    if p.get("rocket"):
        lines.append("로켓배송 상품이에요")
    if not with_link:
        lines.append(f"쿠팡에서 {short} 검색하면 나와요")
    return {"post": "\n".join(lines), "reply_line": REPLY_LINE if with_link else "", "hook": fmt}


def _ask_claude(p: dict, with_link: bool, feedback: str | None, fmt: str | None = None,
                recent: list[str] | None = None) -> dict:
    mode = (
        "본문에는 링크를 넣지 않는다. 링크는 바로 아래 댓글에 따로 단다."
        if with_link
        else "이 글에는 링크를 달지 않는다. 궁금하면 쿠팡에서 상품명으로 찾아보라는 식으로 마무리한다. reply_line은 빈 문자열로 둔다."
    )
    fmt = fmt or variant(p, THREAD_FORMATS)
    if fmt == "가격 앵커" and not (p.get("original_price") and p["original_price"] > p["price"]):
        fmt = "상황 공감"
    user = f"[상품 정보]\n{_product_brief(p)}\n\n[이번 글 형식]\n훅 유형: {fmt}\n{mode}"
    if recent:
        user += ("\n\n[최근 글 첫 줄 — 이 문장들과 같은 끝맺음(예: '~더라고요')·같은 문장 구조를 쓰지 마라]\n"
                 + "\n".join(f"- {line}" for line in recent))
    if feedback:
        user += f"\n\n[이전 시안이 검수에서 반려된 이유 - 고쳐서 다시 써라]\n{feedback}"

    out = request_copy(user, SYSTEM, SCHEMA)
    out["hook"] = fmt
    return out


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


def write(p: dict, with_link: bool, channel: str = "threads", hook: str | None = None,
          recent: list[str] | None = None) -> dict:
    if channel != "threads":
        from .channels import CHANNELS

        return CHANNELS[channel].write(p, with_link)
    if config.MOCK_LLM:
        out = _template(p, with_link, hook)
        out["writer"] = "template(mock)"
        return out

    feedback = None
    for attempt in range(2):
        try:
            out = _ask_claude(p, with_link, feedback, hook, recent)
        except Exception as e:
            print(f"[warn] Claude 호출 실패: {e}")
            break
        problems = compliance.check(out["post"] + "\n" + out.get("reply_line", ""), p)
        if not problems:
            out["writer"] = f"claude(try {attempt + 1})"
            return out
        print(f"[info] 검수 반려 → 재작성: {problems}")
        feedback = "\n".join(problems)

    out = _template(p, with_link, hook)
    out["writer"] = "template(fallback)"
    return out
