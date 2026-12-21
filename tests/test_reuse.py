import random
from datetime import datetime, timedelta, timezone

from autodeal import compliance, insights, main, writer

NOW = datetime(2026, 12, 22, 3, tzinfo=timezone.utc)


def prod(i):
    return {"id": f"https://link.coupang.com/a/{i}", "url": f"https://link.coupang.com/a/{i}", "name": f"상품{i} 소스볼 6개",
            "price": 10290, "original_price": None, "source": "sheet", "rocket": False}


def post(p, days_ago, hook):
    return {"at": (NOW - timedelta(days=days_ago)).isoformat(), "product": p, "post_id": "x", "hook": hook}


def test_new_products_first_then_reuse():
    a, b = prod("a"), prod("b")
    state = {"posted": {a["id"]: "t"}, "history": [post(a, 4, "상황 공감")]}
    assert main.pick_product([a, b], state, NOW, random.Random(), allow_reuse=True)["id"] == b["id"]
    state["posted"][b["id"]] = "t"
    state["history"].append(post(b, 1, "상황 공감"))
    picked = main.pick_product([a, b], state, NOW, random.Random(), allow_reuse=True)
    assert picked["id"] == a["id"] and picked["reuse"]["count"] == 2  # b는 3일 안 지남
    assert main.pick_product([a, b], state, NOW, random.Random()) is None  # 워드프레스(기본값)는 재활용 안 함


def test_reuse_limits():
    a = prod("a")
    old = {"posted": {a["id"]: "t"}, "history": [post(a, 8, "상황 공감")]}  # 7일 지남
    assert main.reuse_candidate([a], old, NOW) is None
    full = {"posted": {a["id"]: "t"}, "history": [post(a, 6, "상황 공감"), post(a, 3, "한 줄 발견"), post(a, 0.1, "이런 분께")]}
    assert main.reuse_candidate([a], full, NOW) is None


def test_reuse_uses_other_hook_and_past_price():
    a = prod("a")
    state = {"posted": {a["id"]: "t"}, "history": [post(a, 4, "상황 공감"), post(a, 3.5, "한 줄 발견")]}
    p = main.reuse_candidate([a], state, NOW)
    hooks = {insights.choose_hook(state, p, random.Random(i)) for i in range(50)}
    assert not hooks & {"상황 공감", "한 줄 발견"}
    for fmt in writer.THREAD_FORMATS:
        out = writer._template(p, False, fmt)
        assert "지금" not in out["post"] and "가격은 바뀔 수 있어요" in out["post"]
        assert compliance.check(out["post"], p) == []
    assert "[재소개 글]" in writer._product_brief(p)


def test_risky_names_excluded():
    assert compliance.risky_name("[강원 양양] ★전객실 오션뷰★ 오늘만이가격! 에머슨 스위트")
    assert compliance.risky_name("수량 한정 특가 머그컵")
    assert not compliance.risky_name("엠페니 다용도 청소솔 2개")
    bad = dict(prod("z"), name="오늘만 특가 텀블러")
    assert main.pick_product([bad], {"posted": {}, "history": []}, NOW, random.Random()) is None


def test_low_link_ratio_window(monkeypatch):
    from autodeal import config
    monkeypatch.setattr(config, "LOW_LINK_UNTIL", "2027-01-04")
    assert "2026-12-22" < config.LOW_LINK_UNTIL and not "2027-01-04" < config.LOW_LINK_UNTIL


def test_pause_window(monkeypatch):
    from autodeal import config
    monkeypatch.setattr(config, "PAUSE_UNTIL", "2026-12-24T07:00")
    assert config.paused(datetime(2026, 12, 23, 21, 59, tzinfo=timezone.utc))      # 12/24 06:59 KST
    assert not config.paused(datetime(2026, 12, 23, 22, 0, tzinfo=timezone.utc))   # 12/24 07:00 KST
