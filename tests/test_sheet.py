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
    assert b["name"] == "직접 쓴 이름"


def test_foreign_href_ignored():
    text = _csv([["링크", "상품명", "가격"], [CODE.replace("https://link.coupang.com/a/", "https://evil.example/"), "", "1000"]])
    assert sheet.parse(text) == []


def test_wordpress_parser_accepts_html_code():
    text = _csv([["파트너스 상품 링크", "상품명", "가격"], [CODE, "", "12,900"]])
    items = wordpress.parse_csv(text)
    assert items and items[0]["url"] == "https://link.coupang.com/a/jzjpllMEnc"
