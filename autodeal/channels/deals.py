"""공개 상품 시트에서 특가 사이트를 갱신한다."""

import os
import random
from datetime import datetime, timezone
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
    if not all(word in config.DISCLOSURE for word in ("쿠팡", "파트너스", "수수료")):
        raise ValueError("특가 사이트 대가성 고지 문구를 확인하세요.")
    published = datetime.now(timezone.utc).isoformat()
    history = [{"at": published, "with_link": True,
                "product": product} for product in reversed(products)]
    destination = os.getenv("DEALS_OUTPUT_DIR")
    site.build(history, sheet_catalog=True, output_dir=Path(destination) if destination else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
