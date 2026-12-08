"""auto-video-edit: talking-head videos — silence cut + Whisper captions -> edit_plan.json.

Steps (each prints JSON; run in this order, show the result to the user in between):
  python talking.py silence    --project "<dir>" [--file "<name in 원본>"] [--db -35] [--min 0.6] [--pad 0.15]
  python talking.py transcribe --project "<dir>" [--file ...] [--model turbo]
  python talking.py plan       --project "<dir>" [--file ...] [--no-cut] [--keep-fillers] [--lines 1|2]
then render with assemble.py (--dry-run first).

- silence: finds pauses (default quieter than -35 dB for 0.6 s or longer), keeps 0.15 s on each side,
  writes 작업기록/silence.json. Nothing is cut yet.
- transcribe: Whisper on the ORIGINAL file, word timestamps, Korean by default.
  Writes 작업기록/transcript_<file>.json (cached per file + model). First run downloads the model
  (turbo about 1.6 GB, small about 0.5 GB) into ~/.cache/whisper (Windows: %USERPROFILE%\\.cache\\whisper).
  On Linux run this with the Python that has Whisper (check_env: items.python.command, usually
  ~/.auto-video-edit/venv/bin/python).
- plan: keep ranges -> clips (same file, several in/out ranges), transcript words -> short captions
  tied to those clips. Fillers are dropped unless --keep-fillers: 음·흠·으·엄 always; 어·그·아·저·에 only when
  isolated (pause after, drawn out, or trailing punctuation) and never with ? or !.
  Writes 작업기록/edit_plan.json (keeps an existing plan's "settings").
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

from captions import _vlen, wrap_limit
from common import Project, fail, media_info, need, out_json, output_size, run

FILLER_ALWAYS = {"음", "흠", "으", "엄", "음음"}  # never meaningful
FILLER_CONTEXT = {"어", "그", "아", "저", "에"}  # also real words ("그 쿠키", "저 사람"): drop only when isolated


def pick_files(proj: Project, name: str | None) -> list[Path]:
    clips = proj.clips()
    if name:
        p = proj.src / name
        if not p.exists():
            fail(f"원본 폴더에 파일이 없습니다: {name}")
        return [p]
    if not clips:
        fail("원본 폴더에 영상이 없습니다.")
    return clips


# ---------------------------------------------------------------- silence
def detect(path: Path, db: float, min_d: float, pad: float) -> dict:
    info = media_info(path)
    dur = info["duration"]
    if not info.get("has_audio"):
        return {"file": path.name, "duration": dur, "keep": [[0, dur]], "remove": [], "note": "소리 없음"}
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af",
             f"silencedetect=n={db}dB:d={min_d}", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*(-?[\d.]+)", r.stderr)]
    sil = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else dur
        sil.append((max(0.0, s), min(dur, e)))
    remove = []
    for s, e in sil:
        rs = 0.0 if s <= 0.05 else s + pad
        re_ = dur if e >= dur - 0.05 else e - pad
        if re_ - rs >= 0.1:
            remove.append([round(rs, 3), round(re_, 3)])
    keep, t = [], 0.0
    for rs, re_ in remove:
        if rs - t > 0:
            keep.append([round(t, 3), round(rs, 3)])
        t = re_
    if dur - t > 0:
        keep.append([round(t, 3), round(dur, 3)])
    keep = [k for k in keep if k[1] - k[0] >= 0.25]  # drop crumbs
    if not keep:
        keep = [[0, dur]]
    kept = sum(b - a for a, b in keep)
    return {"file": path.name, "duration": dur, "kept_seconds": round(kept, 3),
            "removed_seconds": round(dur - kept, 3), "keep": keep,
            "remove": [{"from": a, "to": b, "seconds": round(b - a, 3)} for a, b in remove],
            "params": {"db": db, "min": min_d, "pad": pad}}


def cmd_silence(a) -> int:
    need("ffmpeg")
    proj = Project(a.project)
    res = [detect(p, a.db, a.min, a.pad) for p in pick_files(proj, a.file)]
    (proj.work / "silence.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    out_json({"ok": True, "files": res, "saved": str(proj.work / "silence.json"),
              "before_seconds": round(sum(r["duration"] for r in res), 3),
              "after_seconds": round(sum(r.get("kept_seconds", r["duration"]) for r in res), 3)})
    return 0


# ---------------------------------------------------------------- transcribe
def transcript_path(proj: Project, src: Path, model: str) -> Path:
    st = src.stat()
    h = hashlib.sha1(f"{src.name}|{st.st_size}|{st.st_mtime}|{model}".encode()).hexdigest()[:10]
    return proj.work / f"transcript_{src.stem}_{h}.json"


def transcribe(proj: Project, src: Path, model_name: str, lang: str) -> dict:
    out = transcript_path(proj, src, model_name)
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))
    try:
        import whisper  # noqa: PLC0415
    except ImportError:
        fail("Whisper가 설치되어 있지 않습니다. 1단계에서 whisper 항목을 설치하세요.")
    t0 = time.time()
    import warnings  # noqa: PLC0415
    warnings.filterwarnings("ignore")
    model = whisper.load_model(model_name)
    r = model.transcribe(str(src), language=lang, word_timestamps=True, fp16=False,
                         condition_on_previous_text=False)
    words = []
    for seg in r.get("segments", []):
        for w in seg.get("words", []) or []:
            txt = (w.get("word") or "").strip()
            if txt:
                words.append({"w": txt, "s": round(float(w["start"]), 3), "e": round(float(w["end"]), 3),
                              "p": round(float(w.get("probability", 0)), 3)})
    data = {"file": src.name, "model": model_name, "language": lang, "seconds": round(time.time() - t0, 1),
            "segments": [{"s": round(s["start"], 3), "e": round(s["end"], 3), "text": s["text"].strip()}
                         for s in r.get("segments", [])],
            "words": words}
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def cmd_transcribe(a) -> int:
    need("ffmpeg")
    proj = Project(a.project)
    res = []
    for p in pick_files(proj, a.file):
        d = transcribe(proj, p, a.model, a.lang)
        res.append({"file": p.name, "model": d["model"], "seconds": d.get("seconds"), "words": len(d["words"]),
                    "segments": d["segments"], "low_confidence": [w for w in d["words"] if w["p"] < 0.5]})
    out_json({"ok": True, "files": res})
    return 0


# ---------------------------------------------------------------- plan
def is_filler(wd: dict, nxt: dict | None) -> bool:
    word = wd["w"]
    if "?" in word or "!" in word:
        return False  # "어?" is a line, not a filler
    core = re.sub(r"[\s.,…~·\-]", "", word)
    if core in FILLER_ALWAYS:
        return True
    if core in FILLER_CONTEXT:
        gap = (nxt["s"] - wd["e"]) if nxt else 9
        return gap >= 0.3 or (wd["e"] - wd["s"]) >= 0.45 or bool(re.search(r"[.,…~]$", word))
    return False


def clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"[.,…]+$", "", text).strip()


def group_words(words: list[dict], limit: float) -> list[list[dict]]:
    groups, cur = [], []
    for w in words:
        if cur:
            gap = w["s"] - cur[-1]["e"]
            joined = " ".join(x["w"] for x in cur + [w])
            if w["clip"] != cur[-1]["clip"] or gap > 0.6:
                groups.append(cur)
                cur = []
            elif _vlen(joined) > limit:
                # too long: break after the last comma if there is one, else before this word
                ci = max((i for i, x in enumerate(cur[:-1]) if x["w"].endswith(",")), default=None)
                if ci is not None:
                    groups.append(cur[:ci + 1])
                    cur = cur[ci + 1:]
                else:
                    groups.append(cur)
                    cur = []
        cur.append(w)
        if re.search(r"[.?!]$", w["w"]) or (re.search(r",$", w["w"]) and _vlen(" ".join(x["w"] for x in cur)) >= limit * 0.5):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def cmd_plan(a) -> int:
    proj = Project(a.project)
    files = pick_files(proj, a.file)
    sil = {}
    sp = proj.work / "silence.json"
    if not a.no_cut:
        if not sp.exists():
            fail("무음 분석 결과가 없습니다. 먼저 'talking.py silence'를 실행하세요(또는 --no-cut).")
        sil = {d["file"]: d for d in json.loads(sp.read_text(encoding="utf-8"))}
    plan_path = proj.work / "edit_plan.json"
    old_settings = {}
    if plan_path.exists():
        try:
            old_settings = json.loads(plan_path.read_text(encoding="utf-8")).get("settings", {})
        except Exception:  # noqa: BLE001
            pass
    s = {**proj.settings, **old_settings, "video_type": "talking", "transition": "cut"}
    first = media_info(files[0])
    w, h = output_size(s.get("aspect") or "9:16", first)
    limit = wrap_limit(w, h, s.get("caption_size") or "M") * (2 if a.lines == 2 else 1)

    clips, all_words, dropped = [], [], []
    for f in files:
        keep = sil[f.name]["keep"] if (sil and f.name in sil) else [[0, media_info(f)["duration"]]]
        tp = None
        cands = [json.loads(c.read_text(encoding="utf-8")) for c in proj.work.glob(f"transcript_{f.stem}_*.json")]
        cands = [d for d in cands if d.get("file") == f.name]
        tp = next((d for d in cands if d.get("model") == a.model), cands[0] if cands else None)
        if tp is None and (s.get("captions") or "auto") != "none":
            fail(f"{f.name}의 받아쓰기 결과가 없습니다. 먼저 'talking.py transcribe'를 실행하세요.")
        base = len(clips)
        for a_, b_ in keep:
            clips.append({"file": f.name, "in": a_, "out": b_})
        twords = (tp or {}).get("words", [])
        for wi, wd in enumerate(twords):
            # the keep range that holds most of the word (a cut may clip a word's edge)
            ov = [max(0.0, min(wd["e"], y) - max(wd["s"], x)) for x, y in keep]
            k = max(range(len(keep)), key=lambda i: ov[i]) if keep else None
            if k is None or ov[k] < 0.4 * max(0.05, wd["e"] - wd["s"]):
                dropped.append({"word": wd["w"], "at": wd["s"], "why": "잘린 구간"})
                continue
            if not a.keep_fillers and is_filler(wd, twords[wi + 1] if wi + 1 < len(twords) else None):
                dropped.append({"word": wd["w"], "at": wd["s"], "why": "추임새"})
                continue
            x, y = keep[k]
            all_words.append({**wd, "clip": base + k + 1, "s": max(wd["s"], x) - x, "e": min(wd["e"], y) - x})

    captions = []
    groups = group_words(all_words, limit) if (s.get("captions") or "auto") != "none" else []
    for i, g in enumerate(groups):
        start, end = g[0]["s"], g[-1]["e"]
        nxt = groups[i + 1] if i + 1 < len(groups) else None
        target = max(end + 0.3, start + 0.6)  # stay a moment after the last word, at least 0.6 s on screen
        if nxt and nxt[0]["clip"] == g[0]["clip"]:
            target = min(target, nxt[0]["s"] - 0.05)  # never overlap the next caption
        end = max(end, target)
        text = clean(" ".join(x["w"] for x in g))
        if text:
            captions.append({"clip": g[0]["clip"], "from": round(start, 3), "to": round(end, 3), "text": text,
                             # word timings (seconds in the clip) for the word-pop caption style
                             "words": [[clean(x["w"]) or x["w"], round(x["s"], 3), round(x["e"], 3)] for x in g],
                             "low_confidence": [x["w"] for x in g if x["p"] < 0.5] or None})

    # output-time view for the user (approximate; assemble uses exact segment lengths)
    offsets, acc = [], 0.0
    for c in clips:
        offsets.append(acc)
        acc += c["out"] - c["in"]
    table = [{"no": i + 1, "time": f"{offsets[c['clip'] - 1] + c['from']:.2f}~{offsets[c['clip'] - 1] + c['to']:.2f}",
              "text": c["text"], "check": c["low_confidence"]} for i, c in enumerate(captions)]
    plan = {"schema": 1, "type": "talking", "clips": clips,
            "captions": [{k: v for k, v in c.items() if k != "low_confidence"} for c in captions],
            "settings": {**old_settings, "video_type": "talking", "transition": "cut"}}
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    out_json({"ok": True, "plan": str(plan_path), "clips": len(clips), "output_seconds": round(acc, 3),
              "caption_chars_per_line": limit, "captions": table, "dropped_words": dropped,
              "note": "check = 받아쓰기 확신이 낮은 단어. 틀린 자막은 edit_plan.json captions의 text를 고친다."})
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("silence")
    p.add_argument("--project", required=True)
    p.add_argument("--file")
    p.add_argument("--db", type=float, default=-35)
    p.add_argument("--min", type=float, default=0.6)
    p.add_argument("--pad", type=float, default=0.15)
    p = sub.add_parser("transcribe")
    p.add_argument("--project", required=True)
    p.add_argument("--file")
    p.add_argument("--model", default="turbo")
    p.add_argument("--lang", default="ko")
    p = sub.add_parser("plan")
    p.add_argument("--project", required=True)
    p.add_argument("--file")
    p.add_argument("--model", default="turbo")
    p.add_argument("--no-cut", action="store_true")
    p.add_argument("--keep-fillers", action="store_true")
    p.add_argument("--lines", type=int, choices=(1, 2), default=1)
    a = ap.parse_args()
    return {"silence": cmd_silence, "transcribe": cmd_transcribe, "plan": cmd_plan}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
