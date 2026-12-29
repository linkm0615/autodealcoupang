import os
from datetime import datetime, timedelta, timezone

os.environ["MOCK_LLM"] = "1"

from autodeal import reels  # noqa: E402


def _h(pid, at, **kw):
    return {"at": at.isoformat(), "style": "deal3", "post_id": "x", "product": {"id": pid}, **kw}


def test_pick_today_first_and_skip_done():
    now = datetime(2026, 12, 29, 11, 0, tzinfo=timezone.utc)  # 20:00 KST
    state = {"history": [_h("old", now - timedelta(days=1)), _h("a", now - timedelta(hours=8)),
                         _h("b", now - timedelta(hours=2))],
             "reels": [{"product_id": "a", "at": (now - timedelta(days=2)).isoformat()}]}
    assert reels.pick(state, now)["product"]["id"] == "b"


def test_caption_rules():
    p = {"id": "u", "name": "탐사 샘물, 1L, 12개", "price": 4990}
    text = reels.caption(p, "탐사 샘물", datetime(2026, 12, 29, 20, tzinfo=reels.KST))
    first = text.splitlines()[0]
    assert "광고" in first and "쿠팡 파트너스" in first
    assert "416원" in text and "바뀔 수 있어요" in text
    for w in ("최저가", "오늘까지", "무조건"):
        assert w not in text


def test_token_cleanup(monkeypatch):
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", ' "Bearer IGAAabc\n def" ')
    assert reels._token() == "IGAAabcdef" and reels._base() == reels.IG
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", "EAAxyz")
    assert reels._base() == reels.FB and "페이스북" in reels.token_kind()
