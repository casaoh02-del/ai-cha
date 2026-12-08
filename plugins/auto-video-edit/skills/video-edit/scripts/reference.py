"""auto-video-edit: analyse reference videos — cut tempo, colour, loudness, contact sheet, caption-check frames.

Usage:
  python reference.py scan   --project "<dir>"                 # every video in the 레퍼런스 folder (cached)
  python reference.py add    --project "<dir>" --file "<video>" # a video anywhere (read only, not copied)
  python reference.py add    --project "<dir>" --url "<link>"   # YouTube etc. via yt-dlp; the download is deleted after analysis
  python reference.py list   --project "<dir>"
  python reference.py remove --project "<dir>" --name "<name>"

Writes 작업기록/reference.json ({references: [...], summary: {...}}) and per reference
작업기록/레퍼런스분석/<name>/ (contact_sheet.jpg, caption_frames.jpg, still.jpg).
Caption look (font feel, position, box/outline, colours) is judged by Claude from caption_frames.jpg;
the content of a link (what happens, hook, structure) is analysed with the watch plugin.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path

from color import describe, grab_frames, lab_stats, merge_stats
from common import VIDEO_EXT, Project, fail, media_info, need, out_json, run, safe_file


def aspect_label(w: int, h: int) -> str:
    if not w or not h:
        return "?"
    r = w / h
    for name, val in (("9:16", 9 / 16), ("4:5", 0.8), ("1:1", 1.0), ("16:9", 16 / 9)):
        if abs(r - val) < 0.04:
            return name
    return f"{w}x{h}"


def tempo_word(avg: float) -> str:
    if avg < 1.2:
        return "매우 빠름"
    if avg < 2.5:
        return "빠름"
    if avg < 4.5:
        return "보통"
    return "느림(긴 호흡)"


def detect_cuts(path: Path, threshold: float) -> list[float]:
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-an", "-vf",
             f"scale=320:-2,select='gt(scene,{threshold})',showinfo", "-f", "null", "-"])
    times = [float(t) for t in re.findall(r"pts_time:([\d.]+)", r.stderr)]
    out = []
    for t in times:  # merge flashes / double detections closer than 0.25 s
        if not out or t - out[-1] >= 0.25:
            out.append(round(t, 2))
    return out


def loudness(path: Path) -> tuple[str | None, str | None]:
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"])
    s = r.stderr[r.stderr.rfind("Summary:"):] if "Summary:" in r.stderr else r.stderr
    li = re.search(r"I:\s*(-?[\d.]+|-inf)\s*LUFS", s)
    pk = re.search(r"Peak:\s*(-?[\d.]+|-inf)\s*dBFS", s)
    return (li.group(1) if li else None), (pk.group(1) if pk else None)


def sheets(path: Path, out_dir: Path, dur: float, w: int, h: int) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    vertical = h >= w
    n = int(min(36, max(6, math.ceil(dur))))
    cols, tw = (6, 180) if vertical else (4, 320)
    rows = math.ceil(n / cols)
    sheet = out_dir / "contact_sheet.jpg"
    run(["ffmpeg", "-hide_banner", "-y", "-i", str(path), "-vf",
         f"fps={n / max(0.5, dur):.5f},scale={tw}:-2,tile={cols}x{rows}:padding=4:margin=4:color=white",
         "-frames:v", "1", "-q:v", "3", str(sheet)])
    # 6 bigger frames to read caption style (font feel, position, outline/box, colours)
    cap = out_dir / "caption_frames.jpg"
    th = 640 if vertical else 360
    run(["ffmpeg", "-hide_banner", "-y", "-i", str(path), "-vf",
         f"fps={6 / max(0.5, dur):.5f},scale=-2:{th},tile=3x2:padding=6:margin=6:color=white",
         "-frames:v", "1", "-q:v", "3", str(cap)])
    still = out_dir / "still.jpg"
    run(["ffmpeg", "-hide_banner", "-y", "-ss", f"{dur * 0.4:.2f}", "-i", str(path), "-frames:v", "1",
         "-vf", "scale=-2:720", "-q:v", "2", str(still)])
    return {"contact_sheet": str(sheet), "contact_sheet_note": f"{n}장을 고르게, 왼쪽→오른쪽·위→아래",
            "caption_frames": str(cap), "still": str(still)}


def analyse(proj: Project, path: Path, name: str, source: str, threshold: float, url: str | None = None) -> dict:
    need("ffmpeg")
    info = media_info(path)
    if not info.get("ok"):
        fail(f"영상으로 읽을 수 없습니다: {path.name}")
    dur = info["duration"] or 0.1
    w, h = info.get("width", 0), info.get("height", 0)
    cuts = detect_cuts(path, threshold)
    shots = len(cuts) + 1
    avg = round(dur / shots, 2)
    col = lab_stats(grab_frames(path, 0, dur, int(min(40, max(10, dur)))))
    li, pk = loudness(path) if info.get("has_audio") else (None, None)
    out_dir = proj.work / "레퍼런스분석" / safe_file(name)[:60]
    entry = {
        "name": name, "source": source, "url": url,
        "file": str(path) if source != "link" else None,
        "file_size": path.stat().st_size, "file_mtime": path.stat().st_mtime,
        "duration": round(dur, 2), "size": f"{w}x{h}", "aspect": aspect_label(w, h), "fps": info.get("fps"),
        "has_audio": info.get("has_audio"), "loudness_lufs": li, "true_peak_dbfs": pk,
        "cuts": {"count": len(cuts), "shots": shots, "avg_shot_seconds": avg,
                 "cuts_per_10s": round(len(cuts) / dur * 10, 1), "tempo": tempo_word(avg), "times": cuts[:80]},
        "color": col, "color_words": describe(col),
        **sheets(path, out_dir, dur, w, h),
        "style_notes": None,  # Claude fills this after looking at caption_frames / the watch analysis
    }
    return entry


def load(proj: Project) -> dict:
    p = proj.work / "reference.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"references": []}


def summarize(data: dict) -> dict:
    refs = data.get("references", [])
    if not refs:
        return {}
    tot = sum(r["duration"] for r in refs)
    shots = sum(r["cuts"]["shots"] for r in refs)
    avg = round(tot / max(1, shots), 2)
    aspects = {}
    for r in refs:
        aspects[r["aspect"]] = aspects.get(r["aspect"], 0) + r["duration"]
    col = merge_stats([r.get("color") for r in refs])
    return {"count": len(refs), "avg_shot_seconds": avg, "tempo": tempo_word(avg),
            "aspect": max(aspects, key=aspects.get), "color": col, "color_words": describe(col),
            "suggest": {"transition": "cut" if avg < 3.0 else "crossfade",
                        "clip_seconds": avg, "aspect": max(aspects, key=aspects.get)}}


def save(proj: Project, data: dict) -> dict:
    data["summary"] = summarize(data)
    (proj.work / "reference.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def brief(r: dict) -> dict:
    return {"name": r["name"], "source": r["source"], "seconds": r["duration"], "aspect": r["aspect"],
            "shots": r["cuts"]["shots"], "avg_shot_seconds": r["cuts"]["avg_shot_seconds"], "tempo": r["cuts"]["tempo"],
            "color": r["color_words"], "loudness_lufs": r["loudness_lufs"],
            "contact_sheet": r["contact_sheet"], "caption_frames": r["caption_frames"]}


def cmd_scan(a) -> int:
    proj = Project(a.project)
    data = load(proj)
    vids = sorted([p for p in proj.ref.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXT]) if proj.ref.exists() else []
    known = {r.get("file"): r for r in data["references"] if r.get("file")}
    new = []
    for p in vids:
        old = known.get(str(p))
        if old and old.get("file_size") == p.stat().st_size and old.get("file_mtime") == p.stat().st_mtime:
            continue
        data["references"] = [r for r in data["references"] if r.get("file") != str(p)]
        e = analyse(proj, p, p.stem, "folder", a.threshold)
        data["references"].append(e)
        new.append(e["name"])
    # forget folder references whose file was removed
    data["references"] = [r for r in data["references"] if r["source"] != "folder" or Path(r["file"]).exists()]
    save(proj, data)
    out_json({"ok": True, "folder": str(proj.ref), "videos_in_folder": len(vids), "analysed_now": new,
              "references": [brief(r) for r in data["references"]], "summary": data["summary"],
              "next": "contact_sheet·caption_frames를 직접 보고 자막·전환·색 특징을 정리한 뒤 '레퍼런스가 더 있나요?'라고 묻는다"})
    return 0


def download(proj: Project, url: str) -> tuple[Path, str]:
    need("yt-dlp")
    tmp = proj.work / "_ref_tmp"
    shutil.rmtree(tmp, ignore_errors=True)  # leftovers from an earlier failed run
    tmp.mkdir()
    # Windows prints in the system code page (cp949) unless told otherwise -> Korean paths/titles break
    cmd = ["yt-dlp", "--encoding", "utf-8", "--no-playlist", "--no-simulate", "-f", "bv*[height<=720]+ba/b[height<=720]/b",
           "--merge-output-format", "mp4", "-o", str(tmp / "%(id)s.%(ext)s"),
           "--print", "title", "--print", "after_move:filepath", url]
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    lines = [ln for ln in (r.stdout or "").splitlines() if ln.strip()]
    got = [p for p in tmp.iterdir() if p.suffix.lower() in VIDEO_EXT]
    if r.returncode == 0 and got and (len(lines) < 2 or not Path(lines[-1]).exists()):
        lines = [lines[0] if lines else got[0].stem, str(max(got, key=lambda p: p.stat().st_mtime))]
    if r.returncode != 0 or len(lines) < 2 or not Path(lines[-1]).exists():
        tail = "\n".join(((r.stderr or "") + (r.stdout or "")).strip().splitlines()[-8:])
        shutil.rmtree(tmp, ignore_errors=True)
        hint = ("인스타그램은 로그인 없이 막히는 경우가 많습니다. 화면 녹화 파일을 주시면 그 파일로 분석합니다."
                if "instagram" in url.lower() else "링크가 비공개이거나 지역 제한일 수 있습니다. 영상 파일을 주셔도 됩니다.")
        fail("링크 영상을 내려받지 못했습니다. " + hint, stderr_tail=tail)
    return Path(lines[-1]), lines[0]


def cmd_add(a) -> int:
    proj = Project(a.project)
    data = load(proj)
    if a.file:
        p = Path(a.file)
        if not p.exists():
            fail(f"파일이 없습니다: {a.file}")
        data["references"] = [r for r in data["references"] if r.get("file") != str(p)]
        e = analyse(proj, p, a.name or p.stem, "file", a.threshold)
    elif a.url:
        data["references"] = [r for r in data["references"] if r.get("url") != a.url]
        p, title = download(proj, a.url)
        try:
            e = analyse(proj, p, a.name or title, "link", a.threshold, url=a.url)
        finally:
            p.unlink(missing_ok=True)  # analysis copies are not kept
            shutil.rmtree(proj.work / "_ref_tmp", ignore_errors=True)
    else:
        fail("--file 또는 --url 중 하나가 필요합니다.")
    data["references"].append(e)
    save(proj, data)
    out_json({"ok": True, "added": brief(e), "references": len(data["references"]), "summary": data["summary"],
              "note": "링크 영상 파일은 분석 뒤 지웠습니다(콘택트시트·장면 사진만 남김)." if a.url else None})
    return 0


def cmd_list(a) -> int:
    proj = Project(a.project)
    data = load(proj)
    out_json({"ok": True, "references": [brief(r) | {"style_notes": r.get("style_notes")} for r in data["references"]],
              "summary": data.get("summary")})
    return 0


def cmd_remove(a) -> int:
    proj = Project(a.project)
    data = load(proj)
    before = len(data["references"])
    data["references"] = [r for r in data["references"] if r["name"] != a.name]
    save(proj, data)
    out_json({"ok": True, "removed": before - len(data["references"])})
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("scan", "add", "list", "remove"):
        p = sub.add_parser(name)
        p.add_argument("--project", required=True)
        if name in ("scan", "add"):
            p.add_argument("--threshold", type=float, default=0.3, help="컷 감지 민감도(낮을수록 많이 잡음)")
        if name == "add":
            p.add_argument("--file")
            p.add_argument("--url")
            p.add_argument("--name")
        if name == "remove":
            p.add_argument("--name", required=True)
    a = ap.parse_args()
    return {"scan": cmd_scan, "add": cmd_add, "list": cmd_list, "remove": cmd_remove}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
