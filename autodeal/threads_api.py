"""Meta 공식 Threads API로 글 발행 / 댓글(링크) 달기 / 토큰 갱신."""
import time

import requests

from . import config

API = "https://graph.threads.net/v1.0"


def _post(path: str, params: dict) -> dict:
    params = {**params, "access_token": config.THREADS_ACCESS_TOKEN}
    r = requests.post(f"{API}/{path}", data=params, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Threads API {r.status_code}: {r.text[:300]}")
    return r.json()


def _wait_ready(container_id: str, timeout: int = 60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = requests.get(f"{API}/{container_id}",
                         params={"fields": "status,error_message",
                                 "access_token": config.THREADS_ACCESS_TOKEN}, timeout=20)
        status = r.json().get("status")
        if status == "FINISHED":
            return
        if status == "ERROR":
            raise RuntimeError(f"미디어 처리 실패: {r.json().get('error_message')}")
        time.sleep(5)
    raise RuntimeError("미디어 처리 시간 초과")


def publish(text: str, image_url: str | None = None, reply_to: str | None = None) -> str:
    """글을 발행하고 게시물 ID를 돌려준다. 이미지가 실패하면 텍스트로 다시 시도한다."""
    uid = config.THREADS_USER_ID
    params = {"text": text}
    if reply_to:
        params["reply_to_id"] = reply_to
    if image_url:
        try:
            c = _post(f"{uid}/threads", {**params, "media_type": "IMAGE", "image_url": image_url})
            _wait_ready(c["id"])
            return _post(f"{uid}/threads_publish", {"creation_id": c["id"]})["id"]
        except Exception as e:
            print(f"[warn] 이미지 발행 실패, 텍스트로 재시도: {e}")
    c = _post(f"{uid}/threads", {**params, "media_type": "TEXT"})
    time.sleep(3)
    return _post(f"{uid}/threads_publish", {"creation_id": c["id"]})["id"]


def refresh_token() -> str:
    """장기 토큰(60일)을 새 60일 토큰으로 갱신. 만료 전(발급 24시간 이후)에만 가능."""
    r = requests.get("https://graph.threads.net/refresh_access_token",
                     params={"grant_type": "th_refresh_token",
                             "access_token": config.THREADS_ACCESS_TOKEN}, timeout=20)
    r.raise_for_status()
    return r.json()["access_token"]


INSIGHT_METRICS = ("views", "likes", "replies", "reposts", "quotes")


def insights(media_id: str) -> dict:
    """게시물 성과(조회·좋아요·댓글·리포스트·인용). threads_manage_insights 권한이 필요하다."""
    r = requests.get(f"{API}/{media_id}/insights",
                     params={"metric": ",".join(INSIGHT_METRICS),
                             "access_token": config.THREADS_ACCESS_TOKEN}, timeout=20)
    if r.status_code >= 400:
        raise RuntimeError(f"Threads 인사이트 {r.status_code}: {r.text[:200]}")
    out = {}
    for item in r.json().get("data", []):
        if item.get("total_value"):
            out[item["name"]] = int(item["total_value"].get("value", 0))
        elif item.get("values"):
            out[item["name"]] = int(item["values"][0].get("value", 0))
    return out
