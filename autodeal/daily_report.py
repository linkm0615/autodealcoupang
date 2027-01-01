"""매일 저녁 '실행한 전략과 목표 달성률' 보고 (12/30 사장님 지시).

python -m autodeal.daily_report [YYYY-MM-DD]  → data/daily/YYYY-MM-DD.md 를 쓰고 화면에도 출력한다.
조회수는 스레드 인사이트(발행 24시간 뒤 수집)가 있는 글만 나온다. 쿠팡 클릭·구매·판매 금액은
쿠팡 API 승인 전이라 자동으로 볼 수 없어 '파트너스 화면 확인' 칸으로 둔다.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config, sheet

KST = timezone(timedelta(hours=9))
GOAL_SALES, GOAL_SALES_BY = 150_000, "2/28"
GOAL_FEE, GOAL_FEE_BY = 30_000, "3/31"


def partners_lines() -> list[str]:
    """사장님이 알려 주신 파트너스 화면 수치(data/partners_report.csv)."""
    import csv
    f = config.STATE_FILE.parent / "partners_report.csv"
    if not f.exists():
        return ["- 클릭·구매·판매: 쿠팡 API 승인 전이라 자동 집계 불가, 파트너스 화면 수치를 알려 주시면 기록"]
    rows = list(csv.DictReader(f.open(encoding="utf-8")))
    sales = sum(int(r["합산금액"] or 0) for r in rows)
    last = rows[-1]
    return [f"- 파트너스 화면(마지막 기록 {last['기간']}): 클릭 {last['클릭']} · 구매 {last['구매']} · 수익 {int(last['수익'] or 0):,}원",
            f"- 기록된 누적 판매 {sales:,}원 → 승인 목표 대비 {sales / GOAL_SALES:.0%}"]


def build(day: str | None = None) -> str:
    today = datetime.fromisoformat(day).date() if day else datetime.now(KST).date()
    state = json.loads(config.STATE_FILE.read_text(encoding="utf-8"))
    rows, views_total = [], 0
    for h in state["history"]:
        at = datetime.fromisoformat(h["at"]).astimezone(KST)
        if at.date() != today:
            continue
        p = h.get("product") or {}
        v = (h.get("insights") or {}).get("views")
        views_total += v or 0
        rows.append(f"| {at:%H:%M} | {p.get('name', '')[:28]} | {p.get('price', 0):,}원 | "
                    f"{'✅' if (p.get('price') or 0) >= config.PRIORITY_PRICE else ''} | "
                    f"{v if v is not None else '24시간 뒤 집계'} |")
    # 어제 글 조회수(오늘 집계된 것)
    yday = today - timedelta(days=1)
    yviews = [(h.get("insights") or {}).get("views") for h in state["history"]
              if datetime.fromisoformat(h["at"]).astimezone(KST).date() == yday]
    yknown = [v for v in yviews if v is not None]
    posted = state.get("posted", {})
    try:
        items = sheet.local_items()
    except Exception:
        items = []
    left = [p for p in items if p["id"] not in posted]
    big_left = [p for p in left if (p.get("price") or 0) >= config.PRIORITY_PRICE]
    days_left = len(left) / max(1, config.DEAL3_POSTS_PER_DAY)
    out = [f"# {today:%m/%d} 스레드·특가 사이트 보고(쿠팡·네이버·컬리)", "",
           "## 실행한 전략",
           f"- 하루 {config.DEAL3_POSTS_PER_DAY}개 게시, 쿠팡 먼저(2만 원 이상 우선) · 네이버·컬리는 하루 1개(12/31부터)",
           f"- 오늘 올린 글 {len(rows)}개" + (f", 조회수 합계(집계된 것) {views_total:,}회" if views_total else ""),
           "", "| 시각 | 상품 | 가격 | 2만+ | 조회수 |", "|---|---|---|---|---|", *rows, "",
           f"- 어제 글 조회수: {sum(yknown):,}회 ({len(yknown)}/{len(yviews)}개 집계)" if yviews else "- 어제 글 없음",
           "", "## 목표 달성률",
           f"- 누적 판매 {GOAL_SALES:,}원({GOAL_SALES_BY}까지, 최종 승인) / 월 수수료 {GOAL_FEE:,}원({GOAL_FEE_BY}까지)",
           *partners_lines(),
           "", "## 남은 상품",
           f"- 아직 안 올린 상품 {len(left)}개(약 {days_left:.1f}일 분), 그중 2만 원 이상 {len(big_left)}개",
           ]
    if len(left) < config.DEAL3_POSTS_PER_DAY * 2:
        out.append("- ⚠️ 이틀 분도 안 남았습니다. 새 상품 링크 등록이 필요합니다.")
    return "\n".join(out) + "\n"


def main():
    day = sys.argv[1] if len(sys.argv) > 1 else None
    text = build(day)
    d = (datetime.fromisoformat(day).date() if day else datetime.now(KST).date())
    path = config.STATE_FILE.parent / "daily" / f"{d.isoformat()}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
