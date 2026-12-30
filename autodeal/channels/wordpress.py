"""검수한 구매 가이드를 WordPress REST API에 발행한다."""

import csv
import hashlib
import io
import json
import os
import random
import re
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urljoin, urlsplit

import requests

from .. import compliance, config, coupang, sheet, writer

NAME = "wordpress"
POSTS_PER_DAY = 10
KST = timezone(timedelta(hours=9))
# 12/30: 네이버 쇼핑커넥트·컬리 큐레이터 링크도 특가 사이트에 싣는다
PARTNER_HOSTS = ("naver.me", "naver.com", "kurly.com")
LINK_HOSTS = {"link.coupang.com", "www.coupang.com", "m.coupang.com", "coupang.com"}
TOPICS = {
    "options": ("구매 전 체크리스트", "선택 전에 볼 항목", "옵션별 구성품과 추가금이 같은지 확인하세요."),
    "budget": ("구매 예산 확인", "얼마를 기준으로 비교할까요?", "쿠폰 적용 조건과 배송비를 합친 결제 금액을 비교해 보세요."),
    "returns": ("교환·반품 확인 가이드", "주문을 바꿔야 한다면", "교환 가능 조건과 반품 배송비를 판매 페이지에서 확인하세요."),
    "fit": ("사용 환경에 맞게 고르는 법", "실제로 쓸 환경부터 확인하세요", "사용할 공간이나 보관 장소에 맞는 옵션인지 살펴보세요."),
    "compare": ("옵션 비교 가이드", "비교할 때 기준을 맞추세요", "비슷한 상품끼리는 같은 구성과 수량을 기준으로 가격을 비교하세요."),
}
SKILL_FILE = writer.SKILL_FILE.parent.parent / "wordpress-deal-post" / "SKILL.md"
_FALLBACK_SYSTEM = (
    "상품 자료를 보고 topic(options·budget·returns·fit·compare 중 하나)과 소개문 intro 2~3문장(200자 이내, 존댓말)을 쓴다. "
    "상품 자료의 사실만 쓰고, 숫자는 상품명 속 숫자와 현재 가격만 쓴다. 효능·후기·판매량·순위·최저가·배송일·링크 금지."
)


def load_system() -> str:
    try:
        text = SKILL_FILE.read_text(encoding="utf-8")
    except OSError:
        return _FALLBACK_SYSTEM
    return text.split(writer.PROMPT_MARK, 1)[1].strip() if writer.PROMPT_MARK in text else _FALLBACK_SYSTEM


SYSTEM = load_system()
SCHEMA = {
    "type": "object",
    "properties": {"topic": {"type": "string", "enum": list(TOPICS)},
                   "intro": {"type": "string", "description": "소개 2~3문장, 200자 이내"}},
    "required": ["topic", "intro"],
    "additionalProperties": False,
}
EXTRA_BANNED = ("최저가", "오늘 도착", "내일 도착", "도착 보장")


def https_url(value: str | None):
    if not value or any(ch.isspace() or ord(ch) < 32 or ch == "\\" for ch in value):
        return None
    try:
        url = urlsplit(value)
        if url.scheme == "https" and url.hostname and not url.username and not url.password and url.port in (None, 443):
            return url
    except ValueError:
        return None
    return None


def allowed_product(product: dict) -> bool:
    url = https_url(product.get("url"))
    name = product["name"]
    return bool(
        url and (url.hostname in LINK_HOSTS
                 or any(url.hostname == h or url.hostname.endswith("." + h) for h in PARTNER_HOSTS))
        and product["price"] > 0
        and name and not compliance.risky_name(name) and not any(word in name for word in EXTRA_BANNED)
        and not re.search(r"https?://|[<>]", name, re.IGNORECASE)
    )


def fetch_candidates(rng) -> list[dict]:
    if config.USE_FIXTURES or (config.COUPANG_ACCESS_KEY and config.COUPANG_SECRET_KEY):
        return coupang.fetch_candidates(rng)
    local = sheet.local_items()  # 채팅으로 받은 상품(data/products.csv)
    try:
        return sheet.merge(local, _sheet_candidates())
    except Exception as e:
        print(f"[warn] 구글시트를 읽지 못했습니다(저장소 상품 목록만 사용): {e}")
        return local


def _sheet_candidates() -> list[dict]:
    source = config.SHEET_CSV_URL
    if not source:
        return []
    if source.startswith(("http://", "https://")):
        url = https_url(source)
        if not url or url.hostname != "docs.google.com" or not url.path.startswith("/spreadsheets/"):
            raise ValueError("WordPress 시트 소스에는 Google 스프레드시트 CSV 주소를 사용하세요.")
        try:
            for _ in range(3):
                response = requests.get(source, timeout=20, allow_redirects=False)
                if response.status_code == 200:
                    text = response.content.decode("utf-8-sig")
                    break
                if not response.is_redirect:
                    raise RuntimeError("Google 시트에서 CSV 응답을 받지 못했습니다.")
                source = urljoin(source, response.headers["Location"])
                redirect = https_url(source)
                if not redirect or not (redirect.hostname == "docs.google.com" or
                                        redirect.hostname.endswith(".googleusercontent.com")):
                    raise RuntimeError("Google 외부의 CSV 리디렉션은 지원하지 않습니다.")
            else:
                raise RuntimeError("Google 시트 CSV 리디렉션 횟수를 초과했습니다.")
        except (requests.RequestException, UnicodeError):
            raise RuntimeError("Google 시트 CSV를 읽지 못했습니다.") from None
    else:
        text = Path(source).read_text(encoding="utf-8-sig")
    return parse_csv(text)


def parse_csv(text: str) -> list[dict]:
    rows = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    header = next(rows, [])
    header = [field.replace("파트너스 상품 링크", "링크", 1) for field in header]
    if not header:
        return []
    prices = [i for i, field in enumerate(header) if sheet._key(field) in {"price", "original_price"}]
    normal = io.StringIO()
    output = csv.writer(normal)
    output.writerow(header)
    for row in rows:
        # 공용 파서에 보내기 전에 가격이 범위·음수·소수가 아닌 실제 원화 정수인지 확인한다.
        for i in prices:
            if i < len(row) and not re.fullmatch(r"(?:[0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3})+)(?:\s*원)?", row[i].strip()):
                row[i] = ""
        output.writerow(row)
    return sheet.parse(normal.getvalue())


def intro_problems(intro: str, product: dict) -> list[str]:
    """블로그 소개문 검수: build()와 같은 엄격한 기준(상품명·현재 가격 숫자만 허용)."""
    problems = compliance.check(intro, {"name": product["name"], "price": product["price"]})
    problems += [f"금지 표현: '{w}'" for w in EXTRA_BANNED if w in intro]
    if "http" in intro or "www." in intro:
        problems.append("링크 포함")
    if not intro.strip() or len(intro) > 300:
        problems.append(f"길이 부적합: {len(intro)}자")
    if intro.strip().splitlines()[0].rstrip().endswith("?") if intro.strip() else False:
        problems.append("질문으로 시작")
    return problems


def write(product: dict, with_link: bool) -> dict:
    copy = {"topic": writer.variant(product, tuple(TOPICS)), "writer": "template"}
    if config.MOCK_LLM or os.getenv("WP_USE_AI") != "1":
        return copy
    base = writer._product_brief(product)
    feedback = ""
    for attempt in range(2):
        try:
            result = writer.request_copy(base + feedback, SYSTEM, SCHEMA)
        except Exception:
            print("[warn] WordPress 카피 생성 실패. 기본 문구를 사용합니다.")
            break
        topic = result.get("topic") if isinstance(result, dict) else None
        intro = result.get("intro", "") if isinstance(result, dict) else ""
        if isinstance(topic, str) and topic in TOPICS:
            copy["topic"] = topic
            problems = intro_problems(intro if isinstance(intro, str) else "", product)
            if not problems:
                return {"topic": topic, "intro": intro.strip(), "writer": f"claude(try {attempt + 1})"}
            print(f"[info] WordPress 소개문 검수 반려 → 재작성: {problems}")
            feedback = "\n\n[이전 소개문 반려 이유 - 고쳐서 다시 써라]\n" + "\n".join(problems)
        else:
            feedback = "\n허용된 항목 이름만 topic 값으로 선택한다."
    return copy


def build(product: dict, copy: dict, with_link: bool) -> dict:
    if not allowed_product(product):
        raise ValueError("상품명·가격 또는 파트너스 링크 검수 실패")
    name = product["name"]
    topic = copy["topic"]
    suffix, heading, advice = TOPICS[topic]
    title = f"{name} {suffix}"
    details = [f"수집 시점 가격 {compliance.won(product['price'])}. 결제 가격은 달라질 수 있습니다."]
    if product.get("rocket"):
        details.append("로켓배송 상품입니다.")
    if product.get("free_shipping"):
        details.append("수집 시점에 무료배송으로 표시된 상품입니다.")
    first = writer.purchase_checks(product)[1]
    second = "배송비를 포함한 결제 금액도 함께 비교해 보세요."
    intro = copy.get("intro", "")
    if intro and intro_problems(intro, product):
        intro = ""  # 검수를 통과하지 못한 소개문은 싣지 않는다
    button = "쿠팡에서 상품 옵션과 가격 확인"

    visible = "\n".join([config.DISCLOSURE, intro, title, *details, heading, advice, first, second, button if with_link else ""])
    # 추적 URL 속 숫자나 기본 검수기가 관대하게 허용하는 작은 수도 상품 카피의 근거로 사용하지 않는다.
    if compliance.check(visible, {"name": name, "price": product["price"]}):
        raise ValueError("WordPress 완성 글의 compliance.check 검수 실패")
    if any(word in visible for word in EXTRA_BANNED):
        raise ValueError("WordPress 금지 표현 검수 실패")
    if not all(word in config.DISCLOSURE for word in ("쿠팡", "파트너스", "수수료")):
        raise ValueError("대가성 고지 문구를 확인하세요.")

    content = [f"<p>{escape(config.DISCLOSURE)}</p>"]
    if intro:
        content.append(f"<p>{escape(intro)}</p>")
    image = https_url(product.get("image"))
    if os.getenv("WP_USE_PRODUCT_IMAGES") == "1" and image and image.hostname.endswith(".coupangcdn.com"):
        content.append(f'<figure><img src="{escape(product["image"])}" alt="{escape(name)}" loading="lazy"></figure>')
    facts = [f"<p>{escape(text)}</p>" for text in details]
    checks = [f"<h2>{escape(heading)}</h2>", f"<p>{escape(advice)}</p>"]
    if topic in {"options", "compare"}:
        checks.append(f"<ul><li>{escape(first)}</li><li>{escape(second)}</li></ul>")
    else:
        checks.extend([f"<p>{escape(first)}</p>", f"<p>{escape(second)}</p>"])
    content += facts + checks if topic in {"budget", "returns"} else checks + facts
    if with_link:
        content.append(f'<p><a href="{escape(product["url"])}" rel="sponsored nofollow">{button}</a></p>')
    slug = hashlib.sha256(product["id"].encode("utf-8")).hexdigest()[:24]
    return {"title": title, "slug": "autodeal-" + slug, "content": "\n".join(content),
            "excerpt": advice, "status": "publish"}


def publish(payload: dict) -> str:
    if config.DRY_RUN or config.USE_FIXTURES:
        raise RuntimeError("테스트 모드에서는 WordPress 요청을 전송하지 않습니다.")
    base = os.getenv("WP_URL", "").rstrip("/")
    user = os.getenv("WP_USER")
    password = os.getenv("WP_APP_PASSWORD")
    url = https_url(base)
    if not url or url.query or url.fragment:
        raise ValueError("WordPress HTTPS 사이트 주소를 설정하세요.")
    if re.fullmatch(r"[a-z0-9-]+\.wordpress\.com", url.hostname):
        token = os.getenv("WP_COM_ACCESS_TOKEN", "").strip()
        if not token or any(ch.isspace() for ch in token):
            raise ValueError("WordPress.com 계정의 OAuth 액세스 토큰을 설정하세요.")
        endpoint = f"https://public-api.wordpress.com/wp/v2/sites/{url.hostname}/posts"
        credentials = {"headers": {"Authorization": f"Bearer {token}"}}
    else:
        if not user or not password:
            raise ValueError("WordPress 사용자명과 애플리케이션 비밀번호를 설정하세요.")
        endpoint = base + "/wp-json/wp/v2/posts"
        credentials = {"auth": (user, password)}

    def response_data(method, **kwargs):
        try:
            response = requests.request(method, endpoint, timeout=30, allow_redirects=False, **credentials, **kwargs)
            if response.status_code not in (200, 201):
                raise RuntimeError(f"WordPress REST API 오류 (HTTP {response.status_code})")
            return response.json()
        except (requests.RequestException, ValueError):
            raise RuntimeError("WordPress 응답을 확인하지 못했습니다. 재실행 시 기존 글을 먼저 조회합니다.") from None

    # 발행 직후 기록이 저장되기 전에 실패해도 같은 상품에 대해 새 POST를 보내지 않는다.
    existing = response_data("GET", params={"slug": payload["slug"], "context": "edit",
                                           "status": "publish,future,draft,pending,private"})
    if not isinstance(existing, list):
        raise RuntimeError("WordPress 글 조회 응답 형식을 확인하세요.")
    post = existing[0] if existing else response_data("POST", json=payload)
    public_url = https_url(post.get("link")) if isinstance(post, dict) else None
    if (not public_url or public_url.hostname != url.hostname or post.get("status") != "publish"
            or post.get("slug") != payload["slug"]):
        raise RuntimeError("예상한 슬러그의 공개 글을 확인하지 못했습니다. WordPress에서 확인하세요.")
    return post["link"]


def save_state(path: Path, state: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        json.dump(state, handle, ensure_ascii=False, indent=1)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def run(pick_product) -> int:
    now = datetime.now(timezone.utc)
    if config.paused(now):
        print(f"[info] WordPress 일시 중지 중 — {config.PAUSE_UNTIL}(KST)부터 자동 재개합니다.")
        return 0
    rng = random.Random()
    path = Path(os.getenv("WP_STATE_FILE") or config.ROOT / "data" / "state-wordpress.json")
    if path.resolve() == config.STATE_FILE.resolve() or (
        path.exists() and config.STATE_FILE.exists() and path.samefile(config.STATE_FILE)
    ):
        raise ValueError("WordPress 기록에는 별도의 상태 파일을 지정하세요.")
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
        "start_date": None, "posted": {}, "history": [],
    }
    start = datetime.fromisoformat(state["start_date"]) if state["start_date"] else now
    warmup_days = max(3, config.WARMUP_DAYS)
    with_link = (now - start).days >= warmup_days and rng.random() < min(.7, float(os.getenv("WP_LINK_RATIO") or .7))
    hour = now.astimezone(KST).hour
    start_h, end_h = int(os.getenv("WP_START_HOUR") or 7), int(os.getenv("WP_END_HOUR") or 19)
    if not start_h <= hour <= end_h:
        print(f"[info] WordPress 발행 시간대({start_h}~{end_h}시)가 아니라 건너뜁니다.")
        return 0
    today = now.astimezone(KST).date()
    count = sum(datetime.fromisoformat(h["at"]).astimezone(KST).date() == today for h in state["history"])
    limit = int(os.getenv("WP_POSTS_PER_DAY") or POSTS_PER_DAY)
    if not 1 <= limit <= 300:
        raise ValueError("WP_POSTS_PER_DAY는 1~300 사이 정수여야 합니다.")
    if count >= limit:
        print(f"[info] WordPress 일일 발행 한도({limit}건)")
        return 0
    # GitHub 예약 실행 누락 대비로 15분마다 깨우므로, 글 사이 최소 간격을 지킨다
    gap_min = int(os.getenv("WP_MIN_GAP_MINUTES") or 45)
    if state["history"]:
        gap = now - datetime.fromisoformat(state["history"][-1]["at"])
        if gap < timedelta(minutes=gap_min):
            print(f"[info] 직전 WordPress 글과 {int(gap.total_seconds() // 60)}분 차이 (최소 {gap_min}분)")
            return 0
    candidates = [p for p in fetch_candidates(rng) if p["id"] not in state["posted"] and allowed_product(p)]
    product = pick_product(candidates, state, now, rng)
    if not product:
        print("[info] WordPress에 발행할 새 상품이 없습니다.")
        return 0
    copy = writer.write(product, with_link, channel=NAME)
    payload = build(product, copy, with_link)
    if config.DRY_RUN or config.USE_FIXTURES:
        print(f"[info] WordPress 미리보기 ({copy['writer']})\n{payload['title']}\n{payload['content']}")
        print("[info] 테스트 모드. WordPress 발행 및 상태 저장 없음.")
        return 0
    url = publish(payload)
    at = now.isoformat()
    state["start_date"] = state["start_date"] or at
    state["posted"][product["id"]] = at
    state["history"].append({"at": at, "with_link": with_link, "product_id": product["id"], "url": url,
                             "writer": copy["writer"], "topic": copy["topic"], "intro": copy.get("intro", "")})
    print(f"[info] 작성: {copy['writer']} · 확인 항목: {copy['topic']}")
    state["history"] = state["history"][-300:]
    save_state(path, state)
    print("[info] WordPress 발행 완료 및 기록 저장")
    return 0
