"""auto-video-edit: clip compilation — trim, fit, join, captions, BGM, loudness, export.

Usage:
  python assemble.py --project "<project dir>" [--plan "<edit_plan.json>"] [--dry-run]

Plan (작업기록/edit_plan.json, written by probe.py --write-plan, filled by Claude):
  {
    "clips":    [{"file": "01.mp4", "in": 0, "out": null}, ...],      # order = edit order; out null = to the end
    "captions": [{"clip": 1, "text": "첫 컷 카피"},                      # whole clip (from/to optional, seconds in that clip)
                 {"start": 3.2, "end": 5.0, "text": "자유 위치 카피"}],   # absolute seconds in the output
    "settings": {...}                                                    # overrides project.json settings
  }
Caption text: line break with \\n, *word* = accent colour (highlight style).

--dry-run prints the timeline (order, used seconds, caption times, output file) without rendering.
Output: 완성본/<project>_vNN.mp4 (H.264 yuv420p 30fps, AAC 192k, faststart), logs in 작업기록/vNN/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import time
from pathlib import Path

from captions import build_ass, fallback_family, font_preflight, resolve_font
from cards import normalize_spec, render_card
from common import (Project, fail, fit_filter, media_info, need, out_json, output_size,
                    prepare_fonts, run, safe_file)
from contact_sheet import make_review

AUDIO_FMT = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"


def load_plan(proj: Project, plan_arg: str | None) -> dict:
    p = Path(plan_arg) if plan_arg else proj.work / "edit_plan.json"
    if not p.exists():
        fail(f"편집 계획이 없습니다: {p}  (probe.py --write-plan 으로 초안을 만드세요)")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        fail(f"편집 계획 JSON을 읽을 수 없습니다: {e}")


def build_timeline(proj: Project, plan: dict, xd: float) -> list[dict]:
    items = []
    for i, c in enumerate(plan.get("clips", []), 1):
        src = proj.src / c["file"]
        if not src.exists():
            fail(f"{i}번 클립 파일이 원본 폴더에 없습니다: {c['file']}")
        info = media_info(src)
        if not info.get("ok"):
            fail(f"{i}번 클립을 영상으로 읽을 수 없습니다: {c['file']}")
        t_in = float(c.get("in") or 0)
        t_out = c.get("out")
        t_out = float(t_out) if t_out not in (None, "") else info["duration"]
        t_out = min(t_out, info["duration"])
        if t_out - t_in < max(0.3, xd + 0.1):
            fail(f"{i}번 클립 사용 구간이 너무 짧습니다({t_in}~{t_out}초).")
        items.append({"no": i, "file": c["file"], "src": src, "info": info, "in": t_in, "out": t_out,
                      "dur": round(t_out - t_in, 3)})
    if not items:
        fail("편집 계획에 클립이 없습니다.")
    return items


def make_segment(proj: Project, it: dict, w: int, h: int, fit: str, log: Path) -> Path:
    cache = proj.work / "_cache"
    cache.mkdir(exist_ok=True)
    st = it["src"].stat()
    key = hashlib.sha1(json.dumps([str(it["src"]), st.st_size, st.st_mtime, it["in"], it["out"], w, h, fit, 3]).encode()).hexdigest()[:16]
    seg = cache / f"seg_{key}.mp4"
    if seg.exists() and seg.stat().st_size > 1000:
        return seg
    dur = f"{it['dur']:.3f}"
    # 10 ms fades so hard cuts (silence cut, trimmed clips) do not click
    fades = f"afade=t=in:d=0.01,afade=t=out:st={max(0, it['dur'] - 0.012):.3f}:d=0.01"
    cmd = ["ffmpeg", "-hide_banner", "-y", "-ss", f"{it['in']:.3f}", "-t", dur, "-i", str(it["src"])]
    if it["info"]["has_audio"]:
        afil = f"[0:a]{AUDIO_FMT},apad,atrim=0:{dur},{fades}[a]"
    else:
        cmd += ["-f", "lavfi", "-t", dur, "-i", "anullsrc=r=48000:cl=stereo"]
        afil = f"[1:a]{AUDIO_FMT},apad[a]"
    cmd += ["-filter_complex", fit_filter(fit, w, h, "0:v", "v") + ";" + afil,
            "-map", "[v]", "-map", "[a]", "-t", dur,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-c:a", "aac", "-b:a", "256k", str(seg) + ".part.mp4"]
    run(cmd, log=log)
    Path(str(seg) + ".part.mp4").replace(seg)
    return seg


def caption_events(plan: dict, items: list[dict], starts: list[float], xd: float, abs_offset: float = 0.0) -> list[dict]:
    """Caption times in output seconds. clip numbers refer to plan clips (title/ending cards are not counted);
    absolute start/end are footage seconds and move back by abs_offset when a title card is put in front."""
    ev = []
    n = len(items)
    total = starts[-1] + items[-1]["dur"]
    index = {it["no"]: k for k, it in enumerate(items) if it.get("no") is not None}
    for c in plan.get("captions", []):
        text = (c.get("text") or "").strip()
        if not text:
            continue
        if "clip" in c:
            k = index.get(int(c["clip"]))
            if k is None:
                continue
            seg0 = starts[k]
            a = seg0 + (xd / 2 if k > 0 else 0)
            b = seg0 + items[k]["dur"] - (xd / 2 if k < n - 1 else 0)
            if c.get("from") is not None:
                a = max(a, seg0 + float(c["from"]))
            if c.get("to") is not None:
                b = min(b, seg0 + float(c["to"]))
            base = seg0
        else:
            a, b = float(c.get("start", 0)) + abs_offset, float(c.get("end", 0)) + abs_offset
            base = abs_offset
        a, b = max(0.0, a), min(total, b)
        if b - a >= 0.2:
            e = {"start": round(a, 3), "end": round(b, 3), "text": text}
            if c.get("words"):  # [[word, s, e], ...] in the same seconds as from/to (or start/end)
                e["words"] = [[w_, round(base + float(s_), 3), round(base + float(e_), 3)] for w_, s_, e_ in c["words"]]
            ev.append(e)
    return sorted(ev, key=lambda e: e["start"])


def card_item(kind: str, d: dict, w: int, h: int, file: str | None) -> dict:
    """A title/ending card shown as its own shot (mode 'card'). Before rendering (dry run) file is None."""
    info = media_info(Path(file)) if file else {"ok": True, "duration": d["seconds"], "width": w, "height": h,
                                                "has_audio": False}
    dur = round(min(d["seconds"], info.get("duration") or d["seconds"]), 3)
    return {"no": None, "card": kind, "file": "[타이틀 카드]" if kind == "title" else "[엔딩 카드]",
            "src": Path(file) if file else None, "info": info, "in": 0.0, "out": dur, "dur": dur}


def with_cards(items: list[dict], cards: dict, w: int, h: int, files: dict) -> list[dict]:
    out = list(items)
    if "title" in cards and cards["title"]["mode"] == "card":
        out.insert(0, card_item("title", cards["title"], w, h, files.get("title")))
    if "ending" in cards and cards["ending"]["mode"] == "card":
        out.append(card_item("ending", cards["ending"], w, h, files.get("ending")))
    return out


def graphs(n: int, items: list[dict], starts: list[float], xd: float, s: dict, bgm_index: int | None, total: float,
           lut_rel: str | None = None):
    """Return (video_graph -> [cv], audio_graph -> [mix]). lut_rel grades footage inputs only (not cards)."""
    pre, vin = [], []
    for k, it in enumerate(items):
        if lut_rel and not it.get("card"):
            pre.append(f"[{k}:v]lut3d=file={lut_rel}:interp=tetrahedral,format=yuv420p[g{k}]")
            vin.append(f"g{k}")
        else:
            vin.append(f"{k}:v")
    if n == 1:
        v = f"[{vin[0]}]null[cv]"
        a = "[0:a]anull[ca]"
    elif xd > 0:
        vparts, aparts, pv, pa = [], [], vin[0], "0:a"
        for k in range(1, n):
            ov, oa = ("cv", "ca") if k == n - 1 else (f"xv{k}", f"xa{k}")
            vparts.append(f"[{pv}][{vin[k]}]xfade=transition=fade:duration={xd}:offset={starts[k]:.3f}[{ov}]")
            aparts.append(f"[{pa}][{k}:a]acrossfade=d={xd}:c1=tri:c2=tri[{oa}]")
            pv, pa = ov, oa
        v, a = ";".join(vparts), ";".join(aparts)
    else:
        v = "".join(f"[{vin[k]}]" for k in range(n)) + f"concat=n={n}:v=1:a=0[cv]"
        a = "".join(f"[{k}:a]" for k in range(n)) + f"concat=n={n}:v=0:a=1[ca]"
    if pre:
        v = ";".join(pre) + ";" + v
    keep = (s.get("clip_audio") or "keep") != "mute"
    a += ";[ca]" + ("anull" if keep else "volume=0") + "[ca2]"
    if bgm_index is not None:
        vol = float(s.get("bgm_volume", 0.35))
        fo = min(1.5, total / 4)
        a += (f";[{bgm_index}:a]{AUDIO_FMT},atrim=0:{total:.3f},asetpts=PTS-STARTPTS,volume={vol},"
              f"afade=t=in:d=0.4,afade=t=out:st={max(0, total - fo):.3f}:d={fo:.3f}[bg]"
              f";[ca2][bg]amix=inputs=2:duration=first:normalize=0[mix]")
    else:
        a += ";[ca2]anull[mix]"
    return v, a


def measure_loudness(inputs: list[str], agraph: str, target: float, tp: float, log: Path) -> dict | None:
    r = run(["ffmpeg", "-hide_banner", "-nostats", *inputs, "-filter_complex",
             agraph + f";[mix]loudnorm=I={target}:TP={tp}:LRA=11:print_format=json[o]",
             "-map", "[o]", "-f", "null", "-"], log=log)
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr)
    if not m:
        return None
    j = json.loads(m[-1])
    try:
        if float(j["input_i"]) < -50:
            return None  # silence: nothing to normalise
    except ValueError:
        return None
    return j


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--plan")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    need("ffmpeg")
    t0 = time.time()

    proj = Project(a.project)
    plan = load_plan(proj, a.plan)
    s = {**proj.settings, **(plan.get("settings") or {})}
    xd = float(s.get("crossfade_seconds", 0.3)) if s.get("transition") == "crossfade" else 0.0
    footage = build_timeline(proj, plan, xd)
    w, h = output_size(s.get("aspect") or "9:16", footage[0]["info"])
    fit = s.get("fit") or "fill"
    cards = {k: d for k, d in (("title", normalize_spec("title", s.get("title_card"))),
                               ("ending", normalize_spec("ending", s.get("ending_card")))) if d}
    items = with_cards(footage, cards, w, h, {})
    n = len(items)
    starts, acc = [], 0.0
    for k, it in enumerate(items):
        starts.append(round(acc - k * xd, 3))
        acc += it["dur"]
    total = round(starts[-1] + items[-1]["dur"], 3)
    abs_off = (starts[1] if (items[0].get("card") == "title" and n > 1) else 0.0)
    events = caption_events(plan, items, starts, xd, abs_off) if (s.get("captions") or "auto") != "none" else []

    warnings = []
    bgm_path = None
    if s.get("bgm"):
        bgm_path = proj.music / s["bgm"]
        if not bgm_path.exists():
            fail(f"배경음 파일이 음악 폴더에 없습니다: {s['bgm']}")
    if s.get("caption_style") == "reference":
        warnings.append("자막 스타일 'reference'는 저장값이 아닙니다(문답에서 실제 스타일로 바꿔 저장). 이번에는 '강조형'으로 만들었습니다.")
        s = {**s, "caption_style": "highlight"}
    for it in items:
        iw, ih = it["info"]["width"], it["info"]["height"]
        if iw * h != ih * w:
            warnings.append(f"{it['no']}번 클립 비율({iw}x{ih})이 출력({w}x{h})과 달라 '{fit}' 방식으로 맞춤")

    ver = proj.next_version()
    out_file = proj.out / f"{safe_file(proj.name)}_v{ver:02d}.mp4"
    timeline = [{"no": it["no"], "file": it["file"], "use": f"{it['in']:.2f}~{it['out']:.2f}s",
                 "seconds": it["dur"], "starts_at": starts[k]} for k, it in enumerate(items)]
    card_view = {k: {"text": d["text"], "sub": d["sub"], "mode": d["mode"], "seconds": d["seconds"],
                     "logo": d.get("logo")} for k, d in cards.items()}
    if a.dry_run:
        out_json({"ok": True, "dry_run": True, "output": str(out_file), "size": f"{w}x{h}", "fit": fit,
                  "transition": "crossfade %.1fs" % xd if xd else "cut", "total_seconds": total,
                  "timeline": timeline, "cards": card_view, "captions": events, "bgm": s.get("bgm"),
                  "warnings": warnings})
        return 0

    run_dir = proj.work / f"v{ver:02d}"
    run_dir.mkdir(parents=True, exist_ok=True)
    log = run_dir / "render.log"
    (run_dir / "edit_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    # 0) title / ending cards (HyperFrames, cached by content)
    card_res = {k: render_card(proj, k, d, w, h, s) for k, d in cards.items()}
    items = with_cards(footage, cards, w, h, {k: r["file"] for k, r in card_res.items()})
    n = len(items)

    # 1) per-clip segments (cached)
    segs = [make_segment(proj, it, w, h, fit, log) for it in items]
    # use the real encoded lengths for the timeline
    real = [media_info(p)["duration"] for p in segs]
    for it, d in zip(items, real):
        it["dur"] = round(d, 3)
    starts, acc = [], 0.0
    for k, it in enumerate(items):
        starts.append(round(acc - k * xd, 3))
        acc += it["dur"]
    total = round(starts[-1] + items[-1]["dur"], 3)
    abs_off = (starts[1] if (items[0].get("card") == "title" and n > 1) else 0.0)
    events = caption_events(plan, items, starts, xd, abs_off) if (s.get("captions") or "auto") != "none" else []

    inputs = []
    for p in segs:
        inputs += ["-i", str(p)]
    bgm_index = None
    if bgm_path:
        inputs += ["-stream_loop", "-1", "-i", str(bgm_path)]
        bgm_index = n
    lut_rel = None
    if s.get("color") and s["color"].get("lut"):
        if (proj.work / s["color"]["lut"]).exists():
            lut_rel = s["color"]["lut"]
        else:
            warnings.append("색감 LUT 파일이 없어 색감 맞추기를 빼고 만들었습니다. color.py match를 다시 실행하세요.")
    vgraph, agraph = graphs(n, items, starts, xd, s, bgm_index, total, lut_rel)

    # overlay cards (transparent MOV) on top of the footage, under the captions
    cur, nxt_in = "cv", n + (1 if bgm_path else 0)
    for kind in ("title", "ending"):
        r = card_res.get(kind)
        if not r or r["mode"] != "overlay":
            continue
        inputs += ["-i", r["file"]]
        at = 0.0 if kind == "title" else max(0.0, total - r["seconds"])
        r["at"] = round(at, 3)
        vgraph += (f";[{nxt_in}:v]format=yuva420p,setpts=PTS-STARTPTS+{at:.3f}/TB[ov{kind}]"
                   f";[{cur}][ov{kind}]overlay=0:0:eof_action=pass:format=auto[cv_{kind}]")
        cur, nxt_in = f"cv_{kind}", nxt_in + 1
    for kind, r in card_res.items():
        if r["mode"] == "card":
            k = next(i for i, it in enumerate(items) if it.get("card") == kind)
            r["at"] = starts[k]

    # 2) loudness (two-pass loudnorm)
    target = float(s.get("loudness", -14))
    tp = -2.0  # aim lower: AAC encoding adds ~0.3-0.5 dB, delivered peak stays under -1.5
    meas = measure_loudness(inputs, agraph, target, tp, log)
    if meas:
        agraph += (f";[mix]loudnorm=I={target}:TP={tp}:LRA=11:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}"
                   f":measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:offset={meas['target_offset']}"
                   f":linear=true,{AUDIO_FMT}[outa]")
    else:
        # explicit stereo layout: ffmpeg 4.x (Ubuntu 22.04) cannot pick one for the AAC encoder on its own
        agraph += f";[mix]{AUDIO_FMT}[outa]"
        warnings.append("소리가 거의 없어 음량 맞춤을 건너뛰었습니다.")

    # 3) captions + font check
    font_info = None
    if events:
        prepare_fonts(proj)
        sample = " ".join(e["text"] for e in events).replace("*", "")[:400]
        chk = font_preflight(proj.work, w, h, s, sample)
        font_info = {"requested": resolve_font(s.get("font"))[0], "check": chk, "fallback_to": None}
        family = None
        if chk["status"] == "fallback":
            family = fallback_family()
            font_info["fallback_to"] = family
        elif chk.get("missing_glyph_lines"):
            warnings.append("고른 폰트에 없는 글자가 있어 일부 글자는 다른 폰트로 그려졌습니다.")
        ass, meta = build_ass(events, w, h, s, family)
        (run_dir / "captions.ass").write_text(ass, encoding="utf-8")
        font_info["ass"] = meta
        vgraph += f";[{cur}]subtitles=v{ver:02d}/captions.ass:fontsdir=_fonts[outv]"
    else:
        vgraph += f";[{cur}]null[outv]"

    # 4) final render
    proj.out.mkdir(parents=True, exist_ok=True)
    part = proj.work / f"_render_v{ver:02d}.mp4"
    run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", vgraph + ";" + agraph,
         "-map", "[outv]", "-map", "[outa]", "-t", f"{total:.3f}",
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(part)], cwd=proj.work, log=log)
    part.replace(out_file)

    # 5) review files
    review = make_review(out_file, run_dir)
    result = {
        "ok": True, "version": ver, "output": str(out_file), "size": f"{w}x{h}", "fit": fit,
        "transition": ("crossfade %.1fs" % xd) if xd else "cut", "total_seconds": total,
        "timeline": [{"no": it["no"], "file": it["file"], "use": f"{it['in']:.2f}~{it['in'] + it['dur']:.2f}s",
                      "starts_at": starts[k]} for k, it in enumerate(items)],
        "cards": card_res, "color": ({"lut": lut_rel, **{k: v for k, v in s["color"].items() if k != "lut"}} if lut_rel else None), "captions": events, "font": font_info, "bgm": s.get("bgm"),
        "loudness_target": target, "review": review, "warnings": warnings,
        "render_seconds": round(time.time() - t0, 1), "log": str(log),
    }
    (run_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    proj.data["settings"] = s
    proj.data.setdefault("versions", []).append({
        "version": ver, "file": out_file.name, "created": dt.datetime.now().isoformat(timespec="seconds"),
        "seconds": total, "type": "clips", "work_dir": run_dir.name,
    })
    proj.save()
    out_json(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
