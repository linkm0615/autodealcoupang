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
from .card import RED, _font
from .deal3 import checked_date, price_parts

KST = timezone(timedelta(hours=9))
W, H = 1080, 1920
IG = "https://graph.instagram.com"
START_HOUR = int(os.environ.get("REELS_START_HOUR", "19"))
END_HOUR = int(os.environ.get("REELS_END_HOUR", "22"))
MEDIA_SITE = os.environ.get("REELS_MEDIA_SITE", "oneul-teukga-media")
HASHTAGS = "#쿠팡추천템 #쿠팡템 #살림템 #자취템 #가성비템 #생활비절약 #장보기"


# ---------- 영상 ----------
FPS = 30
YELLOW, BLACK, WHITE, CREAM = (255, 210, 63), (18, 18, 20), (255, 255, 255), (247, 243, 236)
# (장면, 길이 초): 훅 → 상품 사진 → 가격 → 안내. 자막은 위쪽 1/3(아래는 인스타 버튼·캡션에 가림)
TIMELINE = (("hook", 1.5), ("product", 3.0), ("price", 3.5), ("cta", 3.0))


def _ease_back(t: float) -> float:  # 살짝 튀어나왔다 자리 잡는 움직임
    t = min(max(t, 0.0), 1.0)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def _text(d, xy, text, size, fill, weight="ExtraBold", stroke=0, stroke_fill=BLACK, scale=1.0):
    f = _font(weight, max(10, int(size * scale)))
    d.text(xy, text, font=f, fill=fill, anchor="mm", stroke_width=stroke, stroke_fill=stroke_fill)


def _fit_size(text: str, size: int, max_w: int, weight="ExtraBold") -> int:
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    while size > 40 and d.textlength(text, font=_font(weight, size)) > max_w:
        size -= 4
    return size


def _paste_photo(img, photo, cx, cy, side, scale=1.0, frame=True):
    side = max(10, int(side * scale))
    ph = photo.copy()
    ph.thumbnail((side, side), Image.LANCZOS)
    pad = 36 if frame else 0
    box = Image.new("RGB", (ph.width + pad * 2, ph.height + pad * 2), WHITE)
    box.paste(ph, (pad, pad))
    mask = Image.new("L", box.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, *box.size), radius=48, fill=255)
    img.paste(box, (int(cx - box.width / 2), int(cy - box.height / 2)), mask)


def _partial_circle(d, box, frac, seed=7):
    import math
    import random as _r
    rnd = _r.Random(seed)
    x0, y0, x1, y1 = box
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    steps = max(2, int(90 * frac))
    pts = []
    for i in range(steps + 1):
        t = 2.4 + 2 * math.pi * 1.12 * i / 90
        wob = 1 + 0.04 * math.sin(3 * t) + rnd.uniform(-0.006, 0.006)
        pts.append((cx + rx * wob * math.cos(t), cy + ry * wob * math.sin(t)))
    d.line(pts, fill=RED, width=12, joint="curve")


def _frame(kind: str, t: float, p: dict, call: str, photo, parts: dict) -> Image.Image:
    """t: 장면 안에서 흐른 초."""
    if kind == "hook":
        img = Image.new("RGB", (W, H), YELLOW)
        d = ImageDraw.Draw(img)
        d.text((W // 2, 110), "광고 · 쿠팡 파트너스", font=_font("Bold", 34), fill=(90, 70, 10), anchor="mm")
        sc = 1.35 - 0.35 * _ease_back(t / 0.25)
        _text(d, (W // 2, 520), "생활비", 190, BLACK, scale=sc)
        _text(d, (W // 2, 740), "아끼자 🔥".replace(" 🔥", ""), 190, BLACK, scale=sc)
        if photo is not None and t > 0.5:
            _paste_photo(img, photo, W // 2, 1250, 520, scale=_ease_back((t - 0.5) / 0.3))
        return img
    if kind == "product":
        img = Image.new("RGB", (W, H), CREAM)
        d = ImageDraw.Draw(img)
        size = _fit_size(call, 120, W - 120)
        _text(d, (W // 2, 330), call, size, BLACK, scale=0.85 + 0.15 * _ease_back(t / 0.25))
        if parts["sub"]:
            _text(d, (W // 2, 470), parts["sub"], 70, (120, 110, 96), weight="Bold")
        if photo is not None:
            _paste_photo(img, photo, W // 2, 1060, 700, scale=_ease_back(t / 0.35) * (1 + 0.03 * t / 3))
        else:
            _text(d, (W // 2, 1000), "찾아 둔 특가", 90, RED, scale=_ease_back(t / 0.35))
        return img
    if kind == "price":
        img = Image.new("RGB", (W, H), BLACK)
        d = ImageDraw.Draw(img)
        target = parts.get("unit_price") or p["price"]
        roll = min(1.0, t / 0.7)
        shown = compliance.won(int(target * (1 - (1 - roll) ** 3)))
        if parts["label"]:
            _text(d, (W // 2, 300), f"{parts['label']}에", 110, WHITE)
        size = _fit_size(compliance.won(target), 230, W - 160)
        _text(d, (W // 2, 560), shown, size, YELLOW if roll >= 1 else WHITE)
        if roll >= 1:
            fb = _font("ExtraBold", size)
            tw = d.textlength(compliance.won(target), font=fb)
            _partial_circle(d, (W / 2 - tw / 2 - 50, 560 - size * 0.62, W / 2 + tw / 2 + 50, 560 + size * 0.62),
                            min(1.0, (t - 0.7) / 0.45))
        if parts["sub"] and t > 1.3:
            _text(d, (W // 2, 820), parts["sub"], 80, (200, 200, 200), weight="Bold")
        if photo is not None:
            _paste_photo(img, photo, W // 2, 1300, 440, scale=_ease_back((t - 0.2) / 0.35))
        cd = checked_date(p)
        d.text((W // 2, 1640), f"{cd.month}/{cd.day} 확인 가격 · 바뀔 수 있어요" if cd else "가격은 바뀔 수 있어요", font=_font("Medium", 36), fill=(150, 150, 150), anchor="mm")
        return img
    img = Image.new("RGB", (W, H), YELLOW)  # cta
    d = ImageDraw.Draw(img)
    _text(d, (W // 2, 330), "이런 특가", 130, BLACK, scale=0.9 + 0.1 * _ease_back(t / 0.25))
    _text(d, (W // 2, 500), "매일 찾아서", 130, BLACK, scale=0.9 + 0.1 * _ease_back((t - 0.1) / 0.25))
    pill = "프로필 링크에 모아둬요"
    fb = _font("ExtraBold", 78)
    bw = ImageDraw.Draw(img).textlength(pill, font=fb) + 90
    bounce = abs(__import__("math").sin(t * 5)) * 18
    d.rounded_rectangle(((W - bw) / 2, 640 - bounce, (W + bw) / 2, 770 - bounce), radius=65, fill=BLACK)
    d.text((W // 2, 705 - bounce), pill, font=fb, fill=YELLOW, anchor="mm")
    if photo is not None:
        _paste_photo(img, photo, W // 2, 1200, 480)
    return img


def _audio(out: Path, total: float):
    """장면이 바뀔 때 '톡', 가격이 멈출 때 '띵' — 저작권 없는 합성음."""
    marks, at = [], 0.0
    for kind, sec in TIMELINE:
        marks.append(("pop", at))
        if kind == "price":
            marks.append(("ding", at + 0.7))
        at += sec
    ins, labels = [], []
    for i, (kind, start) in enumerate(marks):
        src = ("sine=f=660:d=0.09" if kind == "pop" else "sine=f=1320:d=0.6")
        fade = "afade=t=out:st=0:d=0.09" if kind == "pop" else "afade=t=out:st=0.05:d=0.55"
        ins += ["-f", "lavfi", "-i", src]
        labels.append(f"[{i}:a]{fade},volume=0.5,adelay={int(start * 1000)}|{int(start * 1000)}[a{i}]")
    graph = ";".join(labels) + ";" + "".join(f"[a{i}]" for i in range(len(marks))) + \
        f"amix=inputs={len(marks)}:normalize=0,apad,atrim=0:{total},aformat=channel_layouts=stereo[a]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *ins, "-filter_complex", graph, "-map", "[a]",
                    "-ar", "44100", str(out)], check=True)


def render(p: dict, call: str, out: Path, now: datetime) -> Path:
    photo = card.product_photo(p)
    parts = price_parts(p)
    total = sum(sec for _, sec in TIMELINE)
    tmp = Path(tempfile.mkdtemp())
    wav = tmp / "a.wav"
    _audio(wav, total)
    out.parent.mkdir(parents=True, exist_ok=True)
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav),
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-b:v", "6M",
                            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(out)],
                           stdin=subprocess.PIPE)
    for kind, sec in TIMELINE:
        for i in range(int(sec * FPS)):
            enc.stdin.write(_frame(kind, i / FPS, p, call, photo, parts).tobytes())
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("영상 인코딩 실패")
    return out


def caption(p: dict, call: str, now: datetime) -> str:
    parts = price_parts(p)
    cd = checked_date(p)  # 게시한 날이 아니라 가격을 확인한 날
    price = (f"{parts['label']}에 {parts['big']} ({parts['sub']})" if parts["label"]
             else compliance.won(p["price"]))
    text = "\n".join([
        "[광고] 쿠팡 파트너스 활동으로 일정액의 수수료를 받습니다.",
        "",
        f"{call} {price} 🔥",
        (f"※ {cd.month}/{cd.day} 확인 가격이라 바뀔 수 있어요" if cd else "※ 가격은 바뀔 수 있어요"),
        "",
        "이런 생활비 아끼는 특가, 매일 찾아서 프로필 링크에 모아둬요 🔗",
        "",
        HASHTAGS,
    ])
    problems = compliance.check(text.replace(HASHTAGS, ""), {**p, **{k: parts[k] for k in ("qty", "unit_price") if k in parts},
                                                             "d": f"{cd.month} {cd.day}" if cd else ""})
    if problems:
        raise ValueError(f"캡션 검수 실패: {problems}")
    return text


# ---------- 공개 주소(Netlify 미디어 사이트) ----------
def host_video(path: Path, name: str) -> str:
    """영상 공개 주소. 1순위: GitHub cards 브랜치 + jsDelivr(무료, video/mp4로 제공). 2순위: Netlify."""
    from . import hosting
    raw = hosting.upload(path, f"reels/{name}")
    if raw:
        # raw.githubusercontent.com/{repo}/{sha}/{path} → cdn.jsdelivr.net/gh/{repo}@{sha}/{path}
        owner, repo, sha, rest = raw.split("/", 6)[3:7]
        url = f"https://cdn.jsdelivr.net/gh/{owner}/{repo}@{sha}/{rest}"
        for _ in range(12):
            try:
                h = requests.head(url, timeout=30, allow_redirects=True)
                if h.status_code == 200 and "video" in h.headers.get("content-type", ""):
                    return url
            except requests.RequestException:
                pass
            time.sleep(5)
        print(f"[warn] jsDelivr 주소 확인 실패, raw 주소로 시도: {url}")
        return raw
    return _host_netlify(path, name)


def _host_netlify(path: Path, name: str) -> str:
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
FB = "https://graph.facebook.com/v21.0"


def _token() -> str:
    """복사·붙여넣기 때 섞인 공백·따옴표·'Bearer '·'access_token=' 같은 군더더기를 걷어낸다."""
    t = os.environ.get("INSTAGRAM_ACCESS_TOKEN", "").strip().strip('"\'').strip()
    for prefix in ("Bearer ", "bearer ", "access_token="):
        if t.startswith(prefix):
            t = t[len(prefix):]
    return "".join(t.split())


def token_kind() -> str:
    """토큰 종류만 알려 준다(값은 노출하지 않음): IG=인스타 로그인, EAA=페이스북 로그인, TH=스레드 토큰."""
    t = _token()
    kind = ("인스타그램 로그인(IG)" if t.startswith("IG") else "페이스북 로그인(EAA)" if t.startswith("EAA")
            else "스레드 토큰(TH) — 인스타에는 못 씀" if t.startswith("TH") else "알 수 없는 형식")
    return f"{kind}, 길이 {len(t)}"


def _base() -> str:
    return FB if _token().startswith("EAA") else IG


def _ig(method: str, path: str, **params) -> dict:
    params["access_token"] = _token()
    r = requests.request(method, f"{_base()}/{path}", params=params if method == "GET" else None,
                         data=params if method != "GET" else None, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram API {r.status_code} [{token_kind()}]: {r.text[:300]}")
    return r.json()


def _account_id() -> str:
    if _base() == FB:  # 페이스북 로그인 토큰: 연결된 페이지의 인스타 비즈니스 계정을 찾는다
        if os.environ.get("INSTAGRAM_USER_ID"):
            return os.environ["INSTAGRAM_USER_ID"]
        pages = _ig("GET", "me/accounts", fields="name,instagram_business_account{id,username}").get("data", [])
        ig = next((p["instagram_business_account"] for p in pages if p.get("instagram_business_account")), None)
        if ig:
            return ig["id"]
        me = _ig("GET", "me", fields="id,name")  # 페이지 토큰이면 me가 곧 페이지
        try:
            ig = _ig("GET", "me", fields="instagram_business_account{id,username}").get("instagram_business_account")
        except RuntimeError:
            ig = None
        if ig:
            return ig["id"]
        try:
            perms = [p["permission"] for p in _ig("GET", "me/permissions").get("data", []) if p.get("status") == "granted"]
        except RuntimeError as e:
            perms = [f"(권한 조회 실패: {str(e)[:120]})"]
        raise RuntimeError(f"인스타 비즈니스 계정을 찾지 못함 · 토큰 주인: {me.get('name')} · 페이지 {len(pages)}개 "
                           f"({', '.join(p.get('name', '?') for p in pages)}) · 허용된 권한: {', '.join(perms)}")
    me = _ig("GET", "me", fields="user_id,username")
    return me.get("user_id") or me["id"]


def publish(video_url: str, text: str) -> str:
    uid = _account_id()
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
    if not _token().startswith("IG"):
        return _token()  # 인스타 로그인 토큰만 이 방식으로 갱신된다(그 외는 그대로 둠)
    r = requests.get(f"{IG}/refresh_access_token", params={"grant_type": "ig_refresh_token",
                                                           "access_token": _token()}, timeout=30)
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


STATUS_FILE = config.ROOT / "data" / "reels_status.json"


def _status(ok: bool, message: str):
    """마지막 릴스 시도 결과를 저장소에 남긴다(실행 기록을 못 열 때도 확인 가능). 토큰 값은 지운다."""
    for key in ("INSTAGRAM_ACCESS_TOKEN", "NETLIFY_AUTH_TOKEN"):
        if os.environ.get(key):
            message = message.replace(os.environ[key], "***")
    if _token():
        message = message.replace(_token(), "***")
    STATUS_FILE.write_text(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "ok": ok,
                                       "message": message[:500]}, ensure_ascii=False, indent=1), encoding="utf-8")


PAUSE_FILE = config.ROOT / "data" / "reels_paused"  # 이 파일이 있으면 릴스를 올리지 않는다(사장님 지시로 일시 중지)


def run() -> int:
    if PAUSE_FILE.exists():
        print("[info] 릴스 일시 중지 중(data/reels_paused)")
        return 0
    now = datetime.now(timezone.utc)
    kst = now.astimezone(KST)
    if config.paused(now) or not START_HOUR <= kst.hour <= END_HOUR:
        return 0
    if not os.environ.get("INSTAGRAM_ACCESS_TOKEN"):
        print("[info] 릴스: INSTAGRAM_ACCESS_TOKEN이 없어 건너뜁니다.")
        _status(False, "INSTAGRAM_ACCESS_TOKEN 없음(실행 시작 시점 기준)")
        return 0
    try:
        return _run(now, kst)
    except Exception as e:
        _status(False, f"{type(e).__name__}: {e}")
        raise


def _run(now, kst) -> int:
    from .main import load_state, save_state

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
    _status(True, f"게시 완료 {media_id}")
    print(f"[info] 릴스 게시 완료: {media_id}")
    return 0


def check() -> int:
    """마지막 릴스가 인스타에 실제로 있는지 조회해 data/reels_status.json에 남긴다(게시하지 않음)."""
    from .main import load_state
    reels = load_state().get("reels", [])
    if not reels:
        _status(False, "확인할 릴스 기록 없음")
        return 0
    m = _ig("GET", reels[-1]["media_id"], fields="permalink,media_type,media_product_type,timestamp")
    _status(True, f"인스타 확인: {m.get('media_product_type')} {m.get('timestamp')} {m.get('permalink')}")
    print(f"[info] 인스타 확인: {m}")
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(check() if sys.argv[1:] == ["check"] else run())
