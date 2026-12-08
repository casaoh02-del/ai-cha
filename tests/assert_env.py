#!/usr/bin/env python3
"""Check the check_env.sh JSON after install_linux.sh: everything installed, nothing missing."""
import json
import sys

j = json.load(open(sys.argv[1], encoding="utf-8"))
print(f"{'item':<13} {'ok':<6} version")
for k, v in j["items"].items():
    print(f"{k:<13} {str(v['ok']):<6} {v.get('version') or v.get('count') or ''}")
f = j["items"]["ffmpeg"]
fonts = j["items"]["fonts"]
problems = []
if j["missing"]:
    problems.append("missing after install: " + ", ".join(j["missing"]))
if not (f["libx264"] and f["subtitles_filter"] and f["lut3d_filter"]):
    problems.append("ffmpeg lacks libx264/subtitles/lut3d")
if not fonts["registered_with_fontconfig"]:
    problems.append("fonts not registered with fontconfig")
if "venv" not in (j["items"]["python"]["command"] or ""):
    problems.append("scripts would not run with the Whisper venv python")
summary = (f"{j['os']}; node {j['items']['node']['version']}, python {j['items']['python']['version']}, "
           f"whisper {j['items']['whisper']['version']}, hyperframes {j['items']['hyperframes']['version']}, "
           f"yt-dlp {j['items']['ytdlp']['version']}, fonts {fonts['count']}, sudo {j['sudo']}")
print(f"::notice title=environment after install::{summary}")
for p in problems:
    print(f"::error::{p}")
sys.exit(1 if problems else 0)
