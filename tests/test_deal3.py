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
    assert lines[0] == deal3.AD_LINE and lines[1] == "" and lines[2] == deal3.OPENER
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
