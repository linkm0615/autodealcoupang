"""한 번 실행 = 상품 1개 선정 → 카피 작성 → 검수 → 스레드 발행(+링크 댓글) → 사이트 갱신 → 기록.

GitHub Actions가 이 파일을 정해진 시간마다 실행한다.
"""
import hashlib
import json
import random
import sys
from datetime import datetime, timedelta, timezone

from . import compliance, config, coupang, deal3, hosting, insights, site, store, threads_api, writer


def load_state() -> dict:
    if config.STATE_FILE.exists():
        return json.loads(config.STATE_FILE.read_text(encoding="utf-8"))
    return {"start_date": None, "posted": {}, "history": []}


def save_state(state: dict):
    state["history"] = state["history"][-300:]
    config.STATE_FILE.parent.mkdir(exist_ok=True)
    config.STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def reuse_candidate(candidates: list[dict], state: dict, now: datetime) -> dict | None:
    """새 시트 상품이 없을 때: 최근 7일 안에 처음 올렸고, 3회 미만·마지막 글 3일 이상 지난 링크를 다른 형태로 재활용."""
    posts = {}
    for h in state["history"]:
        pid = (h.get("product") or {}).get("id")
        if pid and h.get("post_id"):
            posts.setdefault(pid, []).append(h)
    best = None
    for p in candidates:
        if p.get("source") != "sheet" or compliance.risky_name(p["name"]):
            continue
        hs = posts.get(p["id"], [])
        if not hs or len(hs) >= config.REUSE_MAX_POSTS:
            continue
        first = datetime.fromisoformat(hs[0]["at"])
        last = datetime.fromisoformat(hs[-1]["at"])
        if now - first > timedelta(days=config.REUSE_WINDOW_DAYS) or now - last < timedelta(days=config.REUSE_GAP_DAYS):
            continue
        if best is None or first < best[0]:  # 재활용 기한이 먼저 끝나는 상품부터
            best = (first, p, hs)
    if not best:
        return None
    first, p, hs = best
    return {**p, "reuse": {"count": len(hs) + 1, "first_at": first.isoformat(),
                           "used_hooks": [h.get("hook") for h in hs if h.get("hook")]}}


def sales_priority(p: dict):
    price = p.get("price") or 0
    return (price < config.PRIORITY_PRICE, -price)


def pick_product(candidates: list[dict], state: dict, now: datetime, rng, allow_reuse: bool = False) -> dict | None:
    cutoff = now - timedelta(days=config.REPOST_AFTER_DAYS)
    ok = []
    for p in candidates:
        if not (p["id"] and p["url"] and p["name"]):
            continue
        if p["source"] == "sheet":
            # 사장님이 직접 고른 상품: 가격·로켓 조건은 적용하지 않고, 한 번 올린 링크는 다시 올리지 않음
            if p["id"] in state["posted"]:
                continue
        else:
            if not (config.MIN_PRICE <= p["price"] <= config.MAX_PRICE):
                continue
            if config.ROCKET_ONLY and not p["rocket"]:
                continue
            last = state["posted"].get(p["id"])
            if last and datetime.fromisoformat(last) > cutoff:
                continue
        # 상품명 자체에 위험 표현(효능·최저가 등)이 있으면 아예 다루지 않는다
        if compliance.risky_name(p["name"]):
            continue
        ok.append(p)
    if not ok:
        return reuse_candidate(candidates, state, now) if allow_reuse else None
    if ok[0]["source"] == "sheet":
        # 12/30 사장님 결정(최종 승인 15만 원 목표): 2만 원 이상 먼저, 그다음 비싼 순. 같은 가격은 시트 순서
        # 12/31: 쿠팡 목표는 쿠팡 상품으로만 채워지므로 쿠팡 먼저. 네이버·컬리는 합쳐서 하루 OTHER_STORE_PER_DAY개까지,
        # 쿠팡 상품이 다 떨어졌을 때만 제한 없이 채운다(12/31 하루 5개가 모두 네이버 폰이었던 문제).
        coupang_ok = [p for p in ok if store.of(p)["key"] == "coupang"]
        if coupang_ok:
            kst = timezone(timedelta(hours=9))
            today = now.astimezone(kst).date()
            others_today = sum(1 for h in state.get("history", [])
                               if datetime.fromisoformat(h["at"]).astimezone(kst).date() == today
                               and store.of(h.get("product") or {})["key"] != "coupang")
            posted_today = sum(1 for h in state.get("history", [])
                               if datetime.fromisoformat(h["at"]).astimezone(kst).date() == today)
            last_slot = posted_today >= config.DEAL3_POSTS_PER_DAY - 1
            others = [p for p in ok if store.of(p)["key"] != "coupang"]
            if others and last_slot and others_today < config.OTHER_STORE_PER_DAY:
                return sorted(others, key=sales_priority)[0]  # 그날 마지막 한 자리만 네이버·컬리
            return sorted(coupang_ok, key=sales_priority)[0]
        return sorted(ok, key=sales_priority)[0]
    # 할인 정보가 있는 상품 우선 (영상 교훈: 가격 메리트가 핵심)
    ok.sort(key=lambda p: (p.get("discount_rate") or 0, p["source"] == "goldbox"), reverse=True)
    return rng.choice(ok[:5])


def link_reply_text(product: dict) -> str:
    return f"{store.of(product)['disclosure']}\n\n구매 링크 👉\n{product['url']}"


def add_link_reply(record: dict) -> bool:
    """본문 아래 첫 댓글로 쿠팡 링크. 실패해도 본문 기록은 남긴다."""
    if not config.DEAL3_LINK_REPLY or record.get("reply_id") or not record.get("post_id"):
        return False
    try:
        record["reply_id"] = threads_api.publish(link_reply_text(record["product"]), reply_to=record["post_id"])
        record["with_link"] = True
        print(f"[info] 링크 댓글 완료: {record['reply_id']}")
        return True
    except Exception as e:
        print(f"[warn] 링크 댓글 실패(본문은 게시됨): {e}")
        return False


def backfill_link_replies(state: dict, now: datetime, limit: int = 2) -> bool:
    """링크 댓글 없이 올라간 최근 3일 특가 글에 링크 댓글을 단다(회차마다 최대 2개)."""
    if config.DRY_RUN or not config.DEAL3_LINK_REPLY:
        return False
    changed = False
    for h in reversed(state["history"]):
        if limit <= 0:
            break
        if h.get("style") != "deal3" or h.get("reply_id") or not h.get("post_id"):
            continue
        if now - datetime.fromisoformat(h["at"]) > timedelta(days=3):
            break
        limit -= 1
        changed |= add_link_reply(h)
    return changed


def publish_deal3(product: dict, state: dict, now: datetime) -> int:
    """3줄 특가 글: 본문(링크 없음) + 상품 카드 이미지 + 첫 댓글에 쿠팡 링크(12/30 사장님 결정)."""
    from . import card

    copy = deal3.write(product)
    if copy["problems"]:
        print(f"[warn] 검수 통과 실패로 이번 상품은 건너뜁니다: {copy['problems']}")
        state["posted"][product["id"]] = now.isoformat()  # 같은 상품에서 계속 막히지 않게 표시
        save_state(state)
        return 0
    text_only = store.of(product)["key"] == "naver"  # 12/30 사장님 결정: 네이버는 글 + 링크 댓글만(카드 없음)
    name = f"{now.strftime('%Y%m%d-%H%M')}-{hashlib.sha256(product['id'].encode()).hexdigest()[:8]}.jpg"
    path = None if text_only else card.render(product, copy["call"], config.CARD_DIR / name, now)
    print("----- 본문 -----\n" + copy["post"])
    print(f"[info] 카드: {path or '없음(글만)'} · 호칭: {copy['writer']}")
    record = {"at": now.isoformat(), "with_link": False, "product": product, "post": copy["post"],
              "writer": copy["writer"], "hook": copy["hook"], "guide": insights.guide_version(),
              "style": "deal3", "call": copy["call"]}
    if config.DRY_RUN:
        print("[info] DRY_RUN: 스레드에 올리지 않았고, 기록도 저장하지 않았습니다.")
        return 0
    image_url = hosting.upload(path, name) if path else None
    if image_url:
        record["image_url"] = image_url
    record["post_id"] = threads_api.publish(copy["post"], image_url=image_url)
    print(f"[info] 발행 완료: {record['post_id']}")
    add_link_reply(record)
    if path:
        path.unlink(missing_ok=True)  # 카드 원본은 cards 브랜치에 있다
    if not state["start_date"]:
        state["start_date"] = now.isoformat()
    state["posted"][product["id"]] = now.isoformat()
    state["history"].append(record)
    save_state(state)
    return 0


def run() -> int:
    now = datetime.now(timezone.utc)
    rng = random.Random()
    state = load_state()
    # 지난 글의 성과(인사이트)를 먼저 모은다 — 발행을 건너뛰는 회차에도 수집
    if insights.collect(state, now):
        save_state(state)
    if backfill_link_replies(state, now):
        save_state(state)
    if config.paused(now):
        print(f"[info] 일시 중지 중 — {config.PAUSE_UNTIL}(KST)부터 자동 재개합니다.")
        return 0
    # 예열 시작일은 '첫 실제 발행' 시점에 기록한다 (키 등록 전 빈 실행·테스트 실행은 제외)
    start = datetime.fromisoformat(state["start_date"]) if state["start_date"] else now
    days = (now - start).days
    warmup = days < config.WARMUP_DAYS
    low_link = now.astimezone(timezone(timedelta(hours=9))).date().isoformat() < config.LOW_LINK_UNTIL
    ratio = min(config.LINK_RATIO, config.LOW_LINK_RATIO) if low_link else config.LINK_RATIO
    deal_style = config.THREADS_STYLE == "deal3"
    with_link = (not deal_style) and (not warmup) and rng.random() < ratio
    print(f"[info] 운영 {days + 1}일차 · " + ("3줄 특가 글(링크 없음, 구매는 프로필 링크)" if deal_style else
          f"{'예열 기간' if warmup else '수익화 기간'} · 이번 글: {'링크 글' if with_link else '링크 없는 정보 글'}"))

    # 하루 발행 수 제한 (한국시간 기준). 시트 모드는 상품이 금방 바닥나지 않게 적게 올린다.
    kst = timezone(timedelta(hours=9))
    hour = now.astimezone(kst).hour
    if not config.POST_START_HOUR <= hour <= config.POST_END_HOUR:
        print(f"[info] 발행 시간대({config.POST_START_HOUR}~{config.POST_END_HOUR}시)가 아니라 건너뜁니다.")
        return 0
    today = now.astimezone(kst).date()
    posted_today = sum(1 for h in state["history"]
                       if datetime.fromisoformat(h["at"]).astimezone(kst).date() == today)
    api_mode = bool(config.COUPANG_ACCESS_KEY and config.COUPANG_SECRET_KEY) or config.USE_FIXTURES
    limit = config.API_POSTS_PER_DAY if api_mode else config.SHEET_POSTS_PER_DAY
    min_gap = config.MIN_GAP_MINUTES
    if deal_style:
        limit, min_gap = config.DEAL3_POSTS_PER_DAY, config.DEAL3_MIN_GAP_MINUTES
    if posted_today >= limit:
        print(f"[info] 오늘 발행 한도({limit}개)를 채워 이번 회차는 건너뜁니다.")
        return 0
    # GitHub 예약 실행은 자주 누락되므로 15분마다 깨우고, 대신 글 사이 최소 간격을 지킨다
    if state["history"]:
        gap = now - datetime.fromisoformat(state["history"][-1]["at"])
        if gap < timedelta(minutes=min_gap):
            print(f"[info] 직전 글과 {int(gap.total_seconds() // 60)}분 차이라 이번 회차는 건너뜁니다 "
                  f"(최소 간격 {min_gap}분).")
            return 0

    candidates = coupang.fetch_candidates(rng)
    if deal_style:
        before = len(state.get("first_seen", {}))
        store.fill([p for p in candidates if p["id"] not in state["posted"]], state, deal3.today_kst().isoformat())
        if len(state["first_seen"]) != before:
            save_state(state)  # 가격 확인 날짜가 없거나 너무 오래된 상품은 가격을 단정할 수 없어 올리지 않는다
        fresh = [p for p in candidates if (a := deal3.price_age(p)) is not None and 0 <= a <= config.DEAL3_PRICE_MAX_DAYS]
        if len(fresh) < len(candidates):
            print(f"[info] 가격 확인 날짜가 없거나 {config.DEAL3_PRICE_MAX_DAYS}일 넘은 상품 {len(candidates) - len(fresh)}개 제외")
        candidates = fresh
    product = pick_product(candidates, state, now, rng, allow_reuse=not deal_style)
    if not product:
        print("[info] 조건에 맞는 새 상품이 없어 이번 회차는 건너뜁니다.")
        return 0
    print(f"[info] 선정 상품: {product['name']} / {compliance.won(product['price'])}"
          + (f" (재활용 {product['reuse']['count']}회차)" if product.get("reuse") else ""))

    if deal_style:
        return publish_deal3(product, state, now)

    hook = insights.choose_hook(state, product, rng)
    print(f"[info] 훅 유형: {hook}")
    recent = [h["post"].splitlines()[0] for h in state["history"][-4:] if h.get("post")]
    copy = writer.write(product, with_link, hook=hook, recent=recent)
    post_text = copy["post"].strip()
    reply_text = None
    if with_link:
        post_text += f"\n\n{config.POST_AD_LABEL}"
        reply_text = f"{config.DISCLOSURE}\n\n{copy['reply_line'].strip()}\n{product['url']}"

    print("----- 본문 -----\n" + post_text)
    if reply_text:
        print("----- 링크 댓글 -----\n" + reply_text)
    print(f"[info] 작성: {copy['writer']}")

    record = {"at": now.isoformat(), "with_link": with_link, "product": product,
              "post": post_text, "writer": copy["writer"], "hook": copy.get("hook", hook),
              "guide": insights.guide_version()}

    if config.DRY_RUN:
        # 테스트 실행은 기록을 남기지 않는다 (예열 시작일·사이트·중복 기록이 오염되지 않도록)
        print("[info] DRY_RUN: 스레드에 올리지 않았고, 기록도 저장하지 않았습니다.")
        return 0
    else:
        post_id = threads_api.publish(post_text, image_url=product.get("image"))
        record["post_id"] = post_id
        if reply_text:
            # 본문은 이미 올라갔으므로 댓글이 실패해도 기록은 남긴다 (같은 상품 재발행 방지)
            try:
                record["reply_id"] = threads_api.publish(reply_text, reply_to=post_id)
            except Exception as e:
                record["reply_error"] = str(e)[:200]
                print(f"[warn] 링크 댓글 실패 (본문은 발행됨): {e}")
        print(f"[info] 발행 완료: {post_id}")

    if not state["start_date"]:
        state["start_date"] = now.isoformat()
    state["posted"][product["id"]] = now.isoformat()
    state["history"].append(record)
    site.build(state["history"])
    save_state(state)
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.exit(run())

    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", choices=("threads", "wordpress"), required=True)
    args = parser.parse_args()
    if args.channel == "threads":
        sys.exit(run())

    from .channels import CHANNELS

    sys.exit(CHANNELS[args.channel].run(pick_product))
