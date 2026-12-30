"""스레드 글에 붙이는 상품 카드 이미지(1080×1350, JPEG).

쿠팡 주문·배송 화면을 흉내 내지 않는다(배송준비중·도착일·쿠팡 배지·카트 아이콘 없음 — 소비자 오인 방지).
상품 사진은 시트 '이미지' 칸(사장님이 넣은 주소)만 쓴다. 파트너스 HTML 배너(가격이 박힌 이미지)는 쓰지 않는다.
사진이 없거나 받지 못하면 글자형 카드로 만든다.
"""
import hashlib
import io
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

from .deal3 import price_parts
from . import store

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
W, H = 1080, 1350
BG = (247, 243, 236)
INK = (28, 28, 30)
GRAY = (120, 116, 110)
RED = (226, 45, 40)
KST = timezone(timedelta(hours=9))
WEEK = "월화수목금토일"


def _font(weight: str, size: int):
    return ImageFont.truetype(str(FONTS / f"Pretendard-{weight}.otf"), size)


def product_photo(p: dict) -> Image.Image | None:
    """시트 '이미지' 칸 사진이 우선. 없으면 파트너스 '이미지+텍스트' 배너에서 상품 사진 영역만 잘라 쓴다
    (쿠팡 로고·상품명·버튼은 잘려 나간다)."""
    photo = _photo(p.get("image"))
    if photo:
        return photo
    banner = _photo(p.get("banner"), min_side=100)
    if not banner or banner.height < banner.width * 1.5:
        return None
    # 실측(240×480, 12/29 배너 14장 동일): 위 로고, 사진 x 10~230 · y 74~294, 아래 상품명·로켓·버튼(가격 없음)
    w, h = banner.size
    sq = banner.crop((round(w * 10 / 240), round(h * 74 / 480), round(w * 230 / 240), round(h * 294 / 480)))
    return upscale(sq.convert("RGB"))


EDSR_URL = "https://raw.githubusercontent.com/Saafke/EDSR_Tensorflow/master/models/EDSR_x4.pb"
_SR = None
_CACHE: dict[int, Image.Image] = {}


def upscale(img: Image.Image) -> Image.Image:
    """배너 사진(220px)을 4배로 키운다. AI 초해상도(EDSR)가 되면 그걸로, 안 되면 일반 확대 + 선명하게.
    EDSR 모델(38MB)은 처음 한 번 받아 ~/.cache/autodeal 에 둔다."""
    key = hash(img.tobytes())
    if key in _CACHE:
        return _CACHE[key].copy()
    out = None
    try:
        out = _edsr(img)
    except Exception as e:
        print(f"[warn] AI 확대를 못 해 일반 확대로 대신합니다: {e}")
    if out is None:
        out = img.resize((img.width * 4, img.height * 4), Image.LANCZOS)
    from PIL import ImageFilter
    out = out.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2))
    _CACHE[key] = out
    return out.copy()


def _edsr(img: Image.Image) -> Image.Image | None:
    global _SR
    import numpy as np
    try:
        import cv2
    except ImportError:
        return None
    if _SR is None:
        model = Path.home() / ".cache" / "autodeal" / "EDSR_x4.pb"
        if not model.exists() or model.stat().st_size < 30_000_000:
            model.parent.mkdir(parents=True, exist_ok=True)
            r = requests.get(EDSR_URL, timeout=120)
            r.raise_for_status()
            model.write_bytes(r.content)
        sr = cv2.dnn_superres.DnnSuperResImpl_create()
        sr.readModel(str(model))
        sr.setModel("edsr", 4)
        _SR = sr
    up = _SR.upsample(cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR))
    return Image.fromarray(cv2.cvtColor(up, cv2.COLOR_BGR2RGB))


def _photo(url: str | None, min_side: int = 200) -> Image.Image | None:
    if not url:
        return None
    for attempt in range(3):  # 이미지 서버 연결이 가끔 끊겨 두 번 더 시도한다
        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            img = Image.open(io.BytesIO(r.content)).convert("RGB")
            return img if min(img.size) >= min_side else None
        except Exception as e:
            if attempt == 2:
                print(f"[warn] 상품 사진을 받지 못해 글자형 카드로 만듭니다: {e}")
    return None


def _fit(draw, text: str, weight: str, size: int, max_w: int, min_size: int = 28):
    while size > min_size and draw.textlength(text, font=_font(weight, size)) > max_w:
        size -= 2
    return _font(weight, size)


def _wrap(draw, text: str, font, max_w: int, lines: int = 2) -> list[str]:
    out, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                out.append(cur)
            cur = word
        if len(out) == lines:
            break
    if cur and len(out) < lines:
        out.append(cur)
    if len(out) == lines and " ".join(out) != text:
        while out[-1] and draw.textlength(out[-1] + "…", font=font) > max_w:
            out[-1] = out[-1][:-1]
        out[-1] += "…"
    return out


def _hand_circle(draw, box, seed: int):
    """빨간 손그림 원: 살짝 찌그러진 타원을 1.15바퀴 그려 끝이 겹치게 한다."""
    rnd = random.Random(seed)
    x0, y0, x1, y1 = box
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    start = rnd.uniform(0, math.pi)
    pts = []
    steps = 90
    for i in range(steps + 1):
        t = start + 2 * math.pi * 1.15 * i / steps
        wob = 1 + 0.04 * math.sin(3 * t + seed % 7) + rnd.uniform(-0.008, 0.008)
        grow = 1 + 0.06 * i / steps  # 두 번째 바퀴는 조금 바깥으로
        pts.append((cx + rx * wob * grow * math.cos(t), cy + ry * wob * grow * math.sin(t) - 6 * i / steps))
    draw.line(pts, fill=RED, width=9, joint="curve")
    # 오른쪽 위 체크 표시
    bx, by = x1 - 10, y0 - 18
    draw.line([(bx, by + 22), (bx + 18, by + 42), (bx + 54, by - 6)], fill=RED, width=10, joint="curve")


def render(p: dict, call: str, out_path: Path, now: datetime | None = None) -> Path:
    now = (now or datetime.now(timezone.utc)).astimezone(KST)
    seed = int(hashlib.sha256(str(p.get("id") or p["name"]).encode()).hexdigest()[:8], 16)
    parts = price_parts(p)
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # 상단: 라벨 + 확인 날짜
    pill = _font("Bold", 34)
    from .deal3 import checked_date
    cd = checked_date(p)  # 게시한 날이 아니라 가격을 확인한 날
    label = "오늘 찾은 특가" if cd == now.date() else "찾아 둔 특가"
    lw = d.textlength(label, font=pill)
    d.rounded_rectangle((70, 70, 70 + lw + 56, 136), radius=33, fill=INK)
    d.text((98, 80), label, font=pill, fill=(255, 255, 255))
    date = f"{cd.month}.{cd.day} ({WEEK[cd.weekday()]}) 확인 가격" if cd else f"가격은 {store.of(p)['name']}에서 확인"
    df = _font("Medium", 30)
    d.text((W - 70 - d.textlength(date, font=df), 88), date, font=df, fill=GRAY)

    photo = product_photo(p)
    side = 500 if photo else 0
    name_size, price_size = (64, 116) if photo else (92, 170)
    nf = _fit(d, call, "ExtraBold", name_size, W - 160)
    sf = _font("Medium", 30)
    name_lines = _wrap(d, p["name"], sf, W - 200, lines=1 if photo else 2)
    pf = _fit(d, parts["big"], "ExtraBold", price_size, W - 420)
    lf = _font("Bold", max(40, pf.size // 2))
    bf = _font("Bold", 44)
    pb = d.textbbox((0, 0), parts["big"], font=pf)
    price_h = pb[3] - pb[1]
    gap = 44 if photo else 70
    blocks = ([side + 40 + gap] if photo else []) + [nf.size + 18, 42 * len(name_lines) + gap + 30,
                                                       price_h + 40, (60 if parts["sub"] else 0)]
    top, bottom = 170, H - 150
    y = top + max(0, (bottom - top - sum(blocks)) // 2)

    if photo:
        photo.thumbnail((side, side))
        frame = Image.new("RGB", (side + 40, side + 40), (255, 255, 255))
        frame.paste(photo, ((side + 40 - photo.width) // 2, (side + 40 - photo.height) // 2))
        mask = Image.new("L", frame.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, *frame.size), radius=36, fill=255)
        img.paste(frame, ((W - frame.width) // 2, y), mask)
        y += frame.height + gap

    # 호칭(크게) + 상품명(작게)
    d.text(((W - d.textlength(call, font=nf)) / 2, y), call, font=nf, fill=INK)
    y += nf.size + 18
    for line in name_lines:
        d.text(((W - d.textlength(line, font=sf)) / 2, y), line, font=sf, fill=GRAY)
        y += 42
    y += gap + 30

    # 가격: '1개' 라벨 + 큰 숫자(빨간 원) + 묶음 총액
    lab = parts["label"]
    lab_w = d.textlength(lab, font=lf) + 70 if lab else 0
    num_w = pb[2] - pb[0]
    x = (W - lab_w - num_w) / 2
    if lab:
        lb = d.textbbox((0, 0), lab, font=lf)
        d.text((x, y + price_h - (lb[3] - lb[1]) - lb[1]), lab, font=lf, fill=INK)
    nx = x + lab_w
    d.text((nx - pb[0], y - pb[1]), parts["big"], font=pf, fill=INK)
    _hand_circle(d, (nx - 34, y - 26, nx + num_w + 34, y + price_h + 26), seed)
    y += price_h + 40 + 20
    if parts["sub"]:
        d.text(((W - d.textlength(parts["sub"], font=bf)) / 2, y), parts["sub"], font=bf, fill=GRAY)

    # 하단 고지
    foot = f"가격은 바뀔 수 있어요 · {store.of(p)['program']} 광고"
    ff = _font("Medium", 28)
    d.line((70, H - 120, W - 70, H - 120), fill=(220, 214, 204), width=2)
    d.text(((W - d.textlength(foot, font=ff)) / 2, H - 92), foot, font=ff, fill=GRAY)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "JPEG", quality=88, optimize=True)
    return out_path
