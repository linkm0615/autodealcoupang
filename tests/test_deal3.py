import os

os.environ["MOCK_LLM"] = "1"

from autodeal import card, deal3  # noqa: E402


def P(name, price, **kw):
    return {"id": name, "name": name, "price": price, **kw}


def test_unit_from_name_and_sheet():
    assert deal3.unit(P("오뚜기 육개장 컵 104g, 6개", 4760)) == (6, "개")
    assert deal3.unit(P("탐사 화장지 30m 30롤", 15900)) == (30, "롤")
    assert deal3.unit(P("핀즈 방풍비닐, 1개", 14480)) is None          # 1개는 총액만
    assert deal3.unit(P("세트 1+1, 2개", 9000)) is None                # 묶음 구성 모호
    assert deal3.unit(P("콜라 355ml", 9000, qty="24캔")) == (24, "캔")  # 시트 수량 우선
    assert deal3.unit(P("곰곰 계란 30구", 8990)) == (30, "알")
    assert deal3.unit(P("곰곰 특란, 15구, 1개", 6530)) == (15, "알")
    assert deal3.unit(P("국내산 무, 1개입, 1개", 1580)) is None


def test_price_line():
    parts = deal3.price_parts(P("오뚜기 육개장 컵 104g, 6개", 4760))
    assert parts["line"] == "1개에 793원 !! (6개 4,760원)"
    assert deal3.price_parts(P("방풍비닐", 14480))["line"] == "14,480원 !!"


def test_post_shape_and_compliance():
    out = deal3.write(P("오뚜기 육개장 컵 104g, 6개", 4760))
    lines = out["post"].splitlines()
    assert lines[0] == deal3.AD_LINE and lines[1] == "" and lines[2] == deal3.opener(P("오뚜기 육개장 컵 104g, 6개", 4760))
    assert "793원" in lines[3] and "프로필 링크" in lines[4]
    assert "http" not in out["post"] and "30만" not in out["post"]
    assert out["problems"] == []


def test_call_guard():
    p = P("오뚜기 육개장 컵 104g, 6개", 4760)
    assert deal3.call_ok("육개장 컵라면", p)
    assert not deal3.call_ok("6개 육개장", p)        # 숫자 금지
    assert not deal3.call_ok("최저가 컵라면", p)
    assert not deal3.call_ok("면역력 강화 컵라면", p)


def test_card_renders_without_photo(tmp_path):
    out = card.render(P("핀즈 외풍차단 비닐 창문 방풍비닐, 1개", 14480), "방풍비닐", tmp_path / "c.jpg")
    from PIL import Image
    assert Image.open(out).size == (1080, 1350)


def test_price_date_is_checked_date_not_post_date():
    from datetime import date
    from autodeal import deal3
    p = {"id": "d1", "name": "신라면 120g, 5개", "price": 4150, "checked": "2026-12-29"}
    same = deal3.write(p, today=date(2026, 12, 29))
    later = deal3.write(p, today=date(2027, 1, 1))
    assert not same["problems"] and not later["problems"]
    assert "(12/29 확인)" in later["post"] and "(12/29 확인)" not in same["post"]
    for w in ("오늘", "지금"):
        assert w not in later["post"]
    assert deal3.price_age(p, date(2027, 1, 1)) == 3 and deal3.price_age({"id": "x"}) is None


def test_sheet_checked_column():
    from datetime import date
    from autodeal import sheet
    assert sheet.checked_iso("12/29", date(2026, 12, 30)) == "2026-12-29"
    assert sheet.checked_iso("12.31", date(2027, 1, 2)) == "2026-12-31"
    assert sheet.checked_iso("2026-12-29") == "2026-12-29" and sheet.checked_iso("") is None


def test_sheet_pick_prefers_20000_won_items():
    from datetime import datetime, timezone
    import random
    from autodeal.main import pick_product
    mk = lambda i, price: {"id": str(i), "url": "u", "name": f"상품{i}", "price": price, "source": "sheet"}
    cands = [mk(1, 680), mk(2, 12940), mk(3, 29550), mk(4, 21000)]
    state = {"posted": {}}
    p = pick_product(cands, state, datetime.now(timezone.utc), random.Random(1))
    assert p["id"] == "3"
    state["posted"]["3"] = "x"
    assert pick_product(cands, state, datetime.now(timezone.utc), random.Random(1))["id"] == "4"
    state["posted"]["4"] = "x"
    assert pick_product(cands, state, datetime.now(timezone.utc), random.Random(1))["id"] == "2"


def test_deal3_link_reply_has_disclosure_and_url():
    from autodeal import config
    from autodeal.main import link_reply_text
    t = link_reply_text({"url": "https://link.coupang.com/a/abc"})
    assert config.DISCLOSURE in t and t.endswith("https://link.coupang.com/a/abc")


def test_store_disclosure_follows_link():
    from autodeal import deal3, store
    from autodeal.main import link_reply_text
    base = {"name": "테스트 섬유유연제, 4L, 1개", "price": 12900, "checked": None, "source": "sheet"}
    for url, word in (("https://link.coupang.com/a/x", "쿠팡 파트너스"),
                      ("https://naver.me/abc", "네이버 쇼핑커넥트"),
                      ("https://www.kurly.com/goods/1?x", "컬리 큐레이터")):
        p = dict(base, url=url, id=url)
        assert word in deal3.write(p)["post"].splitlines()[0]
        assert word in link_reply_text(p)
        assert store.of(p)["program"] == word


def test_fill_uses_first_seen_date_for_undated_sheet_rows():
    from autodeal import store
    state = {}
    p = {"id": "https://naver.me/a", "url": "https://naver.me/a", "source": "sheet", "image": "https://x/y.jpg"}
    store.fill([p], state, "2026-12-30")
    assert p["checked"] == "2026-12-30" and state["first_seen"]["https://naver.me/a"] == "2026-12-30"
    q = dict(p, checked=None)
    store.fill([q], state, "2027-01-05")
    assert q["checked"] == "2026-12-30"  # 처음 본 날 유지 → 7일 지나면 자동 제외


def test_opener_fits_product_kind():
    from autodeal import deal3
    assert deal3.opener({"name": "삼성 공식 갤럭시 S26 256GB 자급제", "price": 1369980}).endswith("📱")
    assert deal3.opener({"name": "애플 에어팟 프로 3", "price": 341820}) != deal3.OPENER
    assert deal3.opener({"name": "탐사 샘물, 1L, 12개", "price": 4990}) == deal3.OPENER


def test_coupang_first_and_one_naver_per_day_in_last_slot():
    import random
    from datetime import datetime, timedelta, timezone
    from autodeal import config
    from autodeal.main import pick_product
    def S(i, url, price):
        return {"id": i, "url": url, "name": f"상품{i}", "price": price, "source": "sheet", "checked": None}
    cands = [S("n1", "https://naver.me/a", 2_000_000), S("c1", "https://link.coupang.com/a/1", 30000),
             S("c2", "https://link.coupang.com/a/2", 5000)]
    now = datetime(2027, 1, 1, 3, 0, tzinfo=timezone.utc)  # KST 12시
    hist = lambda n, url: [{"at": (now - timedelta(hours=k + 1)).isoformat(), "product": {"url": url}} for k in range(n)]
    st = {"posted": {}, "history": []}
    assert pick_product(cands, st, now, random.Random(1))["id"] == "c1"           # 첫 자리는 쿠팡(비싼 네이버보다 먼저)
    st = {"posted": {}, "history": hist(config.DEAL3_POSTS_PER_DAY - 1, "https://link.coupang.com/a/x")}
    assert pick_product(cands, st, now, random.Random(1))["id"] == "n1"           # 마지막 자리에 네이버 1개
    st["history"][0]["product"]["url"] = "https://naver.me/z"                      # 오늘 이미 네이버 1개
    assert pick_product(cands, st, now, random.Random(1))["id"] == "c1"
    only_naver = [cands[0]]
    assert pick_product(only_naver, {"posted": {}, "history": []}, now, random.Random(1))["id"] == "n1"  # 쿠팡 없으면 네이버로 채움
