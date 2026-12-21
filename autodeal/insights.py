"""스레드 인사이트로 '어떤 훅 유형이 잘 되는지' 배우고, 다음 글의 훅을 고른다.

- collect(): 발행 24시간·72시간 뒤에 조회수·반응을 가져와 기록에 붙인다.
- choose_hook(): 데이터가 쌓이기 전에는 유형을 고르게 돌리고(탐색),
  유형마다 3개 이상 쌓이면 성과가 좋은 유형을 주로 쓰되 25%는 계속 실험한다.
- write_report(): data/insights.md에 유형별 성과표를 남긴다(GitHub에서 바로 열람).
"""
import hashlib
from datetime import datetime, timedelta

from . import config, threads_api, writer

MIN_SAMPLES = 3
EXPLORE = 0.25
REPORT_FILE = config.STATE_FILE.parent / "insights.md"


def guide_version() -> str:
    try:
        return hashlib.sha256(writer.SKILL_FILE.read_bytes()).hexdigest()[:8]
    except OSError:
        return "builtin"


def score(ins: dict) -> float:
    """조회수에 반응(좋아요 1점=5회, 댓글·리포스트·인용 1점=10회 조회로 환산)을 더한다."""
    return (ins.get("views", 0) + 5 * ins.get("likes", 0)
            + 10 * (ins.get("replies", 0) + ins.get("reposts", 0) + ins.get("quotes", 0)))


def collect(state: dict, now: datetime, limit: int = 5) -> bool:
    """성과를 가져올 때가 된 글(24h, 72h)의 인사이트를 붙인다. 바뀐 게 있으면 True."""
    if config.DRY_RUN or not config.THREADS_ACCESS_TOKEN:
        return False
    changed = False
    for h in state["history"]:
        if limit <= 0 or not h.get("post_id"):
            continue
        age = now - datetime.fromisoformat(h["at"])
        last = datetime.fromisoformat(h["insights_at"]) if h.get("insights_at") else None
        due = (last is None and age >= timedelta(hours=24)) or \
              (last is not None and age >= timedelta(hours=72) and last - datetime.fromisoformat(h["at"]) < timedelta(hours=72)
               and age <= timedelta(days=7))
        if not due:
            continue
        limit -= 1
        try:
            h["insights"] = threads_api.insights(h["post_id"])
            h["insights_at"] = now.isoformat()
            changed = True
        except Exception as e:
            print(f"[warn] 인사이트 수집 실패(권한 threads_manage_insights 확인): {e}")
            return changed
    if changed:
        write_report(state)
    return changed


def _hooks_for(product: dict) -> list[str]:
    has_anchor = bool(product.get("original_price") and product["original_price"] > product["price"])
    return [h for h in writer.THREAD_FORMATS if h != "가격 앵커" or has_anchor]


def adjusted(h: dict) -> dict:
    """우리가 단 링크 댓글 1개는 반응에서 뺀다(링크 글 점수가 부풀려지지 않게)."""
    ins = dict(h.get("insights") or {})
    if h.get("reply_id"):
        ins["replies"] = max(0, ins.get("replies", 0) - 1)
    return ins


def stats(history: list[dict]) -> dict:
    out = {}
    for h in history:
        if h.get("hook") and h.get("insights"):
            s = out.setdefault(h["hook"], {"n": 0, "score": 0.0, "views": 0, "eng": 0, "best": None})
            ins = adjusted(h)
            s["n"] += 1
            s["score"] += score(ins)
            s["views"] += ins.get("views", 0)
            s["eng"] += sum(ins.get(k, 0) for k in ("likes", "replies", "reposts", "quotes"))
            if not s["best"] or score(ins) > score(adjusted(s["best"])):
                s["best"] = h
    return out


def choose_hook(state: dict, product: dict, rng) -> str:
    hooks = _hooks_for(product)
    used_for_product = set((product.get("reuse") or {}).get("used_hooks", []))
    hooks = [h for h in hooks if h not in used_for_product] or hooks  # 재활용 글은 다른 형태로
    st = stats(state["history"])
    used = {h: sum(1 for x in state["history"] if x.get("hook") == h) for h in hooks}
    thin = [h for h in hooks if st.get(h, {}).get("n", 0) < MIN_SAMPLES]
    if thin:  # 탐색: 성과 데이터가 적은 유형부터, 그중 가장 덜 쓴 유형
        low = min(used[h] for h in thin)
        return rng.choice([h for h in thin if used[h] == low])
    if rng.random() < EXPLORE:
        return rng.choice(hooks)
    return max(hooks, key=lambda h: st[h]["score"] / st[h]["n"])


def write_report(state: dict):
    st = stats(state["history"])
    lines = ["# 스레드 훅 유형별 성과", "",
             "발행 24시간·72시간 뒤 인사이트 기준. 점수 = 조회수 + 좋아요×5 + (댓글+리포스트+인용)×10.",
             "유형마다 3개 이상 쌓이면 점수가 높은 유형을 주로 쓰고, 25%는 계속 다른 유형을 실험합니다.", "",
             "| 훅 유형 | 글 수 | 평균 조회 | 평균 반응 | 평균 점수 | 최고 글 첫 줄 |", "|---|---|---|---|---|---|"]
    for hook in writer.THREAD_FORMATS:
        s = st.get(hook)
        if not s:
            lines.append(f"| {hook} | 0 | - | - | - | - |")
            continue
        first = s["best"]["post"].splitlines()[0].replace("|", "/")
        lines.append(f"| {hook} | {s['n']} | {s['views'] / s['n']:.0f} | {s['eng'] / s['n']:.1f} | "
                     f"{s['score'] / s['n']:.0f} | {first} |")
    REPORT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
