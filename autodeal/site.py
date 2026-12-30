"""특가 모음 웹사이트(GitHub Pages)를 정적 HTML로 생성. 스레드 프로필 링크로 걸어두는 용도."""
import html
import json
from datetime import datetime, timedelta, timezone

from . import compliance, config, store
from .deal3 import price_age, price_parts, checked_date
from .writer import short_name

KST = timezone(timedelta(hours=9))

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,"Pretendard","Apple SD Gothic Neo","Noto Sans KR",sans-serif;
background:#f6f5f2;color:#1d1d1f;line-height:1.5}
header{max-width:560px;margin:0 auto;padding:28px 18px 8px}
h1{font-size:22px;letter-spacing:-.02em}
.meta{font-size:13px;color:#6b6b6b;margin-top:4px}
.notice{max-width:560px;margin:12px auto 0;padding:10px 18px;font-size:12px;color:#6b6b6b}
main{max-width:560px;margin:0 auto;padding:8px 12px 48px;display:grid;gap:10px}
.card{display:flex;gap:12px;background:#fff;border-radius:14px;padding:12px;text-decoration:none;color:inherit;
box-shadow:0 1px 2px rgba(0,0,0,.05)}
.card img{width:92px;height:92px;object-fit:cover;border-radius:10px;background:#eee;flex:none}
.name{font-size:14px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.price{font-size:18px;font-weight:700;margin-top:4px}
.orig{font-size:12px;color:#9a9a9a;text-decoration:line-through;margin-left:6px;font-weight:400}
.tags{font-size:11px;color:#0a7a50;margin-top:4px}
.when{font-size:11px;color:#9a9a9a;margin-top:2px}
.unit{font-size:13px;color:#e22d28;font-weight:700;margin-top:2px}
.go{display:inline-block;margin-top:6px;font-size:12px;font-weight:700;color:#fff;background:#1c1c1e;
border-radius:999px;padding:4px 10px}
.ask{font-size:15px;font-weight:700;margin-top:6px;color:#555}
.noimg{width:92px;height:92px;border-radius:10px;background:#efe9df;flex:none;display:flex;align-items:center;
justify-content:center;font-size:12px;color:#8a8278;text-align:center;padding:6px}
"""


def _image(p: dict, output_dir) -> str | None:
    """시트 이미지 주소가 있으면 그대로, 없으면 파트너스 배너에서 상품 사진만 잘라 img/에 저장."""
    if p.get("image"):
        return p["image"]
    if not p.get("banner") or output_dir is None:
        return None
    import hashlib
    try:
        from . import card
    except ImportError:
        return None
    name = hashlib.sha256(p["banner"].encode()).hexdigest()[:12] + ".jpg"
    path = output_dir / "img" / name
    if not path.exists():
        try:
            photo = card.product_photo(p)
        except Exception as e:  # 사진 하나 때문에 사이트 전체가 멈추지 않게
            print(f"[warn] 사이트 사진 생략: {e}")
            return None
        if photo is None:
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        photo.thumbnail((360, 360))
        photo.save(path, quality=85)
    return f"img/{name}"


def build(history: list[dict], *, sheet_catalog: bool = False, output_dir=None):
    seen, items = set(), []
    for h in reversed([h for h in history if h.get("with_link")]):  # 재활용 글은 최신 1건만
        pid = (h.get("product") or {}).get("id")
        if pid in seen:
            continue
        seen.add(pid)
        items.append(h)
    items = items[:config.SITE_MAX_ITEMS]
    # 스레드와 같은 순서: 2만 원 이상 먼저, 그다음 비싼 순(같으면 최신 순)
    items.sort(key=lambda h: ((h.get("product") or {}).get("price") or 0) < config.PRIORITY_PRICE)
    output_dir = output_dir or config.SITE_DIR
    cards, data = [], []
    for h in items:
        p = h["product"]
        orig = (f'<span class="orig">{compliance.won(p["original_price"])}</span>'
                if p.get("original_price") and p["original_price"] > p["price"] else "")
        tags = " · ".join(t for t, ok in (("로켓배송", p.get("rocket")),
                                          ("무료배송", p.get("free_shipping"))) if ok)
        parts = price_parts(p)
        src = _image(p, output_dir)
        image = (f'<img src="{html.escape(src)}" alt="" loading="lazy">' if src
                 else f'<div class="noimg">{html.escape(" ".join(short_name(p["name"]).split()[:2]))}</div>')
        age, cd = price_age(p), checked_date(p)
        data.append({"name": p["name"], "url": p["url"], "image": src, "price": p["price"],
                     "original_price": p.get("original_price"), "unit_label": parts["label"],
                     "unit_big": parts["big"] if parts["label"] else "", "checked": p.get("checked"),
                     "rocket": bool(p.get("rocket")), "store": store.of(p)["name"]})
        if age is not None and 0 <= age <= config.SITE_PRICE_DAYS:  # 최근에 확인한 가격만 숫자로 보여 준다
            unit = (f'<div class="unit">{parts["label"]}에 {parts["big"]}꼴</div>' if parts["label"] else "")
            price = (f'<div class="price">{compliance.won(p["price"])}{orig}</div>{unit}'
                     f'<div class="tags">{tags}</div>'
                     f'<div class="when">{cd.month}/{cd.day} 확인 가격 · 변동될 수 있음</div>')
            go = f"{store.of(p)['name']}에서 보기"
        else:  # 확인 날짜가 없거나 오래된 가격은 지금 가격처럼 보이지 않게 숨긴다
            price = f'<div class="ask">가격은 {store.of(p)["name"]}에서 확인해 주세요</div><div class="tags">{tags}</div>'
            go = f"{store.of(p)['name']}에서 가격 보기"
        cards.append(
            f'<a class="card" href="{html.escape(p["url"])}" target="_blank" rel="sponsored noopener">'
            f'{image}'
            f'<div><div class="name">{html.escape(p["name"])}</div>{price}'
            f'<span class="go">{go}</span>'
            f"</div></a>"
        )
    now = datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    page = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(config.SITE_TITLE)}</title><style>{CSS}</style></head>
<body><header><h1>{html.escape(config.SITE_TITLE)}</h1>
<div class="meta">스레드에서 소개한 특가를 모아 둔 곳이에요 · 마지막 업데이트 {now}</div></header>
<p class="notice">{html.escape(config.SITE_DISCLOSURE)}</p>
<main>{''.join(cards) or '<p>아직 등록된 특가가 없습니다.</p>'}</main></body></html>"""
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "index.html").write_text(page, encoding="utf-8")
    # 실시간 사이트(Vercel 등)용: 상품 데이터 + 데이터를 불러와 그리는 고정 화면. 화면은 거의 바뀌지 않아 재배포가 필요 없다
    (output_dir / "deals.json").write_text(json.dumps({"updated": now, "items": data}, ensure_ascii=False),
                                           encoding="utf-8")
    (output_dir / "shell").mkdir(exist_ok=True)
    (output_dir / "shell" / "index.html").write_text(shell_page(), encoding="utf-8")


DATA_BASE = "https://raw.githubusercontent.com/linkm0615/autodealcoupang/site-data/"


def shell_page() -> str:
    """deals.json을 불러와 그리는 고정 화면. 가격 숫자는 확인 뒤 SITE_PRICE_DAYS일까지만 보여 준다(브라우저에서 계산)."""
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(config.SITE_TITLE)}</title><style>{CSS}</style></head>
<body><header><h1>{html.escape(config.SITE_TITLE)}</h1>
<div class="meta" id="meta">스레드에서 소개한 특가를 모아 둔 곳이에요</div></header>
<p class="notice">{html.escape(config.SITE_DISCLOSURE)}</p>
<main id="list"><p>불러오는 중…</p></main>
<script>
const BASE = {json.dumps(DATA_BASE)}, DAYS = {config.SITE_PRICE_DAYS};
const won = n => n.toLocaleString("ko-KR") + "원";
const esc = t => String(t ?? "").replace(/[&<>"']/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));
const todayKst = () => new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
const ageDays = d => d ? Math.round((Date.parse(todayKst()) - Date.parse(d)) / 864e5) : null;
fetch(BASE + "deals.json?t=" + Math.floor(Date.now() / 300e3)).then(r => r.json()).then(j => {{
  document.getElementById("meta").textContent = "스레드에서 소개한 특가를 모아 둔 곳이에요 · 마지막 업데이트 " + j.updated;
  const html = j.items.map(p => {{
    const img = p.image ? `<img src="${{esc(p.image.startsWith("http") ? p.image : BASE + p.image)}}" alt="" loading="lazy">`
      : `<div class="noimg">${{esc(p.name.split(/[ ,]+/).slice(0, 2).join(" "))}}</div>`;
    const tags = p.rocket ? "로켓배송" : "";
    const a = ageDays(p.checked);
    const st = esc(p.store || "쿠팡");
    let body, go;
    if (a !== null && a >= 0 && a <= DAYS) {{
      const [, m, d] = p.checked.split("-").map(Number);
      const orig = p.original_price && p.original_price > p.price ? `<span class="orig">${{won(p.original_price)}}</span>` : "";
      const unit = p.unit_label ? `<div class="unit">${{esc(p.unit_label)}}에 ${{esc(p.unit_big)}}꼴</div>` : "";
      body = `<div class="price">${{won(p.price)}}${{orig}}</div>${{unit}}<div class="tags">${{tags}}</div>` +
             `<div class="when">${{m}}/${{d}} 확인 가격 · 변동될 수 있음</div>`;
      go = `${{st}}에서 보기`;
    }} else {{
      body = `<div class="ask">가격은 ${{st}}에서 확인해 주세요</div><div class="tags">${{tags}}</div>`;
      go = `${{st}}에서 가격 보기`;
    }}
    return `<a class="card" href="${{esc(p.url)}}" target="_blank" rel="sponsored noopener">${{img}}` +
           `<div><div class="name">${{esc(p.name)}}</div>${{body}}<span class="go">${{go}}</span></div></a>`;
  }}).join("");
  document.getElementById("list").innerHTML = html || "<p>아직 등록된 특가가 없습니다.</p>";
}}).catch(() => {{ document.getElementById("list").innerHTML = "<p>잠시 후 다시 열어 주세요.</p>"; }});
</script></body></html>"""
