"""릴스 v3 시험판: '1개 ○원도 안 되는 쿠팡 생필품 3가지' 리스트형 (약 20초).

잘된 릴스 공통점(지침 .claude/skills/reels-deal-video, 12/30 쇼츠 검색 비교)을 무료로 할 수 있는 만큼 반영한다.
- 첫 화면: 숫자로 놀라게 하는 자막 + 상품 사진이 튀어나옴
- 3개 리스트, 박자(120BPM, 0.5초)에 맞춘 컷 전환, 사진 펀치 줌·슬라이드, 가격 롤업
- 직접 합성한 비트(저작권 없음)
- 끝 장면은 3개를 모아 보여 주고 첫 화면 색으로 이어져 반복 재생
실사 동작 클립(AI 이미지→영상)은 비용이 들어 이번 시험판에는 없다.
"""
import math
import random
import subprocess
import tempfile
import wave
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

from . import card, compliance
from .card import RED, _font
from .deal3 import checked_date, price_parts

W, H, FPS = 1080, 1920, 30
BEAT = 0.5  # 120 BPM
YELLOW, BLACK, WHITE, CREAM = (255, 210, 63), (18, 18, 20), (255, 255, 255), (247, 243, 236)
PALETTE = [(255, 236, 214), (222, 239, 255), (232, 246, 222)]  # 상품별 배경
SR = 44100


# ---------- 그리기 도구 ----------
def ease_back(t):
    t = min(max(t, 0.0), 1.0)
    return 1 + 2.70158 * (t - 1) ** 3 + 1.70158 * (t - 1) ** 2


def ease_out(t):
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def text(d, xy, s, size, fill, weight="ExtraBold", stroke=0, stroke_fill=BLACK, scale=1.0, anchor="mm"):
    d.text(xy, s, font=_font(weight, max(8, int(size * scale))), fill=fill, anchor=anchor,
           stroke_width=stroke, stroke_fill=stroke_fill)


def fit(s, size, max_w, weight="ExtraBold"):
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    while size > 30 and d.textlength(s, font=_font(weight, size)) > max_w:
        size -= 4
    return size


def photo_box(img, photo, cx, cy, side, scale=1.0, rot=0.0, shadow=True):
    side = max(10, int(side * scale))
    ph = photo.copy()
    ph.thumbnail((side, side), Image.LANCZOS)
    pad = int(side * 0.06)
    box = Image.new("RGBA", (ph.width + pad * 2, ph.height + pad * 2), (255, 255, 255, 255))
    box.paste(ph, (pad, pad))
    mask = Image.new("L", box.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, *box.size), radius=int(side * 0.08), fill=255)
    box.putalpha(mask)
    if rot:
        box = box.rotate(rot, resample=Image.BICUBIC, expand=True)
    x, y = int(cx - box.width / 2), int(cy - box.height / 2)
    if shadow:
        sh = Image.new("RGBA", box.size, (0, 0, 0, 0))
        sh.putalpha(box.getchannel("A").point(lambda a: a * 0.18))
        img.paste((0, 0, 0), (x + 14, y + 22), sh)
    img.paste(box, (x, y), box)


def circle(d, box, frac, width=12):
    x0, y0, x1, y1 = box
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    n = max(2, int(80 * frac))
    pts = [(cx + rx * (1 + 0.04 * math.sin(3 * a)) * math.cos(a), cy + ry * (1 + 0.04 * math.sin(3 * a)) * math.sin(a))
           for a in (2.4 + 2 * math.pi * 1.1 * i / 80 for i in range(n + 1))]
    d.line(pts, fill=RED, width=width, joint="curve")


def ad_label(d, dark=False):
    d.text((W // 2, 96), "광고 · 쿠팡 파트너스", font=_font("Bold", 32),
           fill=(70, 60, 20) if not dark else (180, 180, 180), anchor="mm")


# ---------- 장면 ----------
class Reel:
    def __init__(self, items: list[dict], hook: str, now: datetime):
        self.items = items  # [{p, call, photo, parts}]
        self.hook = hook
        self.now = now
        # (장면 함수, 박자 수)
        self.timeline = [(self.s_hook, 4)]  # 제목 장면은 훅과 겹쳐 뺐다
        for i in range(len(items)):
            self.timeline += [(lambda t, i=i: self.s_item_in(i, t), 3), (lambda t, i=i: self.s_item_price(i, t), 3),
                              (lambda t, i=i: self.s_item_total(i, t), 2)]
        self.timeline += [(self.s_end, 6)]

    @property
    def duration(self):
        return sum(b for _, b in self.timeline) * BEAT

    def cut_times(self):
        out, at = [], 0.0
        for _, b in self.timeline:
            out.append(at)
            at += b * BEAT
        return out

    def s_hook(self, t):
        img = Image.new("RGB", (W, H), YELLOW)
        d = ImageDraw.Draw(img)
        ad_label(d)
        lines = self.hook.split("\n")
        for k, line in enumerate(lines):
            sc = 1.3 - 0.3 * ease_back((t - 0.08 * k) / 0.22)
            text(d, (W // 2, 260 + k * 170), line, fit(line, 150, W - 100), BLACK, scale=sc)
        # 3개 사진이 박자마다 하나씩 튀어나옴
        for k, it in enumerate(self.items):
            st = k * BEAT * 0.5 + 0.2
            if t >= st:
                cx = [250, 540, 830][k]
                photo_box(img, it["photo"], cx, [1050, 1350, 1050][k], 470, scale=ease_back((t - st) / 0.25),
                          rot=[-7, 4, -3][k])
        return img

    def s_title(self, t):
        img = Image.new("RGB", (W, H), BLACK)
        d = ImageDraw.Draw(img)
        ad_label(d, dark=True)
        text(d, (W // 2, 560), "오늘 찾은", 110, WHITE, scale=0.9 + 0.1 * ease_back(t / 0.2))
        text(d, (W // 2, 720), "생활비 아끼는", 130, YELLOW, scale=0.9 + 0.1 * ease_back((t - 0.1) / 0.2))
        text(d, (W // 2, 890), "쿠팡템 3가지", 150, WHITE, scale=0.9 + 0.1 * ease_back((t - 0.2) / 0.2))
        # 박자마다 숫자 1·2·3 깜빡
        n = min(3, int(t / BEAT) + 1)
        for k in range(n):
            x = W // 2 + (k - 1) * 200
            d.ellipse((x - 70, 1180 - 70, x + 70, 1180 + 70), fill=YELLOW)
            text(d, (x, 1180), str(k + 1), 100, BLACK)
        return img

    def _bg(self, i):
        return Image.new("RGB", (W, H), PALETTE[i % len(PALETTE)])

    def s_item_in(self, i, t):
        it = self.items[i]
        img = self._bg(i)
        d = ImageDraw.Draw(img)
        # 번호 배지 + 이름(위쪽 1/3)
        d.ellipse((W // 2 - 80, 150, W // 2 + 80, 310), fill=BLACK)
        text(d, (W // 2, 230), str(i + 1), 110, YELLOW)
        name = it["call"]
        text(d, (W // 2, 430), name, fit(name, 120, W - 120), BLACK, scale=0.85 + 0.15 * ease_back(t / 0.25))
        if it["parts"]["sub"]:
            text(d, (W // 2, 560), it["parts"]["sub"], 64, (110, 100, 90), weight="Bold")
        # 사진: 오른쪽에서 미끄러져 들어와 살짝 줌
        x = W // 2 + (1 - ease_out(t / 0.3)) * W
        photo_box(img, it["photo"], x, 1130, 720, scale=1 + 0.04 * t / 1.5)
        return img

    def s_item_price(self, i, t):
        it = self.items[i]
        img = self._bg(i)
        d = ImageDraw.Draw(img)
        parts = it["parts"]
        target = parts.get("unit_price") or it["p"]["price"]
        roll = min(1.0, t / 0.5)
        label = (parts["label"] + "에") if parts["label"] else "가격"
        text(d, (W // 2, 270), label, 110, BLACK)
        s = compliance.won(int(target * (1 - (1 - roll) ** 3)))
        size = fit(compliance.won(target), 260, W - 200)
        punch = 1 + 0.12 * (1 - ease_out((t - 0.5) / 0.2)) if t >= 0.5 else 1
        text(d, (W // 2, 520), s, size, RED if roll >= 1 else BLACK, scale=punch)
        if roll >= 1:
            tw = d.textlength(compliance.won(target), font=_font("ExtraBold", size))
            circle(d, (W / 2 - tw / 2 - 50, 520 - size * 0.62, W / 2 + tw / 2 + 50, 520 + size * 0.62),
                   min(1.0, (t - 0.5) / 0.35))
        photo_box(img, it["photo"], W // 2, 1180, 560, scale=1.02 - 0.02 * t / 1.5)
        return img

    def s_item_total(self, i, t):
        it = self.items[i]
        img = self._bg(i)
        d = ImageDraw.Draw(img)
        total = compliance.won(it["p"]["price"])
        qty = f"{it['parts']['qty']}{it['parts']['label'][1:]}" if it["parts"]["label"] else ""
        text(d, (W // 2, 300), f"{qty} 한 번에" if qty else "총", 90, (110, 100, 90), weight="Bold")
        text(d, (W // 2, 460), total, 170, BLACK, scale=0.9 + 0.1 * ease_back(t / 0.2))
        photo_box(img, it["photo"], W // 2, 1150, 640, scale=1.0 + 0.08 * ease_out(t / 1.0))
        cd = checked_date(it["p"])
        if cd:
            d.text((W // 2, 1650), f"{cd.month}/{cd.day} 확인 가격 · 바뀔 수 있어요", font=_font("Medium", 34),
                   fill=(120, 110, 100), anchor="mm")
        return img

    def s_end(self, t):
        img = Image.new("RGB", (W, H), YELLOW)  # 첫 화면과 같은 색 → 반복 재생이 자연스럽게
        d = ImageDraw.Draw(img)
        text(d, (W // 2, 300), "3개 다", 120, BLACK, scale=0.9 + 0.1 * ease_back(t / 0.2))
        text(d, (W // 2, 460), "프로필 링크에", 120, BLACK, scale=0.9 + 0.1 * ease_back((t - 0.1) / 0.2))
        bounce = abs(math.sin(t * math.pi / BEAT)) * 16
        pill = "모아뒀어요 🔗".replace(" 🔗", "")
        fb = _font("ExtraBold", 96)
        bw = d.textlength(pill, font=fb) + 100
        d.rounded_rectangle(((W - bw) / 2, 560 - bounce, (W + bw) / 2, 700 - bounce), radius=70, fill=BLACK)
        d.text((W // 2, 630 - bounce), pill, font=fb, fill=YELLOW, anchor="mm")
        for k, it in enumerate(self.items):
            cx, cy = [190, 540, 890][k], 1080
            photo_box(img, it["photo"], cx, cy, 300, scale=ease_back((t - 0.15 * k) / 0.3), rot=[-4, 0, 4][k])
            if t > 0.15 * k + 0.3:
                lab = (it["parts"]["label"] + " " if it["parts"]["label"] else "") + \
                    compliance.won(it["parts"].get("unit_price") or it["p"]["price"])
                text(d, (cx, cy + 240), lab, 54, RED, stroke=6, stroke_fill=WHITE)
        return img


# ---------- 음악(직접 합성, 저작권 없음) ----------
def beat_track(path: Path, seconds: float, cuts: list[float]):
    n = int(seconds * SR)
    buf = [0.0] * n
    rnd = random.Random(3)

    def add(start, samples):
        s = int(start * SR)
        for k, v in enumerate(samples):
            if s + k < n:
                buf[s + k] += v

    kick = [math.sin(2 * math.pi * (55 + 90 * math.exp(-k / 900)) * k / SR) * math.exp(-k / 5000) * 0.9
            for k in range(int(0.35 * SR))]
    snare = [(rnd.uniform(-1, 1) * 0.5 + 0.3 * math.sin(2 * math.pi * 190 * k / SR)) * math.exp(-k / 2200) * 0.55
             for k in range(int(0.2 * SR))]
    hat = [rnd.uniform(-1, 1) * math.exp(-k / 350) * 0.18 for k in range(int(0.05 * SR))]
    pop = [math.sin(2 * math.pi * 880 * k / SR) * math.exp(-k / 900) * 0.35 for k in range(int(0.08 * SR))]
    chords = [(261.6, 329.6, 392.0), (220.0, 261.6, 329.6), (174.6, 220.0, 261.6), (196.0, 246.9, 293.7)]
    beats = int(seconds / BEAT)
    for b in range(beats):
        at = b * BEAT
        add(at, kick if b % 2 == 0 else snare)
        add(at + BEAT / 2, hat)
        if b % 4 == 0:  # 화음(마디마다 바뀜), 짧게 끊어 치는 패드
            c = chords[(b // 4) % 4]
            pad = [sum(math.sin(2 * math.pi * f * k / SR) for f in c) / 3 * 0.12 * min(1, k / 800) * math.exp(-k / 30000)
                   for k in range(int(BEAT * 4 * SR))]
            add(at, pad)
            bass = [math.sin(2 * math.pi * c[0] / 2 * k / SR) * 0.25 * math.exp(-k / 9000) for k in range(int(BEAT * SR))]
            add(at, bass)
            add(at + 2 * BEAT, bass)
    for c in cuts[1:]:
        add(c, pop)
    peak = max(1e-6, max(abs(v) for v in buf))
    with wave.open(str(path), "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(b"".join(int(max(-1, min(1, v / peak * 0.85)) * 32767).to_bytes(2, "little", signed=True)
                               for v in buf))


def render(products: list[tuple[dict, str]], hook: str, out: Path, now: datetime) -> Path:
    items = []
    for p, call in products:
        photo = card.product_photo(p)
        if photo is None:
            raise RuntimeError(f"사진 없음: {p['name']}")
        items.append({"p": p, "call": call, "photo": photo, "parts": price_parts(p)})
    reel = Reel(items, hook, now)
    tmp = Path(tempfile.mkdtemp())
    wav = tmp / "beat.wav"
    beat_track(wav, reel.duration, reel.cut_times())
    out.parent.mkdir(parents=True, exist_ok=True)
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav),
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-b:v", "6M",
                            "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out)],
                           stdin=subprocess.PIPE)
    for fn, beats in reel.timeline:
        for k in range(int(beats * BEAT * FPS)):
            enc.stdin.write(fn(k / FPS).tobytes())
    enc.stdin.close()
    if enc.wait():
        raise RuntimeError("인코딩 실패")
    return out
