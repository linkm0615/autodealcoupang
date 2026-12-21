import random
from datetime import datetime, timedelta, timezone

from autodeal import insights, writer

NOW = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)
P = {"id": "x", "name": "테스트 선반", "price": 10000}


def rec(hook, views, hours_ago=48, **extra):
    return {"at": (NOW - timedelta(hours=hours_ago)).isoformat(), "hook": hook, "post": f"{hook} 첫 줄\n둘째 줄",
            "post_id": f"id-{hook}-{views}", "insights": {"views": views}, **extra}


def test_explores_least_used_hooks_first():
    state = {"history": [rec("상황 공감", 100), rec("한 줄 발견", 50)]}
    hook = insights.choose_hook(state, P, random.Random(1))
    assert hook in {"이런 분께", "고르는 기준"}  # 정가 없는 상품은 가격 앵커 제외, 아직 안 쓴 유형부터


def test_exploits_best_hook_after_samples():
    hooks = ["상황 공감", "이런 분께", "한 줄 발견", "고르는 기준"]
    hist = [rec(h, 1000 if h == "한 줄 발견" else 100) for h in hooks for _ in range(3)]
    picks = [insights.choose_hook({"history": hist}, P, random.Random(i)) for i in range(200)]
    assert picks.count("한 줄 발견") > 140  # 75% 활용 + 탐색 중 일부


def test_collect_timing_and_report(monkeypatch, tmp_path):
    monkeypatch.setattr(insights.config, "DRY_RUN", False)
    monkeypatch.setattr(insights.config, "THREADS_ACCESS_TOKEN", "t")
    monkeypatch.setattr(insights, "REPORT_FILE", tmp_path / "insights.md")
    calls = []
    monkeypatch.setattr(insights.threads_api, "insights", lambda mid: calls.append(mid) or {"views": 7, "likes": 1})
    fresh = {"at": (NOW - timedelta(hours=3)).isoformat(), "post_id": "fresh", "hook": "상황 공감", "post": "a"}
    day = {"at": (NOW - timedelta(hours=30)).isoformat(), "post_id": "day", "hook": "상황 공감", "post": "b"}
    redo = {"at": (NOW - timedelta(hours=80)).isoformat(), "post_id": "redo", "hook": "상황 공감", "post": "c",
            "insights_at": (NOW - timedelta(hours=56)).isoformat(), "insights": {"views": 1}}
    done = {"at": (NOW - timedelta(hours=100)).isoformat(), "post_id": "done", "hook": "상황 공감", "post": "d",
            "insights_at": (NOW - timedelta(hours=20)).isoformat(), "insights": {"views": 1}}
    state = {"history": [fresh, day, redo, done]}
    assert insights.collect(state, NOW)
    assert calls == ["day", "redo"]
    assert insights.score(day["insights"]) == 12
    assert "| 상황 공감 |" in (tmp_path / "insights.md").read_text(encoding="utf-8")


def test_template_reports_effective_hook():
    out = writer._template(P, False, "이런 분께")
    assert out["hook"] == "상황 공감"  # 기본 문구는 대상을 지어내지 않으므로 상황 공감으로 대체


def test_own_link_reply_not_counted():
    h = rec("상황 공감", 3, reply_id="r1")
    h["insights"] = {"views": 3, "replies": 1}
    assert insights.score(insights.adjusted(h)) == 3
