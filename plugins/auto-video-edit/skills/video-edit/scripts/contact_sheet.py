"""auto-video-edit: review files for a finished video — contact sheet (1 frame/second),
3 key frames and measured loudness.

Usage:
  python contact_sheet.py --video "<mp4>" --out "<folder>"
"""
from __future__ import annotations

import argparse
import math
import re
from pathlib import Path

from common import media_info, need, out_json, run


def make_review(video: Path, out_dir: Path) -> dict:
    need("ffmpeg")
    out_dir.mkdir(parents=True, exist_ok=True)
    info = media_info(video)
    dur = info.get("duration") or 0
    w, h = info.get("width", 1080), info.get("height", 1920)
    vertical = h >= w
    cols, tw = (6, 180) if vertical else (4, 320)
    n = max(1, math.ceil(dur))
    rows = math.ceil(n / cols)
    sheet = out_dir / "contact_sheet.jpg"
    run(["ffmpeg", "-hide_banner", "-y", "-i", str(video), "-vf",
         f"fps=1,scale={tw}:-2,tile={cols}x{rows}:padding=4:margin=4:color=white",
         "-frames:v", "1", "-q:v", "3", str(sheet)])
    frames = []
    for frac in (0.15, 0.5, 0.85):
        t = round(dur * frac, 2)
        f = out_dir / f"frame_{t:05.2f}s.jpg"
        run(["ffmpeg", "-hide_banner", "-y", "-ss", str(t), "-i", str(video), "-frames:v", "1", "-q:v", "2", str(f)])
        frames.append(str(f))
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-af", "ebur128=peak=true", "-f", "null", "-"])
    summary = r.stderr[r.stderr.rfind("Summary:"):] if "Summary:" in r.stderr else r.stderr
    li = re.search(r"I:\s*(-?[\d.]+|-inf)\s*LUFS", summary)
    pk = re.search(r"Peak:\s*(-?[\d.]+|-inf)\s*dBFS", summary)
    return {
        "video": str(video),
        "duration": dur,
        "size": f"{w}x{h}",
        "fps": info.get("fps"),
        "contact_sheet": str(sheet),
        "contact_sheet_note": f"1초에 1장, 왼쪽→오른쪽·위→아래 순서 ({n}장)",
        "frames": frames,
        "loudness_lufs": li.group(1) if li else None,
        "true_peak_dbfs": pk.group(1) if pk else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out_json({"ok": True, **make_review(Path(a.video), Path(a.out))})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
