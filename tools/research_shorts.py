"""분석용: 한국 쿠팡 특가·꿀템 쇼츠를 검색해 조회수 상위 영상을 1초 간격 장면 사진(콘택트시트)으로 만든다.
결과는 Actions 아티팩트로만 남기고 저장소에 올리지 않는다(남의 영상 재배포 금지)."""
import json, subprocess, sys
from pathlib import Path

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
QUERIES = ["쿠팡 특가 #shorts", "쿠팡 꿀템 추천 #shorts", "쿠팡 핫딜 가격 #shorts", "쿠팡 생필품 최저가 쇼츠",
           "쿠팡 파트너스 릴스", "다이소 쿠팡 가성비템 쇼츠", "쿠팡 살림템 #shorts", "쿠팡 자취템 #shorts"]
seen, items = set(), []
for q in QUERIES:
    r = subprocess.run(["yt-dlp", "--flat-playlist", "-J", f"ytsearch40:{q}"], capture_output=True, text=True)
    if r.returncode:
        print("[warn] 검색 실패", q, r.stderr[-300:]); continue
    for e in json.loads(r.stdout).get("entries", []):
        vid = e.get("id")
        if not vid or vid in seen or not e.get("duration") or e["duration"] > 60:
            continue
        seen.add(vid)
        items.append({"id": vid, "title": e.get("title"), "channel": e.get("channel"), "views": e.get("view_count") or 0,
                      "duration": e.get("duration"), "query": q})
items.sort(key=lambda x: -x["views"])
(OUT / "candidates.json").write_text(json.dumps(items, ensure_ascii=False, indent=1))
print(f"[info] 후보 {len(items)}개")
done = []
for it in items[:16]:
    d = OUT / it["id"]; d.mkdir(exist_ok=True)
    url = f"https://www.youtube.com/shorts/{it['id']}"
    r = subprocess.run(["yt-dlp", "-q", "-f", "bv*[height<=720]+ba/b[height<=720]/b", "--merge-output-format", "mp4",
                        "--write-auto-subs", "--write-subs", "--sub-langs", "ko.*", "--convert-subs", "srt",
                        "-o", str(d / "v.%(ext)s"), url], capture_output=True, text=True)
    mp4 = next(d.glob("v*.mp4"), None)
    if not mp4:
        print("[warn] 다운로드 실패", it["id"], r.stderr[-300:]); continue
    # 1초마다 한 장, 한 장 270px 폭, 6열 시트
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(mp4), "-vf",
                    "fps=1,scale=270:-2,drawtext=text='%{pts\\:hms}':x=6:y=6:fontsize=20:fontcolor=yellow:box=1:boxcolor=black@0.6,tile=6x5",
                    "-frames:v", "1", str(d / "sheet.jpg")])
    # 첫 3초는 0.25초 간격으로(훅 분석)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-t", "3", "-i", str(mp4), "-vf",
                    "fps=4,scale=270:-2,tile=6x2", "-frames:v", "1", str(d / "hook.jpg")])
    vol = subprocess.run(["ffmpeg", "-i", str(mp4), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    sc = subprocess.run(["ffmpeg", "-i", str(mp4), "-vf", "select='gt(scene,0.3)',showinfo", "-f", "null", "-"],
                        capture_output=True, text=True).stderr.count("pts_time")
    it["mean_volume"] = next((l.split(":")[-1].strip() for l in vol.splitlines() if "mean_volume" in l), None)
    it["cuts"] = sc
    srt = next(d.glob("*.srt"), None)
    it["subs"] = srt.read_text(errors="ignore")[:1500] if srt else None
    mp4.unlink()
    done.append(it)
(OUT / "analyzed.json").write_text(json.dumps(done, ensure_ascii=False, indent=1))
print(f"[info] 장면 시트 {len(done)}개")
