import csv
import io

from autodeal import sheet
from autodeal.channels import wordpress

CODE = ('<a href="https://link.coupang.com/a/jzjpllMEnc" target="_blank" referrerpolicy="unsafe-url">'
        '<img src="https://img2a.coupangcdn.com/image/affiliate/banner/x@2x.jpg" '
        'alt="러블리팜 LED 크리스마스 매직벌룬 + 아크릴 트리 세트, 3 메리X-MAS + 1화이트" width="120" height="240"></a>')


def _csv(rows):
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue()


def test_html_code_in_link_cell():
    text = _csv([["링크", "상품명", "가격", "정가"],
                 [CODE, "", "12,900", "19,900"],
                 [CODE.replace("jzjpllMEnc", "other"), "직접 쓴 이름", "5000", ""],
                 [CODE, "", "", ""]])  # 가격 없으면 건너뜀
    items = sheet.parse(text)
    assert len(items) == 2
    a, b = items
    assert a["url"] == "https://link.coupang.com/a/jzjpllMEnc"
    assert a["name"].startswith("러블리팜 LED 크리스마스 매직벌룬")
    assert a["price"] == 12900 and a["original_price"] == 19900 and a["image"] is None
    assert a["banner"] == "https://img2a.coupangcdn.com/image/affiliate/banner/x@2x.jpg"
    assert b["name"] == "직접 쓴 이름"


def test_foreign_href_ignored():
    text = _csv([["링크", "상품명", "가격"], [CODE.replace("https://link.coupang.com/a/", "https://evil.example/"), "", "1000"]])
    assert sheet.parse(text) == []


def test_wordpress_parser_accepts_html_code():
    text = _csv([["파트너스 상품 링크", "상품명", "가격"], [CODE, "", "12,900"]])
    items = wordpress.parse_csv(text)
    assert items and items[0]["url"] == "https://link.coupang.com/a/jzjpllMEnc"


def test_local_products_first_and_deduped(tmp_path, monkeypatch):
    from autodeal import config
    f = tmp_path / "products.csv"
    f.write_text(_csv([["링크", "상품명", "가격", "수량"],
                       ["https://link.coupang.com/a/local1", "로컬 상품", "5000", "6"]]), encoding="utf-8")
    monkeypatch.setattr(config, "LOCAL_PRODUCTS_FILE", f)
    remote = [{"id": "https://link.coupang.com/a/local1"}, {"id": "https://link.coupang.com/a/r2"}]
    merged = sheet.merge(sheet.local_items(), remote)
    assert [p["id"] for p in merged] == ["https://link.coupang.com/a/local1", "https://link.coupang.com/a/r2"]
    assert merged[0]["qty"] == "6"


def test_site_hides_old_or_undated_price(tmp_path):
    from datetime import datetime, timezone
    from autodeal import deal3, site
    today = deal3.today_kst().isoformat()
    fresh = {"id": "a", "name": "신라면 120g, 5개", "price": 4150, "url": "https://link.coupang.com/a/x",
             "checked": today}
    old = {"id": "b", "name": "옛 상품, 3개", "price": 9990, "url": "https://link.coupang.com/a/y"}
    now = datetime.now(timezone.utc).isoformat()
    site.build([{"at": now, "with_link": True, "product": p} for p in (old, fresh)], output_dir=tmp_path)
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "4,150원" in page and "9,990원" not in page and "쿠팡에서 가격 보기" in page
