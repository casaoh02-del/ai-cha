"""auto-video-edit: title / ending cards rendered with HyperFrames (HTML -> video).

Library use (from assemble.py): render_card(proj, kind, spec, w, h, settings) -> Path
CLI (preview a card over the first clip before rendering the whole video):
  python cards.py preview --project "<dir>" --kind title|ending [--text "..."] [--sub "..."]
                          [--mode overlay|card] [--style clean|box] [--seconds 2.5] [--logo "<file>"]
  (without --text it uses settings.title_card / settings.ending_card from the plan or project)

spec (settings.title_card / settings.ending_card), a string means just the text:
  {"text": "올겨울, 집요한 선물", "sub": "BRAND", "seconds": 2.5,
   "mode": "overlay" | "card",      # overlay = over the footage (transparent), card = its own full-screen shot
   "style": "clean" | "box",        # box = accent-coloured box behind the main text
   "bg": "#111111",                 # card mode background
   "logo": "원본/logo.png"}          # ending card logo, a path relative to the project folder
Defaults: title = overlay 2.5 s, ending = card 3.0 s.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import shutil
import subprocess
from pathlib import Path

from captions import DEFAULT_ACCENT, fallback_family, resolve_font
from common import (FONT_EXT, Project, fail, fit_filter, media_info, need, out_json, output_size,
                    prepare_fonts, run)

HF_VERSION = os.environ.get("AVE_HYPERFRAMES_VERSION", "0.10.22")
GSAP = "https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"


def normalize_spec(kind: str, spec) -> dict | None:
    if not spec:
        return None
    if isinstance(spec, str):
        spec = {"text": spec}
    d = {"text": "", "sub": "", "seconds": 2.5 if kind == "title" else 3.0,
         "mode": "overlay" if kind == "title" else "card", "style": "clean", "bg": "#111111", "logo": None}
    d.update({k: v for k, v in spec.items() if v is not None})
    d["seconds"] = max(1.0, min(8.0, float(d["seconds"])))
    if d["mode"] not in ("overlay", "card"):
        d["mode"] = "overlay"
    if not (d["text"] or d["sub"] or d["logo"]):
        return None
    return d


def _norm(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


def find_font_file(fonts_dir: Path, family: str, bold: int) -> Path | None:
    """Pick a font file in 작업기록/_fonts for a family name (+ Bold flag)."""
    fam = _norm(family)
    files = [f for f in fonts_dir.iterdir() if f.suffix.lower() in FONT_EXT] if fonts_dir.exists() else []
    cands = [f for f in files if _norm(f.stem).startswith(fam) or fam.startswith(_norm(f.stem).split("regular")[0] or "§")]
    if not cands:
        return None
    want = "bold" if bold else "regular"
    for f in cands:
        if _norm(f.stem).endswith(want) and not (want == "bold" and ("semibold" in _norm(f.stem) or "extrabold" in _norm(f.stem))):
            return f
    return sorted(cands, key=lambda f: len(f.stem))[0]


def _lines(text: str) -> str:
    return "<br>".join(html.escape(t) for t in str(text).replace("\\n", "\n").split("\n"))


def build_html(kind: str, d: dict, w: int, h: int, font_css: str, family_css: str, accent: str,
               logo_name: str | None) -> str:
    dur = d["seconds"]
    overlay = d["mode"] == "overlay"
    base = min(w, h)
    big = round(base * (0.085 if kind == "title" else 0.075))
    small = round(base * 0.042)
    vertical = h > w
    # title overlay sits in the upper-middle (captions live at the bottom); cards are centred
    top = "34%" if (kind == "title" and overlay and vertical) else "50%"
    bg = "transparent" if overlay else d["bg"]
    scrim = ("radial-gradient(ellipse 70% 38% at 50% " + top + ", rgba(0,0,0,0.42), rgba(0,0,0,0) 72%)") if overlay else "none"
    box = d["style"] == "box"
    main_style = (f"background:{accent};color:#111;padding:0.12em 0.42em;border-radius:0.12em;" if box else "")
    out_t = max(0.0, dur - 0.45)
    fade_out = (f'tl.to("#c-wrap", {{ opacity: 0, duration: 0.4, ease: "power2.in" }}, {out_t:.2f});'
                if (kind == "title" and overlay) else "")
    logo_html = (f'<img id="c-logo" src="assets/{html.escape(logo_name)}" alt="">' if logo_name else "")
    return f"""<!doctype html>
<html lang="ko">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={w}, height={h}" />
    <script src="{GSAP}"></script>
    <style>
      {font_css}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ margin: 0; width: {w}px; height: {h}px; overflow: hidden; background: {bg}; }}
      #root {{ position: relative; width: 100%; height: 100%; font-family: {family_css}; }}
      #c-scrim {{ position: absolute; inset: 0; background: {scrim}; }}
      #c-wrap {{ position: absolute; left: 50%; top: {top}; transform: translate(-50%, -50%);
                width: 86%; text-align: center; color: #fff; word-break: keep-all; }}
      #c-logo {{ display: block; margin: 0 auto {round(base * 0.05)}px; max-width: {round(w * 0.42)}px;
                max-height: {round(h * 0.16)}px; object-fit: contain; }}
      #c-line {{ width: {round(base * 0.06)}px; height: {max(3, round(base * 0.004))}px; background: {accent};
                margin: 0 auto {round(base * 0.03)}px; }}
      #c-main {{ display: inline-block; font-size: {big}px; font-weight: 700; line-height: 1.22;
                letter-spacing: -0.02em; text-shadow: 0 {round(base*0.004)}px {round(base*0.02)}px rgba(0,0,0,{0.35 if overlay else 0}); {main_style} }}
      #c-sub {{ margin-top: {round(base * 0.028)}px; font-size: {small}px; font-weight: 400; letter-spacing: 0.04em;
               opacity: 0.88; text-shadow: 0 1px {round(base*0.012)}px rgba(0,0,0,{0.4 if overlay else 0}); }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{dur}" data-width="{w}" data-height="{h}">
      <div id="c-scrim" class="clip" data-start="0" data-duration="{dur}" data-track-index="0"></div>
      <div id="c-wrap" class="clip" data-start="0" data-duration="{dur}" data-track-index="1">
        {logo_html}
        <div id="c-line"></div>
        <div><span id="c-main">{_lines(d["text"])}</span></div>
        {f'<div id="c-sub">{_lines(d["sub"])}</div>' if d["sub"] else ""}
      </div>
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
      tl.fromTo("#c-scrim", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.5, ease: "power1.out" }}, 0);
      tl.fromTo("#c-line", {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.45, ease: "power3.out" }}, 0.05);
      {'tl.fromTo("#c-logo", { opacity: 0, y: 20 }, { opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }, 0);' if logo_name else ""}
      tl.fromTo("#c-main", {{ opacity: 0, y: {round(base*0.03)}, filter: "blur(6px)" }},
                {{ opacity: 1, y: 0, filter: "blur(0px)", duration: 0.55, ease: "power3.out" }}, 0.12);
      {'tl.fromTo("#c-sub", { opacity: 0, y: 12 }, { opacity: 0.88, y: 0, duration: 0.5, ease: "power2.out" }, 0.32);' if d["sub"] else ""}
      {fade_out}
      {'tl.to("#c-scrim", { opacity: 0, duration: 0.4 }, ' + f'{out_t:.2f}' + ');' if (kind == "title" and overlay) else ""}
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""


def render_card(proj: Project, kind: str, d: dict, w: int, h: int, settings: dict) -> dict:
    need("ffmpeg")
    npx = shutil.which("npx")
    if not npx:
        fail("npx(Node.js)를 찾을 수 없습니다. 1단계에서 node 항목을 설치하세요.")
    fonts_dir = prepare_fonts(proj)
    family, bold = resolve_font(settings.get("font"))
    accent = settings.get("accent_color") or DEFAULT_ACCENT
    logo_src = None
    if d.get("logo"):
        logo_src = (proj.root / d["logo"]) if not Path(d["logo"]).is_absolute() else Path(d["logo"])
        if not logo_src.exists():
            fail(f"로고 파일이 없습니다: {d['logo']}")
    key = hashlib.sha1(json.dumps([kind, d, w, h, family, bold, accent, HF_VERSION, 1,
                                   logo_src.stat().st_size if logo_src else 0], ensure_ascii=False).encode()).hexdigest()[:12]
    cdir = proj.work / "_cards" / f"{kind}_{key}"
    ext = "mov" if d["mode"] == "overlay" else "mp4"
    out = cdir / f"{kind}.{ext}"
    result = {"kind": kind, "file": str(out), "mode": d["mode"], "seconds": d["seconds"], "font": family}
    saved = cdir / "card.json"
    if out.exists() and out.stat().st_size > 1000 and saved.exists():
        return {**json.loads(saved.read_text(encoding="utf-8")), "file": str(out)}
    (cdir / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
    ff = find_font_file(fonts_dir, family, bold)
    if ff:
        shutil.copy2(ff, cdir / "assets" / "fonts" / ff.name)
        font_css = (f"@font-face {{ font-family: 'CardFont'; src: url('assets/fonts/{ff.name}'); font-weight: 100 900; }}\n"
                    f"      @font-face {{ font-family: 'CardFallback'; src: local('{fallback_family()}'); }}")
        result["font_file"] = ff.name
    else:  # an installed font (by name) or a missing one -> the system draws it, Malgun Gothic as fallback
        font_css = (f"@font-face {{ font-family: 'CardFont'; src: local('{family}'); }}\n"
                    f"      @font-face {{ font-family: 'CardFallback'; src: local('{fallback_family()}'); }}")
        result["font_file"] = None
        result["font_note"] = "폰트 파일을 못 찾아 PC 설치 폰트 이름으로 그림(없으면 맑은 고딕)"
    logo_name = None
    if logo_src:
        logo_name = "logo" + logo_src.suffix.lower()
        shutil.copy2(logo_src, cdir / "assets" / logo_name)
    (cdir / "index.html").write_text(build_html(kind, d, w, h, font_css, "'CardFont', 'CardFallback', sans-serif",
                                                accent, logo_name), encoding="utf-8")
    (cdir / "hyperframes.json").write_text(json.dumps({"paths": {"assets": "assets"}, "media": {"autoProxy": True}}), encoding="utf-8")
    (cdir / "meta.json").write_text(json.dumps({"id": f"card-{kind}", "name": f"card-{kind}"}), encoding="utf-8")
    env = {**os.environ, "DO_NOT_TRACK": "1", "HYPERFRAMES_NO_UPDATE_CHECK": "1"}
    cmd = [npx, "-y", f"hyperframes@{HF_VERSION}", "render", "--format", ext, "--quality", "looks",
           "--fps", "30", "--quiet", "-o", f"{kind}.{ext}"]
    r = subprocess.run(cmd, cwd=str(cdir), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    (cdir / "render.log").write_text((r.stdout or "") + "\n" + (r.stderr or ""), encoding="utf-8")
    if r.returncode != 0 or not out.exists():
        tail = "\n".join(((r.stderr or "") + (r.stdout or "")).strip().splitlines()[-15:])
        fail(f"HyperFrames로 {kind} 카드를 렌더하지 못했습니다.", command=" ".join(cmd), log=str(cdir / "render.log"), tail=tail)
    info = media_info(out)
    result["rendered_seconds"] = info.get("duration")
    saved.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def preview(a) -> int:
    proj = Project(a.project)
    plan_p = proj.work / "edit_plan.json"
    plan_s = json.loads(plan_p.read_text(encoding="utf-8")).get("settings", {}) if plan_p.exists() else {}
    s = {**proj.settings, **plan_s}
    key = "title_card" if a.kind == "title" else "ending_card"
    spec = dict(normalize_spec(a.kind, s.get(key)) or {})
    for k in ("text", "sub", "mode", "style", "seconds", "logo", "bg"):
        v = getattr(a, k, None)
        if v is not None:
            spec[k] = v
    d = normalize_spec(a.kind, spec)
    if not d:
        fail("카드 문구가 없습니다. --text 를 주거나 설정에 title_card/ending_card 를 넣으세요.")
    clips = proj.clips()
    first = media_info(clips[0]) if clips else None
    w, h = output_size(s.get("aspect") or "9:16", first)
    res = render_card(proj, a.kind, d, w, h, s)
    t = round(d["seconds"] * 0.6, 2)
    png = proj.work / f"미리보기_{'타이틀' if a.kind == 'title' else '엔딩'}카드.png"
    tmp = proj.work / "_cards" / "_preview.png"
    if d["mode"] == "overlay" and clips:
        run(["ffmpeg", "-hide_banner", "-y", "-ss", str(min(t, (first or {}).get("duration", 1) / 2)), "-i", str(clips[0]),
             "-ss", str(t), "-i", res["file"], "-filter_complex",
             fit_filter(s.get("fit") or "fill", w, h, "0:v", "bg") + ";[bg][1:v]overlay=0:0[o]",
             "-map", "[o]", "-frames:v", "1", str(tmp)])
    else:
        run(["ffmpeg", "-hide_banner", "-y", "-ss", str(t), "-i", res["file"], "-frames:v", "1", str(tmp)])
    tmp.replace(png)
    out_json({"ok": True, "preview": str(png), **res})
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("preview")
    p.add_argument("--project", required=True)
    p.add_argument("--kind", choices=("title", "ending"), required=True)
    p.add_argument("--text")
    p.add_argument("--sub")
    p.add_argument("--mode", choices=("overlay", "card"))
    p.add_argument("--style", choices=("clean", "box"))
    p.add_argument("--seconds", type=float)
    p.add_argument("--logo")
    p.add_argument("--bg")
    a = ap.parse_args()
    return preview(a)


if __name__ == "__main__":
    raise SystemExit(main())
