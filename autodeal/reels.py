"""인스타 릴스 '오늘의 특가' (12/29 사장님 지시, 지침: .claude/skills/reels-deal-video B형 응용).

하루 1편, 19~22시(KST). 오늘 스레드에 소개한 상품 하나를 골라 11초 세로 영상(1080×1920)을 만든다.
드리미나는 공개 API가 없어, 스레드 카드(autodeal/card.py)를 줌·자막으로 움직이는 방식으로 자동 제작한다.
영상은 Netlify 미디어 사이트에 올려 공개 주소를 만들고, 인스타그램 API(Instagram 로그인)로 게시한다.

표시 규칙: 캡션 첫 줄 대가성 문구, 첫 화면 '광고 · 쿠팡 파트너스'. 가격은 확인 날짜를 밝히고 바뀔 수 있다고 쓴다.
'오늘까지·최저가·무조건' 같은 표현은 쓰지 않는다. 실사·AI 장면이 아니라 AI 표시는 넣지 않는다.
"""
import io
import json
import os
import subprocess
import tempfile
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from PIL import Image, ImageDraw

from . import card, compliance, config
from .card import BG, INK, RED, _font
from .deal3 import price_parts

KST = timezone(timedelta(hours=9))
W, H = 1080, 1920
IG = "https://graph.instagram.com"
START_HOUR = int(os.environ.get("REELS_START_HOUR", "19"))
END_HOUR = int(os.environ.get("REELS_END_HOUR", "22"))
MEDIA_SITE = os.environ.get("REELS_MEDIA_SITE", "oneul-teukga-media")
HASHTAGS = "#쿠팡추천템 #쿠팡템 #살림템 #자취템 #가성비템 #생활비절약 #장보기"


# ---------- 영상 ----------
def _outlined(d, xy, text, font, fill=(255, 255, 255), stroke=(20, 20, 20), width=8, anchor="mm"):
    d.text(xy, text, font=font, fill=fill, stroke_width=width, stroke_fill=stroke, anchor=anchor)


def _frame(card_img: Image.Image, top: list[tuple[str, int, tuple]], bottom: str | None = None, ad=False):
    """세로 화면: 위쪽 1/3에 자막(인스타 버튼에 가리지 않게), 가운데 카드."""
    img = Image.new("RGB", (W, H), BG)
    c = card_img.copy()
    c.thumbnail((940, 1175))
    img.paste(c, ((W - c.width) // 2, 560))
    d = ImageDraw.Draw(img)
    y = 190
    for text, size, color in top:
        f = _font("ExtraBold", size)
        _outlined(d, (W // 2, y), text, f, fill=color)
        y += int(size * 1.25)
    if ad:
        d.text((W // 2, 90), "광고 · 쿠팡 파트너스", font=_font("Bold", 34), fill=(110, 104, 96), anchor="mm")
    if bottom:
        f = _font("ExtraBold", 64)
        bw = d.textlength(bottom, font=f) + 80
        d.rounded_rectangle(((W - bw) / 2, 1520, (W + bw) / 2, 1630), radius=55, fill=INK)
        d.text((W // 2, 1575), bottom, font=f, fill=(255, 255, 255), anchor="mm")
    return img


def scenes(p: dict, call: str, card_img: Image.Image) -> list[tuple[Image.Image, float]]:
    parts = price_parts(p)
    hook = f"이게 {parts['big']}?!" if not parts["label"] else f"{parts['label']}에 {parts['big']}?!"
    name = call if len(call) <= 12 else call[:12]
    second = parts["sub"] or compliance.won(p["price"])
    return [
        (_frame(card_img, [(hook, 104, (255, 255, 255))], ad=True), 2.5),
        (_frame(card_img, [(name, 92, (255, 255, 255)), (second, 76, (255, 214, 64))]), 5.0),
        # 아래쪽은 인스타 버튼·캡션에 가리므로 안내도 위쪽 1/3에 둔다
        (_frame(card_img, [("이런 특가 매일 찾아서", 80, (255, 255, 255)), ("프로필 링크에 모아둬요", 84, (255, 214, 64))]), 3.5),
    ]


def render(p: dict, call: str, out: Path, now: datetime) -> Path:
    tmp = Path(tempfile.mkdtemp())
    card_path = card.render(p, call, tmp / "card.jpg", now)
    card_img = Image.open(card_path).convert("RGB")
    inputs, filters = [], []
    for i, (img, sec) in enumerate(scenes(p, call, card_img)):
        f = tmp / f"s{i}.png"
        img.save(f)
        inputs += ["-i", str(f)]  # 사진 1장 → zoompan이 장면 길이만큼 프레임을 만든다
        frames = int(sec * 30)
        # 아주 천천히 다가가는 줌(1.00→1.03)으로 정지 화면 느낌을 줄인다
        filters.append(f"[{i}:v]scale=2160:3840,zoompan=z='1+0.03*on/{frames}':x='iw/2-(iw/zoom/2)':"
                       f"y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps=30,setsar=1[v{i}]")
    n = len(filters)
    graph = ";".join(filters) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"
    total = sum(sec for _, sec in scenes(p, call, card_img))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs,
           "-f", "lavfi", "-t", str(total), "-i", "anullsrc=r=44100:cl=stereo",
           "-filter_complex", graph, "-map", "[v]", "-map", f"{n}:a",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-r", "30", "-b:v", "5M",
           "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(out)]
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(cmd, check=True)
    return out


def caption(p: dict, call: str, now: datetime) -> str:
    parts = price_parts(p)
    price = (f"{parts['label']}에 {parts['big']} ({parts['sub']})" if parts["label"]
             else compliance.won(p["price"]))
    text = "\n".join([
        "[광고] 쿠팡 파트너스 활동으로 일정액의 수수료를 받습니다.",
        "",
        f"{call} {price} 🔥",
        f"※ {now.month}/{now.day} 확인 가격이라 바뀔 수 있어요",
        "",
        "이런 생활비 아끼는 특가, 매일 찾아서 프로필 링크에 모아둬요 🔗",
        "",
        HASHTAGS,
    ])
    problems = compliance.check(text.replace(HASHTAGS, ""), {**p, **{k: parts[k] for k in ("qty", "unit_price") if k in parts},
                                                             "d": f"{now.month} {now.day}"})
    if problems:
        raise ValueError(f"캡션 검수 실패: {problems}")
    return text


# ---------- 공개 주소(Netlify 미디어 사이트) ----------
def host_video(path: Path, name: str) -> str:
    token = os.environ.get("NETLIFY_AUTH_TOKEN")
    if not token:
        raise RuntimeError("NETLIFY_AUTH_TOKEN이 없어 영상을 올릴 수 없습니다.")
    api, h = "https://api.netlify.com/api/v1", {"Authorization": f"Bearer {token}"}
    sites = requests.get(f"{api}/sites", headers=h, params={"name": MEDIA_SITE, "filter": "all"}, timeout=30).json()
    site = next((s for s in sites if s.get("name") == MEDIA_SITE), None)
    if not site:
        site = requests.post(f"{api}/sites", headers=h, json={"name": MEDIA_SITE}, timeout=30).json()
    requests.patch(f"{api}/sites/{site['id']}", headers=h, json={"sso_login": False}, timeout=30)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.write(path, f"reels/{name}")
        z.writestr("index.html", "<!doctype html><meta charset=utf-8><title>media</title>")
    r = requests.post(f"{api}/sites/{site['id']}/deploys", headers={**h, "Content-Type": "application/zip"},
                      data=buf.getvalue(), timeout=120)
    r.raise_for_status()
    deploy = r.json()
    for _ in range(30):  # 배포가 공개될 때까지 대기
        if requests.get(f"{api}/deploys/{deploy['id']}", headers=h, timeout=30).json().get("state") == "ready":
            break
        time.sleep(4)
    url = f"https://{MEDIA_SITE}.netlify.app/reels/{name}"
    for _ in range(10):
        if requests.head(url, timeout=30).status_code == 200:
            return url
        time.sleep(5)
    raise RuntimeError(f"영상 공개 주소 확인 실패: {url}")


# ---------- 인스타그램 게시 ----------
def _ig(method: str, path: str, **params) -> dict:
    params["access_token"] = os.environ["INSTAGRAM_ACCESS_TOKEN"]
    r = requests.request(method, f"{IG}/{path}", params=params if method == "GET" else None,
                         data=params if method != "GET" else None, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram API {r.status_code}: {r.text[:300]}")
    return r.json()


def publish(video_url: str, text: str) -> str:
    me = _ig("GET", "me", fields="user_id,username")
    uid = me.get("user_id") or me["id"]
    c = _ig("POST", f"{uid}/media", media_type="REELS", video_url=video_url, caption=text, share_to_feed="true")
    for _ in range(60):
        st = _ig("GET", c["id"], fields="status_code,status")
        if st.get("status_code") == "FINISHED":
            return _ig("POST", f"{uid}/media_publish", creation_id=c["id"])["id"]
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"릴스 처리 실패: {st}")
        time.sleep(10)
    raise RuntimeError("릴스 처리 시간 초과")


def refresh_token() -> str:
    r = requests.get(f"{IG}/refresh_access_token", params={"grant_type": "ig_refresh_token",
                                                           "access_token": os.environ["INSTAGRAM_ACCESS_TOKEN"]}, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


# ---------- 실행 ----------
def pick(state: dict, now: datetime) -> dict | None:
    """오늘 스레드에 소개한 3줄 특가 상품 중 아직 릴스로 안 만든 첫 상품(없으면 최근 2일)."""
    done = {r.get("product_id") for r in state.get("reels", [])}
    today = now.astimezone(KST).date()
    recent = [h for h in state["history"] if h.get("style") == "deal3" and h.get("post_id")
              and (h["product"]["id"] not in done)
              and (today - datetime.fromisoformat(h["at"]).astimezone(KST).date()).days <= 1]
    recent.sort(key=lambda h: (datetime.fromisoformat(h["at"]).astimezone(KST).date() != today, h["at"]))
    return recent[0] if recent else None


def run() -> int:
    from .main import load_state, save_state

    now = datetime.now(timezone.utc)
    kst = now.astimezone(KST)
    if not os.environ.get("INSTAGRAM_ACCESS_TOKEN"):
        print("[info] 릴스: INSTAGRAM_ACCESS_TOKEN이 없어 건너뜁니다.")
        return 0
    if config.paused(now) or not START_HOUR <= kst.hour <= END_HOUR:
        return 0
    state = load_state()
    if any(datetime.fromisoformat(r["at"]).astimezone(KST).date() == kst.date() for r in state.get("reels", [])):
        return 0  # 하루 1편
    h = pick(state, now)
    if not h:
        print("[info] 릴스: 오늘 소개한 상품이 없어 건너뜁니다.")
        return 0
    p = h["product"]
    call = h.get("call") or (h["post"].splitlines()[3].split(" 득템")[0].replace("이 정도면 ", "").replace("오늘 ", "")
                             .split(" 가격")[0].split(" 지금")[0])
    name = f"{kst.strftime('%Y%m%d')}.mp4"
    out = Path(tempfile.gettempdir()) / "autodeal-reels" / name
    render(p, call, out, now)
    text = caption(p, call, kst)
    print(f"[info] 릴스 제작: {p['name']} ({out.stat().st_size // 1024}KB)\n{text}")
    if config.DRY_RUN:
        print("[info] DRY_RUN: 릴스를 게시하지 않았습니다.")
        return 0
    url = host_video(out, name)
    media_id = publish(url, text)
    state.setdefault("reels", []).append({"at": now.isoformat(), "product_id": p["id"], "media_id": media_id,
                                          "video_url": url, "caption": text})
    save_state(state)
    print(f"[info] 릴스 게시 완료: {media_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
