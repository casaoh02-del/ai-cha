#!/usr/bin/env python3
"""Linux smoke test for auto-video-edit (run by GitHub Actions after install_linux.sh).

Runs the plugin scripts the way the skill does, on generated test media, in a Korean-named folder:
clip compilation (captions, BGM, crossfade, title/ending cards), font fallback, caption and card previews,
reference analysis + colour match, and a talking-head video (silence cut, Whisper, word-pop captions).
Key numbers are printed as GitHub annotations (::notice) so they show on the run summary.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FAILS: list[str] = []


def notice(title: str, msg: str) -> None:
    print(f"::notice title={title}::{msg}", flush=True)


def error(msg: str) -> None:
    print(f"::error::{msg}", flush=True)
    FAILS.append(msg)


def check(cond: bool, msg: str) -> bool:
    if cond:
        print(f"  ok   {msg}", flush=True)
    else:
        error(msg)
    return cond


def sh(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stdout[-3000:], r.stderr[-3000:], sep="\n")
        error(f"command failed: {' '.join(cmd)[:300]} | {r.stderr[-1200:]}".replace("\n", " | "))
        raise SystemExit(f"command failed: {' '.join(cmd)[:300]}")
    return r


class Runner:
    def __init__(self, py: str, skill: Path):
        self.py, self.scripts = py, skill / "scripts"

    def __call__(self, script: str, *args: str, expect_ok: bool = True) -> dict:
        print(f"\n$ {script} {' '.join(args)}", flush=True)
        t = time.time()
        r = subprocess.run([self.py, str(self.scripts / script), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        try:
            j = json.loads(r.stdout)
        except json.JSONDecodeError:
            print(r.stdout[-4000:], r.stderr[-4000:], sep="\n")
            error(f"{script}: output is not JSON (exit {r.returncode}) | {r.stderr[-1500:]}".replace("\n", " | "))
            raise SystemExit(f"{script}: output is not JSON (exit {r.returncode})")
        j["_seconds"] = round(time.time() - t, 1)
        if expect_ok and (r.returncode != 0 or not j.get("ok", True)):
            print(json.dumps(j, ensure_ascii=False, indent=2)[-4000:])
            print(r.stderr[-2000:])
            detail = {k: j.get(k) for k in ("error", "command", "stderr_tail") if j.get(k)}
            msg = f"{script} {' '.join(args[:1])} failed: {json.dumps(detail, ensure_ascii=False)}"
            error(msg.replace("\n", " | ")[:1800])
            raise SystemExit(msg[:300])
        return j


def ffprobe(path: Path) -> dict:
    return json.loads(sh(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                          str(path)]).stdout)


def make_media(proj: Path) -> None:
    src, music, ref = proj / "원본", proj / "음악", proj / "레퍼런스"
    enc = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast"]
    sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=4",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=4", *enc, "-c:a", "aac", "-shortest",
        str(src / "01 첫 장면.mp4")])
    sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "smptebars=size=1920x1080:rate=30:duration=4",
        *enc, str(src / "02 가로 화면.mp4")])  # no audio track on purpose
    sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "mandelbrot=size=720x720:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=660:duration=3", "-t", "3", *enc, "-c:a", "aac",
        str(src / "03 정사각.mp4")])
    sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=12",
        str(music / "배경음.wav")])
    graph = ("color=c=0xB04A1E:s=540x960:r=30:d=1.5[a];color=c=0x1E3A5F:s=540x960:r=30:d=1.5[b];"
             "color=c=0x2F6B3A:s=540x960:r=30:d=1.5[c];color=c=0xD8C9A0:s=540x960:r=30:d=1.5[d];"
             "[a][b][c][d]concat=n=4:v=1:a=0,noise=alls=12:allf=t")
    sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", graph, *enc, str(ref / "따뜻한 레퍼런스.mp4")])


def edit_plan(proj: Path) -> Path:
    return proj / "작업기록" / "edit_plan.json"


def clips_test(run: Runner, root: Path) -> None:
    print("\n=== clip compilation", flush=True)
    ws = run("make_workspace.py", "--name", "리눅스 시험", "--root", str(root))
    proj = Path(ws["project_dir"])
    check(ws["created_folders"] and "원본" in ws["folders"], "workspace folders created (Korean names)")
    make_media(proj)
    pr = run("probe.py", "--project", str(proj), "--write-plan")
    check(pr.get("clip_count") == 3, f"probe found 3 clips ({pr.get('clip_count')})")

    plan = json.loads(edit_plan(proj).read_text(encoding="utf-8"))
    plan["captions"] = [
        {"clip": 1, "text": "리눅스에서도 *자동 편집*"},
        {"clip": 2, "text": "가로 영상은 흐린 배경으로 채웁니다"},
        {"clip": 3, "text": "정사각 영상도 문제없어요"},
    ]
    plan["settings"] = {
        "aspect": "9:16", "fit": "blur", "transition": "crossfade", "caption_style": "highlight",
        "caption_position": "bottom", "font": {"family": "Pretendard", "weight": "Bold"},
        "bgm": "배경음.wav", "bgm_volume": 0.3,
        "title_card": {"text": "리눅스에서도 된다", "sub": "AUTO VIDEO EDIT", "mode": "overlay", "seconds": 2.5},
        "ending_card": {"text": "끝까지 봐 주셔서\\n감사합니다", "sub": "ai cha", "mode": "card", "seconds": 2.5,
                        "bg": "#1B2A41"},
    }
    edit_plan(proj).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    # previews
    cp = run("captions.py", "preview", "--project", str(proj), "--fonts", "Pretendard,Black Han Sans,Nonexistent Sans")
    f = cp["fonts"]
    check(f[0]["status"] == "ok", f"caption preview: Pretendard -> {f[0]['used']} ({f[0]['status']})")
    check(f[1]["status"] == "ok", f"caption preview: Black Han Sans -> {f[1]['used']} ({f[1]['status']})")
    check(f[2]["status"] == "fallback", f"caption preview: missing font detected -> {f[2]['used']} ({f[2]['status']}), "
                                        f"shown with {f[2].get('shown_with')}")
    notice("caption preview", "; ".join(f"{x['font']} -> {x['used']} [{x['status']}]" for x in f))
    cd = run("cards.py", "preview", "--project", str(proj), "--kind", "title", "--text", "리눅스 카드 미리보기")
    check(Path(cd["preview"]).is_file(), f"title card preview rendered ({cd['_seconds']} s)")

    dry = run("assemble.py", "--project", str(proj), "--dry-run")
    check(len(dry["timeline"]) == 4, f"dry run timeline has 3 clips + ending card ({len(dry['timeline'])})")

    res = run("assemble.py", "--project", str(proj))
    out = Path(res["output"])
    check(out.is_file(), f"render output exists: {out.name}")
    info = ffprobe(out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"]["duration"])
    check((v["width"], v["height"]) == (1080, 1920) and v["codec_name"] == "h264", "output is 1080x1920 H.264")
    check(a is not None and a["codec_name"] == "aac", "output has AAC audio")
    check(abs(dur - res["total_seconds"]) < 0.6, f"duration {dur:.2f}s ~ planned {res['total_seconds']}s")
    fc = res["font"]["check"]
    check(fc["status"] == "ok" and not res["font"]["fallback_to"], f"font used: {fc.get('used')} ({fc['status']})")
    check(set(res.get("cards") or {}) >= {"title", "ending"}, f"cards rendered: {list((res.get('cards') or {}).keys())}")
    notice("clip render", f"{dur:.2f}s 1080x1920, font {fc.get('used')}, render {res['render_seconds']}s, "
                          f"review {json.dumps(res.get('review'), ensure_ascii=False)[:300]}")
    for w in res.get("warnings") or []:
        print("  warning:", w)

    # font fallback during a real render
    plan = json.loads(edit_plan(proj).read_text(encoding="utf-8"))
    plan["settings"]["font"] = {"family": "Nonexistent Sans", "weight": "Bold"}
    edit_plan(proj).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    fb = run("assemble.py", "--project", str(proj))
    check(fb["font"]["fallback_to"] == "Noto Sans KR",
          f"missing font falls back to {fb['font']['fallback_to']} (check: {fb['font']['check']})")
    notice("font fallback", f"Nonexistent Sans -> {fb['font']['fallback_to']}; detected via {fb['font']['check'].get('used')}")

    # reference + colour match
    rs = run("reference.py", "scan", "--project", str(proj))
    check(rs["videos_in_folder"] == 1 and rs["references"], "reference folder analysed")
    notice("reference", json.dumps(rs["references"][0], ensure_ascii=False)[:400])
    cm = run("color.py", "match", "--project", str(proj), "--strength", "0.6", "--save")
    check(cm.get("ok", False), "colour match LUT + preview made")
    plan = json.loads(edit_plan(proj).read_text(encoding="utf-8"))
    plan["settings"]["font"] = {"family": "Pretendard", "weight": "Bold"}
    edit_plan(proj).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    col = run("assemble.py", "--project", str(proj))
    check(bool(col.get("color")), f"render with colour LUT: {col.get('color')}")


def talking_test(run: Runner, root: Path, model: str) -> None:
    print("\n=== talking-head video", flush=True)
    ws = run("make_workspace.py", "--name", "말하는 시험", "--root", str(root))
    proj = Path(ws["project_dir"])
    tmp = proj / "작업기록"
    # espeak-ng's Korean voice is hard to understand, so the speech sample is English (Whisper --lang en)
    sh(["espeak-ng", "-v", "en-us", "-s", "140", "-w", str(tmp / "a.wav"),
        "Hello everyone. Today we are testing automatic video editing on Linux."])
    sh(["espeak-ng", "-v", "en-us", "-s", "140", "-w", str(tmp / "b.wav"),
        "We check that captions and silence cutting work well."])
    sh(["ffmpeg", "-y", "-v", "error", "-i", str(tmp / "a.wav"), "-f", "lavfi", "-t", "2", "-i",
        "anullsrc=r=22050:cl=mono", "-i", str(tmp / "b.wav"), "-filter_complex", "[0:a][1:a][2:a]concat=n=3:v=0:a=1",
        str(tmp / "speech.wav")])
    sh(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x334455:s=1080x1920:r=30", "-i",
        str(tmp / "speech.wav"), "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
        "-c:a", "aac", str(proj / "원본" / "말하는 영상.mp4")])

    si = run("talking.py", "silence", "--project", str(proj))
    check(si["after_seconds"] < si["before_seconds"], f"silence cut: {si['before_seconds']}s -> {si['after_seconds']}s")
    tr = run("talking.py", "transcribe", "--project", str(proj), "--model", model, "--lang", "en")
    f0 = (tr.get("files") or [{}])[0]
    words = int(f0.get("words") or 0)
    text = " ".join(s.get("text", "") for s in f0.get("segments") or [])
    notice("whisper transcript", f"model {model}, {tr['_seconds']}s, {words} words: {text[:200]}")
    check(words >= 5, f"whisper ({model}) transcribed {words} words in {tr['_seconds']} s")
    pl = run("talking.py", "plan", "--project", str(proj), "--model", model)
    check(pl["clips"] >= 1 and pl["captions"], f"plan: {pl['clips']} clips, {len(pl['captions'])} captions")
    notice("whisper", f"model {model}, {tr['_seconds']}s; captions: "
                      + " / ".join(str(c.get('text', c))[:40] for c in pl["captions"][:4]))
    plan = json.loads(edit_plan(proj).read_text(encoding="utf-8"))
    plan.setdefault("settings", {}).update({"aspect": "9:16", "caption_style": "word-pop",
                                            "font": {"family": "Pretendard", "weight": "Bold"}})
    edit_plan(proj).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    res = run("assemble.py", "--project", str(proj))
    out = Path(res["output"])
    check(out.is_file(), f"talking render output exists: {out.name} ({res['total_seconds']}s)")
    check(res["font"]["check"]["status"] == "ok", f"word-pop font: {res['font']['check'].get('used')}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", required=True, help="path to skills/video-edit")
    ap.add_argument("--env", required=True, help="check_env.sh JSON output")
    ap.add_argument("--whisper-model", default="base")
    a = ap.parse_args()
    env = json.loads(Path(a.env).read_text(encoding="utf-8"))
    py = env["items"]["python"]["command"]
    print("python for scripts:", py)
    run = Runner(py, Path(a.skill).resolve())
    root = Path(tempfile.mkdtemp(prefix="ave-")) / "영상 편집 시험"
    t0 = time.time()
    clips_test(run, root)
    talking_test(run, root, a.whisper_model)
    print(f"\n=== done in {time.time() - t0:.0f} s, {len(FAILS)} failure(s)")
    for f in FAILS:
        print("  FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
