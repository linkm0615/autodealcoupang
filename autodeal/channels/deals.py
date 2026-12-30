"""공개 상품 시트에서 특가 사이트를 갱신한다."""

import json
import os
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .. import compliance, config, site
from .wordpress import allowed_product, fetch_candidates


def run() -> int:
    products = [p for p in fetch_candidates(random.Random()) if allowed_product(p)
                and not compliance.check(p["name"], p)]
    print(f"[info] 특가 사이트 검수 통과: {len(products)}개")
    if not products or config.USE_FIXTURES:
        return 0
    if os.getenv("DEALS_PUBLISH") != "1":
        return 0
    if not all(word in config.SITE_DISCLOSURE for word in ("쿠팡", "파트너스", "수수료")):
        raise ValueError("특가 사이트 대가성 고지 문구를 확인하세요.")
    # 스레드에 소개한 상품만, 소개한 시각 순으로 싣는다(가격이 오래된 상품은 SITE_DAYS일 뒤 내림)
    posted = {}
    if config.STATE_FILE.exists():
        st = json.loads(config.STATE_FILE.read_text(encoding="utf-8"))
        posted = st.get("posted", {})
        from .. import store
        from ..deal3 import today_kst
        store.fill([p for p in products if p["id"] in posted], st, today_kst().isoformat())  # 저장은 안 함(읽기만)
    cutoff = datetime.now(timezone.utc) - timedelta(days=int(os.getenv("SITE_DAYS", "14")))
    shown = sorted((p for p in products if p["id"] in posted and datetime.fromisoformat(posted[p["id"]]) >= cutoff),
                   key=lambda p: posted[p["id"]])
    history = [{"at": posted[p["id"]], "with_link": True, "product": p} for p in shown]
    print(f"[info] 특가 사이트 게시: {len(history)}개 (최근 스레드 소개 상품)")
    destination = os.getenv("DEALS_OUTPUT_DIR")
    site.build(history, sheet_catalog=True, output_dir=Path(destination) if destination else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
