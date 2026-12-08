"""auto-video-edit: captions (ASS) — styles, line wrapping, font check, preview.

Library use: build_ass(...), check_fonts(...)
CLI (preview image for choosing font / style):
  python captions.py preview --project "<dir>" [--fonts "Pretendard,Black Han Sans,Do Hyeon"]
                             [--style basic|box|highlight] [--position bottom|center|top]
                             [--text "미리보기 *문구*입니다"] [--accent "#FFD400"] [--size S|M|L]
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from common import (Project, fit_filter, malgun_available, media_info, need, out_json,
                    output_size, prepare_fonts, run, fail)

STYLES = ("basic", "box", "highlight", "word-pop")
SIZE_MULT = {"S": 0.85, "M": 1.0, "L": 1.2}
DEFAULT_ACCENT = "#FFD400"
SINGLE_WEIGHT = {"black han sans", "do hyeon", "pretendard extrabold", "pretendard semibold", "malgun gothic"}
FALLBACK_NAMES = {"malgungothic", "malgungothicbold", "arialmt", "arial-boldmt", "segoeui", "segoeui-bold",
                  "microsoftsansserif",
                  # Linux (fontconfig) defaults
                  "dejavusans", "dejavusansbold", "dejavusans-bold", "liberationsans", "liberationsansbold",
                  "liberationsans-bold", "freesans", "freesansbold", "notosans", "notosansregular", "notosansbold",
                  "notosanscjkkrregular", "notosanscjkkrbold", "notosanscjkscregular", "droidsansfallback",
                  "droidsansfallbackfull", "unbatang", "ubuntu", "ubuntuplain", "cantarell", "cantarellregular"}


# ---------------------------------------------------------------- font names
def resolve_font(font: dict | None) -> tuple[str, int]:
    """(family name for ASS, Bold flag 0/-1) from settings.font {family, weight}."""
    font = font or {}
    fam = (font.get("family") or "Pretendard").strip()
    weight = (font.get("weight") or "Bold").strip().lower()
    if fam.lower() == "pretendard" and weight in ("extrabold", "semibold"):
        return f"Pretendard {'ExtraBold' if weight == 'extrabold' else 'SemiBold'}", 0
    if fam.lower() in SINGLE_WEIGHT:
        return fam, 0
    return fam, (-1 if weight in ("bold", "extrabold", "semibold", "black") else 0)


def fallback_family() -> str:
    return "Malgun Gothic" if malgun_available() else "Noto Sans KR"


def _norm(s: str) -> str:
    return re.sub(r"[\s\-_]", "", s).lower()


def check_fonts(log: str, requested: str) -> dict:
    """Read libass 'fontselect:' lines from an ffmpeg -v verbose log."""
    sel = re.findall(r"fontselect:\s*\(([^,]+),\s*(\d+),\s*(\d+)\)\s*->\s*([^\r\n]+)", log)
    missing_glyph = len(re.findall(r"Glyph 0x[0-9A-Fa-f]+ not found", log))
    used = None
    for fam, _w, _i, rest in sel:
        if _norm(fam) == _norm(requested):
            used = rest.split(",")[-1].strip()
            break
    if used is None:
        status = "unknown"
    elif _norm(used).startswith(_norm(requested)) or _norm(requested) in _norm(used):
        status = "ok"
    elif _norm(used) in FALLBACK_NAMES:
        status = "fallback"
    else:
        status = "unverified"  # e.g. a localized installed font; name differs but probably right
    return {"requested": requested, "used": used, "status": status, "missing_glyph_lines": missing_glyph}


# ---------------------------------------------------------------- layout
def ass_color(hex_rgb: str, alpha: int = 0) -> str:
    h = (hex_rgb or "#FFFFFF").lstrip("#")
    if len(h) != 6:
        h = "FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def wrap_limit(w: int, h: int, size: str) -> int:
    base = 12 if h > w else (14 if h == w else 18)
    return max(6, round(base / SIZE_MULT.get(size, 1.0)))


def _vlen(s: str) -> float:
    s = s.replace("*", "")
    return sum(0.55 if (c.isascii() and c != "\u3000") else 1.0 for c in s)


def wrap_text(text: str, limit: int) -> list[str]:
    lines: list[str] = []
    for para in re.split(r"\\n|\n", text.strip()):
        para = para.strip()
        if not para:
            continue
        if _vlen(para) <= limit:
            lines.append(para)
            continue
        words = para.split(" ")
        if len(words) > 1:  # best single split
            best = min(range(1, len(words)), key=lambda i: max(_vlen(" ".join(words[:i])), _vlen(" ".join(words[i:]))))
            a, b = " ".join(words[:best]), " ".join(words[best:])
            if max(_vlen(a), _vlen(b)) <= limit * 1.1:  # two slightly long lines read better than three
                lines += [a, b]
                continue
        cur = ""  # greedy, hard-break long words
        for wd in words:
            cand = (cur + " " + wd).strip()
            if _vlen(cand) <= limit:
                cur = cand
                continue
            if cur:
                lines.append(cur)
            while _vlen(wd) > limit:
                cut = max(1, int(limit))
                lines.append(wd[:cut])
                wd = wd[cut:]
            cur = wd
        if cur:
            lines.append(cur)
    return lines


def _escape(s: str) -> str:
    return s.replace("\\", "＼").replace("{", "(").replace("}", ")")


def to_ass_text(text: str, limit: int, style: str, accent: str) -> str:
    lines = wrap_text(text, limit)
    on_tag = "{\\1c&H" + ass_color(accent)[4:] + "&}"  # BBGGRR without alpha
    off_tag = "{\\1c&HFFFFFF&}"
    out, inside = [], False  # *marked* words may be split across lines
    for ln in lines:
        buf = on_tag if (inside and style == "highlight") else ""
        for ch in _escape(ln):
            if ch == "*":
                inside = not inside
                if style == "highlight":
                    buf += on_tag if inside else off_tag
            else:
                buf += ch
        out.append(buf)
    return "\\N".join(out)


POP_SCALE, POP_MS = 118, 150


def _word_times(tokens: list[str], e: dict) -> list[tuple[float, float]]:
    """Per-token (start, end) in output seconds: real word timings when they match the text, else spread by length."""
    words = e.get("words") or []
    if words and len(words) == len(tokens):
        return [(float(s), float(en)) for _, s, en in words]
    span = max(0.2, e["end"] - e["start"]) * 0.85  # finish the last word a little before the caption ends
    weights = [max(1.0, _vlen(t)) for t in tokens]
    tot, acc, out = sum(weights), e["start"], []
    for wt in weights:
        d = span * wt / tot
        out.append((acc, acc + d))
        acc += d
    return out


def word_pop_dialogues(e: dict, limit: int, accent: str, fade: bool) -> list[str]:
    """word-pop: the whole line stays on screen; the word being spoken turns accent-coloured and pops."""
    lines = wrap_text(e["text"].replace("*", ""), limit)
    toks = [t for ln in lines for t in ln.split(" ") if t]
    if not toks:
        return []
    times = _word_times(toks, e)
    col = ass_color(accent)[4:]

    def render(active: int) -> str:
        out, idx = [], 0
        for ln in lines:
            parts = []
            for t in ln.split(" "):
                if not t:
                    continue
                et = _escape(t)
                if idx == active:
                    et = (f"{{\\1c&H{col}&\\fscx{POP_SCALE}\\fscy{POP_SCALE}\\t(0,{POP_MS},\\fscx100\\fscy100)}}"
                          f"{et}{{\\1c&HFFFFFF&\\fscx100\\fscy100}}")
                parts.append(et)
                idx += 1
            out.append(" ".join(parts))
        return "\\N".join(out)

    # boundaries: caption start -> each word start -> caption end (each piece shows one active word)
    pieces = []
    if times[0][0] - e["start"] >= 0.05:
        pieces.append((e["start"], times[0][0], -1))
    for i, (ws, _) in enumerate(times):
        a = max(e["start"], ws) if pieces or i else e["start"]
        b = times[i + 1][0] if i + 1 < len(times) else e["end"]
        b = min(max(b, a), e["end"])
        if _t(b) != _t(a):  # zero-length lines (same centisecond) make libass drop the caption
            pieces.append((a, b, i))
    out = []
    for j, (a, b, i) in enumerate(pieces):
        tag = ""
        if fade and j == 0:
            tag = "{\\fad(%d,0)}" % min(120, int((b - a) * 1000))
        elif fade and j == len(pieces) - 1:
            tag = "{\\fad(0,%d)}" % min(100, int((b - a) * 1000))
        out.append(f"Dialogue: 0,{_t(a)},{_t(b)},Default,,0,0,0,,{tag}{render(i)}")
    return out


def _t(sec: float) -> str:
    sec = max(0.0, sec)
    cs = int(round(sec * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_ass(events: list[dict], w: int, h: int, settings: dict, family: str | None = None,
              extra_lines: list[str] | None = None, fade: bool = True) -> tuple[str, dict]:
    """events: [{start, end, text}] in output seconds. Returns (ass_text, meta)."""
    style = settings.get("caption_style") or "basic"
    if style not in STYLES:
        style = "basic"
    size_key = settings.get("caption_size") or "M"
    accent = settings.get("accent_color") or DEFAULT_ACCENT
    pos = settings.get("caption_position") or "bottom"
    fam, bold = resolve_font(settings.get("font"))
    if family:
        fam = family
        bold = bold if family.lower() not in SINGLE_WEIGHT else 0
    fs = round(min(w, h) * 0.066 * SIZE_MULT.get(size_key, 1.0))
    vertical = h > w
    if pos == "top":
        align, mv = 8, round(h * (0.13 if vertical else 0.07))
    elif pos == "center":
        align, mv = 5, 0
    else:
        align, mv = 2, round(h * (0.18 if vertical else 0.08))
    ml = round(w * 0.07)
    white = ass_color("#FFFFFF")
    if style == "box":
        border, outline, shadow = 3, max(4, round(fs * 0.28)), 0
        oc, bc = "&H4D000000", "&H4D000000"
    else:
        border, outline, shadow = 1, max(2, round(fs * 0.07)), max(1, round(fs * 0.04))
        oc, bc = "&H00000000", "&H96000000"
    head = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "YCbCr Matrix: TV.709", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{fam},{fs},{white},{white},{oc},{bc},{bold},0,0,0,100,100,0,0,{border},{outline},{shadow},{align},{ml},{ml},{mv},1",
        f"Style: Label,{fallback_family()},{round(fs * 0.5)},{white},{white},&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,2,1,7,30,30,30,1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    limit = wrap_limit(w, h, size_key)
    body = []
    for e in events:
        txt = (e.get("text") or "").strip()
        if not txt or e["end"] - e["start"] < 0.2:
            continue
        if style == "word-pop":
            body += word_pop_dialogues(e, limit, accent, fade)
            continue
        fad = "{\\fad(150,100)}" if fade else ""
        body.append(f"Dialogue: 0,{_t(e['start'])},{_t(e['end'])},Default,,0,0,0,,{fad}{to_ass_text(txt, limit, style, accent)}")
    body += extra_lines or []
    meta = {"family": fam, "bold": bold, "font_size": fs, "style": style, "position": pos,
            "wrap_chars": limit, "accent": accent, "events": len(body)}
    return "\n".join(head + body) + "\n", meta


def font_preflight(work: Path, w: int, h: int, settings: dict, sample_text: str, family: str | None = None) -> dict:
    """Render one frame with the caption style; report which font libass really used."""
    ass, meta = build_ass([{"start": 0, "end": 1, "text": sample_text or "가나다 ABC 123"}], w, h, settings, family, fade=False)
    p = work / "_fontcheck.ass"
    p.write_text(ass, encoding="utf-8")
    r = run(["ffmpeg", "-hide_banner", "-v", "verbose", "-f", "lavfi", "-i", f"color=c=black:s={w}x{h}:d=1",
             "-vf", "subtitles=_fontcheck.ass:fontsdir=_fonts", "-frames:v", "1", "-f", "null", "-"], cwd=work)
    p.unlink(missing_ok=True)
    return check_fonts(r.stderr, meta["family"])


# ---------------------------------------------------------------- preview CLI
def preview(a) -> int:
    need("ffmpeg")
    proj = Project(a.project)
    clips = proj.clips()
    if not clips:
        fail("원본 폴더에 영상이 없습니다.")
    s = dict(proj.settings)
    if a.style:
        s["caption_style"] = a.style
    if a.position:
        s["caption_position"] = a.position
    if a.accent:
        s["accent_color"] = a.accent
    if a.size:
        s["caption_size"] = a.size
    info = media_info(clips[0])
    w, h = output_size(s.get("aspect", "9:16"), info)
    prepare_fonts(proj)
    pdir = proj.work / "_preview"
    pdir.mkdir(exist_ok=True)
    t = round((info.get("duration") or 3) / 3, 2)
    run(["ffmpeg", "-hide_banner", "-y", "-ss", str(t), "-i", str(clips[0]), "-frames:v", "1",
         "-filter_complex", fit_filter(s.get("fit", "fill"), w, h, "0:v", "v"), "-map", "[v]", "_preview/base.png"], cwd=proj.work)
    fonts = [f.strip() for f in (a.fonts or "").split(",") if f.strip()] or [resolve_font(s.get("font"))[0]]
    text = a.text or "자막 미리보기, *강조 단어*는 이렇게 보여요"
    ev = {"start": 0, "end": 5, "text": text}
    if s.get("caption_style") == "word-pop":  # show the frame where a middle word is popping
        toks = [t for ln in wrap_text(text.replace("*", ""), wrap_limit(w, h, s.get("caption_size") or "M"))
                for t in ln.split(" ") if t]
        times = _word_times(toks, ev)
        shift = times[len(toks) // 2][0] + POP_MS / 1000 * 0.4
        ev = {"start": -shift, "end": 5, "text": text,
              "words": [[t, a_ - shift, b_ - shift] for t, (a_, b_) in zip(toks, times)]}
    results, pngs = [], []
    for i, fam in enumerate(fonts, 1):
        ss = dict(s)
        ss["font"] = {"family": fam, "weight": (s.get("font") or {}).get("weight", "Bold")}
        chk, sub = None, None
        for attempt in (fam, fallback_family()):
            note = "" if attempt == fam else f" (없음 → {attempt})"
            label = f"Dialogue: 1,0:00:00.00,0:00:05.00,Label,,0,0,0,,{i}. {fam}{note}"
            ass, meta = build_ass([ev], w, h, ss, family=attempt if note else None,
                                  extra_lines=[label], fade=False)
            (pdir / f"p{i}.ass").write_text(ass, encoding="utf-8")
            r = run(["ffmpeg", "-hide_banner", "-y", "-v", "verbose", "-loop", "1", "-t", "1", "-i", "_preview/base.png",
                     "-vf", f"subtitles=_preview/p{i}.ass:fontsdir=_fonts", "-frames:v", "1", f"_preview/p{i}.png"], cwd=proj.work)
            sub = check_fonts(r.stderr, meta["family"])
            if chk is None:
                chk = sub
            if sub["status"] != "fallback":
                break
        results.append({"no": i, "font": fam, **chk, "shown_with": meta["family"]})
        pngs.append(f"_preview/p{i}.png")
    # side by side, each scaled to 960 tall (or 540 tall for landscape)
    th = 960 if h >= w else 540
    inputs, chain = [], []
    for i, p in enumerate(pngs):
        inputs += ["-i", p]
        chain.append(f"[{i}:v]scale=-2:{th}[s{i}]")
    if len(pngs) > 1:
        stack = "".join(f"[s{i}]" for i in range(len(pngs))) + f"hstack=inputs={len(pngs)}[o]"
    else:
        stack = "[s0]null[o]"
    out_name = "미리보기_자막.png"
    run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", ";".join(chain + [stack]), "-map", "[o]",
         "-frames:v", "1", "_preview/out.png"], cwd=proj.work)
    final = proj.work / out_name
    final.unlink(missing_ok=True)
    (proj.work / "_preview" / "out.png").replace(final)
    out_json({"ok": True, "preview": str(final), "style": s.get("caption_style"), "fonts": results,
              "note": "status=fallback 이면 그 폰트가 없어 대체된 것"})
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("preview")
    p.add_argument("--project", required=True)
    p.add_argument("--fonts")
    p.add_argument("--style", choices=STYLES)
    p.add_argument("--position", choices=("bottom", "center", "top"))
    p.add_argument("--text")
    p.add_argument("--accent")
    p.add_argument("--size", choices=tuple(SIZE_MULT))
    a = ap.parse_args()
    return preview(a)


if __name__ == "__main__":
    raise SystemExit(main())
