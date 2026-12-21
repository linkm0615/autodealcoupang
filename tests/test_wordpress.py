import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from autodeal import config, main
from autodeal.channels import wordpress


PRODUCT = {
    "id": "sheet-product",
    "url": "https://link.coupang.com/a/example?ref=a&campaign=b",
    "name": "보온 텀블러",
    "price": 12900,
    "image": "https://thumbnail.coupangcdn.com/example.jpg",
    "source": "sheet",
}


class WordPressTest(unittest.TestCase):
    def test_content_and_required_compliance(self):
        with patch.dict("os.environ", {"WP_USE_PRODUCT_IMAGES": "0"}):
            linked = wordpress.build(PRODUCT, {"topic": "options"}, True)
            plain = wordpress.build(PRODUCT, {"topic": "options"}, False)
        self.assertTrue(linked["content"].startswith(f"<p>{config.DISCLOSURE}</p>"))
        self.assertIn('rel="sponsored nofollow"', linked["content"])
        self.assertIn("?ref=a&amp;campaign=b", linked["content"])
        self.assertNotIn("<a ", plain["content"])
        self.assertNotIn("<img ", linked["content"])
        with patch.object(wordpress.compliance, "check", return_value=["반려"]):
            with self.assertRaisesRegex(ValueError, "compliance.check"):
                wordpress.build(PRODUCT, {"topic": "options"}, True)
        with self.assertRaises(ValueError):
            wordpress.build(dict(PRODUCT, name="최저가 텀블러"), {"topic": "options"}, True)
        with self.assertRaises(ValueError):
            wordpress.build(dict(PRODUCT, url="https://link.coupang.com.example/a"), {"topic": "options"}, True)

    def test_csv_formats_and_unverified_prices(self):
        rows = ("\uFEFF파트너스 상품 링크(필수),상품명(선택),\"가격(선택, 원)\"\n"
                "https://link.coupang.com/a/valid,텀블러,\"12,900원\"\n"
                "https://link.coupang.com/a/invalid,텀블러,12.90\n"
                "https://link.coupang.com/a/invalid2,텀블러,-12900\n")
        self.assertEqual([p["price"] for p in wordpress.parse_csv(rows)], [12900])
        self.assertEqual(len(wordpress.parse_csv("링크,상품명,가격\nhttps://link.coupang.com/a/x,텀블러,12900")), 1)

    def test_dry_run_and_channel_state_isolation(self):
        with TemporaryDirectory(dir=".") as folder:
            threads = Path(folder) / "state.json"
            threads.write_bytes(json.dumps({"posted": {PRODUCT["id"]: "x"}}).encode())
            original = threads.read_bytes()
            state = Path(folder) / "state-wordpress.json"
            with patch.dict("os.environ", {"WP_STATE_FILE": str(state), "WP_POSTS_PER_DAY": "2", "WP_START_HOUR": "0", "WP_END_HOUR": "23"}), patch.object(config, "PAUSE_UNTIL", "2000-01-01"), (
                patch.object(config, "STATE_FILE", threads)
            ), patch.object(config, "USE_FIXTURES", False), patch.object(config, "MOCK_LLM", True), (
                patch.object(wordpress, "fetch_candidates", return_value=[PRODUCT])
            ), patch.object(wordpress, "publish", return_value="https://wp.example/guide") as publish, redirect_stdout(io.StringIO()):
                with patch.object(config, "DRY_RUN", True):
                    self.assertEqual(wordpress.run(main.pick_product), 0)
                    publish.assert_not_called()
                    self.assertFalse(state.exists())
                with patch.object(config, "DRY_RUN", False):
                    self.assertEqual(wordpress.run(main.pick_product), 0)
                    self.assertEqual(wordpress.run(main.pick_product), 0)
                    publish.assert_called_once()
                self.assertEqual(threads.read_bytes(), original)
                self.assertIn(PRODUCT["id"], json.loads(state.read_text(encoding="utf-8"))["posted"])

    def test_official_api_retry_uses_existing_slug(self):
        payload = wordpress.build(PRODUCT, {"topic": "options"}, True)
        post = {"status": "publish", "slug": payload["slug"], "link": "https://wp.example/guide"}
        env = {"WP_URL": "https://wp.example", "WP_USER": "test", "WP_APP_PASSWORD": "test"}
        with patch.dict("os.environ", env), patch.object(config, "DRY_RUN", False), (
            patch.object(config, "USE_FIXTURES", False)
        ), patch.object(wordpress.requests, "request") as request:
            request.side_effect = [Mock(status_code=200, json=lambda: []),
                                   Mock(status_code=201, json=lambda: post),
                                   Mock(status_code=200, json=lambda: [post])]
            self.assertEqual(wordpress.publish(payload), post["link"])
            self.assertEqual(wordpress.publish(payload), post["link"])
            self.assertEqual([call.args[0] for call in request.call_args_list], ["GET", "POST", "GET"])
            self.assertEqual(request.call_args_list[1].args[1], "https://wp.example/wp-json/wp/v2/posts")
            self.assertFalse(request.call_args_list[1].kwargs["allow_redirects"])

    def test_hosted_wordpress_uses_official_bearer_endpoint(self):
        payload = wordpress.build(PRODUCT, {"topic": "options"}, True)
        post = {"status": "publish", "slug": payload["slug"], "link": "https://example.wordpress.com/guide"}
        env = {"WP_URL": "https://example.wordpress.com", "WP_COM_ACCESS_TOKEN": "mock-token"}
        with patch.dict("os.environ", env), patch.object(config, "DRY_RUN", False), (
            patch.object(config, "USE_FIXTURES", False)
        ), patch.object(wordpress.requests, "request", return_value=Mock(status_code=200, json=lambda: [post])) as request:
            self.assertEqual(wordpress.publish(payload), post["link"])
            self.assertEqual(request.call_args.args[1], "https://public-api.wordpress.com/wp/v2/sites/example.wordpress.com/posts")
            self.assertEqual(request.call_args.kwargs["headers"], {"Authorization": "Bearer mock-token"})
            self.assertNotIn("auth", request.call_args.kwargs)


def test_claude_intro_is_checked_and_inserted(monkeypatch):
    from autodeal import writer as w
    p = {"id": "https://link.coupang.com/a/x", "name": "코멧 접이식 선반 3단", "price": 32540,
         "url": "https://link.coupang.com/a/x"}
    monkeypatch.setenv("WP_USE_AI", "1")
    monkeypatch.setattr(wordpress.config, "MOCK_LLM", False)
    answers = iter([{"topic": "fit", "intro": "후기 2만 개 인기 선반이에요."},
                    {"topic": "fit", "intro": "틈새 공간이 아까울 때 코멧 접이식 선반 3단이 지금 32,540원이에요."}])
    monkeypatch.setattr(w, "request_copy", lambda *a: next(answers))
    copy = wordpress.write(p, True)
    assert copy["writer"] == "claude(try 2)"
    html = wordpress.build(p, copy, True)["content"]
    assert "틈새 공간이 아까울 때" in html
    assert html.index("쿠팡 파트너스") < html.index("틈새 공간")
