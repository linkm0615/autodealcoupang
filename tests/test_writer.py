from autodeal import compliance, writer

PRODUCTS = [
    {"id": "a", "name": "엠페니 다용도 청소솔 청소브러쉬, 화이트, 2개", "price": 5400, "rocket": True},
    {"id": "b", "name": "코멧 스프레이 밀대걸레 + 극세사 패드 5개 + 클리너", "price": 9810},
    {"id": "c", "name": "이동식 틈새 트롤리 3단", "price": 5870, "original_price": 8900},
    {"id": "d", "name": "제주 감귤 5kg", "price": 15900, "original_price": 21900},
    {"id": "e", "name": "무선 미니 핸디 청소기", "price": 39800},
]


def test_system_prompt_comes_from_skill_file():
    assert writer.SKILL_FILE.exists()
    assert writer.SYSTEM.startswith("너는 스레드")
    assert "질문으로 시작하지 않는다" in writer.SYSTEM


def test_templates_follow_guide(monkeypatch):
    for fmt in writer.THREAD_FORMATS:
        monkeypatch.setattr(writer, "variant", lambda p, c, f=fmt: f)
        for p in PRODUCTS:
            for with_link in (True, False):
                out = writer._template(p, with_link)
                first = out["post"].splitlines()[0]
                assert not first.rstrip().endswith("?"), out["post"]
                assert "수집 기준" not in out["post"]
                assert "자세한 조건은" not in out["post"]
                assert compliance.check(out["post"] + "\n" + out["reply_line"], p) == []
                assert (out["reply_line"] != "") == with_link
