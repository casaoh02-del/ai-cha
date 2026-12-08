"""auto-video-edit: follow the reference colour (Lab statistics transfer baked into a 3D LUT).

Usage:
  python color.py match --project "<dir>" [--ref all|<reference name>] [--strength 0.6] [--save]
      -> 작업기록/color/match_<hash>.cube + 작업기록/미리보기_색감.png (원본 | 적용, plus a reference frame)
         --save writes settings.color into edit_plan.json; then run assemble.py to render a new version
  python color.py off --project "<dir>"      # remove the colour match from the plan

Only the footage is graded. Captions, title/ending cards and logos keep their colours.
Pure Python + FFmpeg (no numpy). reference.py must have analysed the references first (작업기록/reference.json).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path

from common import Project, fail, fit_filter, media_info, need, out_json, output_size, run

SAMPLE = 64  # frames are squashed to 64x64 for statistics (aspect does not matter for colour stats)
LUT_SIZE = 33
LUT_VERSION = 2  # bump when the transfer formula changes (LUT files are cached by content)

# ---------------------------------------------------------------- sRGB <-> Lab (D65)
_LIN = [((i / 255) / 12.92) if (i / 255) <= 0.04045 else (((i / 255) + 0.055) / 1.055) ** 2.4 for i in range(256)]
_XN, _ZN = 0.95047, 1.08883


def _f(t: float) -> float:
    return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116


def lin_to_lab(r: float, g: float, b: float) -> tuple[float, float, float]:
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / _XN
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / _ZN
    fx, fy, fz = _f(x), _f(y), _f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def lab_to_srgb(L: float, a: float, b: float) -> tuple[float, float, float]:
    fy = (L + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200

    def inv(f: float) -> float:
        f3 = f ** 3
        return f3 if f3 > 0.008856 else (f - 16 / 116) / 7.787

    x, y, z = _XN * inv(fx), inv(fy), _ZN * inv(fz)
    rl = 3.2404542 * x - 1.5371385 * y - 0.4985314 * z
    gl = -0.9692660 * x + 1.8760108 * y + 0.0415560 * z
    bl = 0.0556434 * x - 0.2040259 * y + 1.0572252 * z

    def gam(v: float) -> float:
        v = min(1.0, max(0.0, v))
        return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055

    return gam(rl), gam(gl), gam(bl)


# ---------------------------------------------------------------- statistics
def grab_frames(path: Path, start: float, dur: float, count: int, lut_rel: str | None = None,
                cwd: Path | None = None) -> list[bytes]:
    """`count` frames spread over [start, start+dur], each SAMPLE x SAMPLE rgb24 (optionally through a LUT)."""
    need("ffmpeg")
    count = max(1, count)
    fps = count / max(0.2, dur)
    grade = f"lut3d=file={lut_rel}:interp=tetrahedral," if lut_rel else ""
    cmd = ["ffmpeg", "-hide_banner", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(path),
           "-vf", f"fps={fps:.5f},{grade}scale={SAMPLE}:{SAMPLE}:flags=area,format=rgb24", "-frames:v", str(count),
           "-f", "rawvideo", "-"]
    r = subprocess.run(cmd, capture_output=True, cwd=str(cwd) if cwd else None)
    if r.returncode != 0:
        fail(f"영상에서 장면을 뽑지 못했습니다: {path.name}", stderr_tail=(r.stderr or b"").decode("utf-8", "replace")[-800:])
    size = SAMPLE * SAMPLE * 3
    data = r.stdout
    return [data[i:i + size] for i in range(0, len(data) - size + 1, size)]


def lab_stats(frames: list[bytes], skip_dark: bool = True) -> dict | None:
    """Mean/std of L, a, b, mean chroma and L percentiles. Near-black frames (fades, black inserts) are skipped."""
    n = sL = sa = sb = qL = qa = qb = sc = 0.0
    hist = [0] * 101
    used = 0
    step = 2  # every 2nd pixel is plenty
    for fr in frames:
        px = []
        for i in range(0, len(fr), 3 * step):
            px.append(lin_to_lab(_LIN[fr[i]], _LIN[fr[i + 1]], _LIN[fr[i + 2]]))
        if not px:
            continue
        if skip_dark and sum(p[0] for p in px) / len(px) < 6:
            continue
        used += 1
        for L, a, b in px:
            n += 1
            sL += L; sa += a; sb += b
            qL += L * L; qa += a * a; qb += b * b
            sc += math.hypot(a, b)
            hist[min(100, max(0, int(L)))] += 1
    if not n:
        return None

    def pct(p: float) -> int:
        k, acc = p * n, 0
        for i, c in enumerate(hist):
            acc += c
            if acc >= k:
                return i
        return 100

    mL, ma, mb = sL / n, sa / n, sb / n
    return {"L_mean": round(mL, 2), "a_mean": round(ma, 2), "b_mean": round(mb, 2),
            "L_std": round(math.sqrt(max(0, qL / n - mL * mL)), 2),
            "a_std": round(math.sqrt(max(0, qa / n - ma * ma)), 2),
            "b_std": round(math.sqrt(max(0, qb / n - mb * mb)), 2),
            "chroma_mean": round(sc / n, 2), "L_p05": pct(0.05), "L_p50": pct(0.5), "L_p95": pct(0.95),
            "frames_used": used, "pixels": int(n)}


def merge_stats(items: list[dict]) -> dict | None:
    """Pixel-weighted combination of several stats (pooled std)."""
    items = [s for s in items if s]
    if not items:
        return None
    n = sum(s["pixels"] for s in items)
    out = {"pixels": n, "frames_used": sum(s["frames_used"] for s in items)}
    for ch in ("L", "a", "b"):
        m = sum(s[f"{ch}_mean"] * s["pixels"] for s in items) / n
        v = sum((s[f"{ch}_std"] ** 2 + (s[f"{ch}_mean"] - m) ** 2) * s["pixels"] for s in items) / n
        out[f"{ch}_mean"], out[f"{ch}_std"] = round(m, 2), round(math.sqrt(v), 2)
    out["chroma_mean"] = round(sum(s["chroma_mean"] * s["pixels"] for s in items) / n, 2)
    for k in ("L_p05", "L_p50", "L_p95"):
        out[k] = round(sum(s[k] * s["pixels"] for s in items) / n)
    return out


def describe(s: dict | None) -> dict:
    """Plain-language words for a colour summary."""
    if not s:
        return {}
    L, sd, c, a, b = s["L_mean"], s["L_std"], s["chroma_mean"], s["a_mean"], s["b_mean"]
    bright = "어두운 편" if L < 35 else ("밝은 편" if L > 60 else "중간 밝기")
    contrast = "부드러움(대비 낮음)" if sd < 15 else ("강함(대비 높음)" if sd > 25 else "보통 대비")
    sat = "차분함(채도 낮음)" if c < 12 else ("쨍함(채도 높음)" if c > 25 else "보통 채도")
    if b > 10:
        temp = "따뜻함(노란 기)"
    elif b > 3:
        temp = "약간 따뜻함"
    elif b < -4:
        temp = "차가움(푸른 기)"
    elif b < -1.5:
        temp = "약간 차가움"
    else:
        temp = "중립"
    tint = "붉은 기" if a > 6 else ("초록 기" if a < -4 else "")
    blacks = "검정이 들뜬(필름 느낌)" if s.get("L_p05", 0) > 12 else ""
    return {"밝기": bright, "대비": contrast, "채도": sat, "색온도": temp + (f", {tint}" if tint else ""),
            **({"검정": blacks} if blacks else {})}


# ---------------------------------------------------------------- transfer -> LUT
def transfer_params(src: dict, ref: dict, strength: float) -> dict:
    def ratio(r: float, s: float, lo: float, hi: float) -> float:
        return min(hi, max(lo, r / max(0.5, s)))

    p = {"strength": strength}
    for ch, lo, hi, cap in (("L", 0.75, 1.35, 15.0), ("a", 0.6, 1.6, 12.0), ("b", 0.6, 1.6, 12.0)):
        p[ch] = {"ms": src[f"{ch}_mean"], "mr": src[f"{ch}_mean"] + max(-cap, min(cap, ref[f"{ch}_mean"] - src[f"{ch}_mean"])),
                 "k": ratio(ref[f"{ch}_std"], src[f"{ch}_std"], lo, hi)}
    return p


def apply_params(L: float, a: float, b: float, p: dict) -> tuple[float, float, float]:
    s = p["strength"]
    out = []
    for v, ch in ((L, "L"), (a, "a"), (b, "b")):
        q = p[ch]
        t = q["mr"] + (v - q["ms"]) * q["k"]
        out.append(v + s * (t - v))
    # keep pure black and white anchored so the grade does not wash out or clip the ends
    w = min(1.0, max(0.0, L / 6)) * min(1.0, max(0.0, (100 - L) / 6))
    # strongly coloured areas (products, logos, brand reds) move less in hue, so a red bottle does not turn orange
    wc = w * max(0.3, 1 - math.hypot(a, b) / 50)
    return L + (out[0] - L) * w, a + (out[1] - a) * wc, b + (out[2] - b) * wc


def write_cube(path: Path, p: dict) -> None:
    lines = [f"TITLE \"auto-video-edit colour match\"", f"LUT_3D_SIZE {LUT_SIZE}", "DOMAIN_MIN 0 0 0", "DOMAIN_MAX 1 1 1"]
    grid = [i / (LUT_SIZE - 1) for i in range(LUT_SIZE)]
    lin = [((v / 12.92) if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in grid]
    for bi in range(LUT_SIZE):          # .cube order: red changes fastest
        for gi in range(LUT_SIZE):
            for ri in range(LUT_SIZE):
                L, a, b = lin_to_lab(lin[ri], lin[gi], lin[bi])
                r, g, bb = lab_to_srgb(*apply_params(L, a, b, p))
                lines.append(f"{r:.6f} {g:.6f} {bb:.6f}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


# ---------------------------------------------------------------- project helpers
def load_plan(proj: Project) -> tuple[Path, dict]:
    p = proj.work / "edit_plan.json"
    if not p.exists():
        fail("편집 계획(edit_plan.json)이 없습니다. 먼저 편집을 한 번 만드세요.")
    return p, json.loads(p.read_text(encoding="utf-8"))


def footage_stats(proj: Project, plan: dict, lut_rel: str | None = None) -> tuple[dict, list[tuple[Path, float]]]:
    """Colour stats of the clips used in the plan (their in/out ranges), plus sample points for the preview."""
    stats, picks = [], []
    clips = plan.get("clips", [])
    per = max(3, min(10, 40 // max(1, len(clips))))
    for c in clips:
        src = proj.src / c["file"]
        info = media_info(src)
        t_in = float(c.get("in") or 0)
        t_out = float(c["out"]) if c.get("out") not in (None, "") else info["duration"]
        dur = max(0.2, min(t_out, info["duration"]) - t_in)
        stats.append(lab_stats(grab_frames(src, t_in, dur, per, lut_rel, proj.work)))
        picks.append((src, t_in + dur / 2))
    st = merge_stats(stats)
    if not st:
        fail("편집에 쓴 클립에서 색 정보를 읽지 못했습니다(장면이 모두 검은색일 수 있음).")
    return st, picks


def cmd_match(a) -> int:
    proj = Project(a.project)
    plan_p, plan = load_plan(proj)
    rp = proj.work / "reference.json"
    if not rp.exists():
        fail("레퍼런스 분석 결과가 없습니다. 먼저 reference.py로 레퍼런스를 분석하세요.")
    refdata = json.loads(rp.read_text(encoding="utf-8"))
    refs = [r for r in refdata.get("references", []) if r.get("color")]
    if a.ref and a.ref != "all":
        refs = [r for r in refs if a.ref in (r.get("name") or "")]
    if not refs:
        fail(f"색 정보가 있는 레퍼런스를 찾지 못했습니다: {a.ref}")
    ref = merge_stats([r["color"] for r in refs])
    src, picks = footage_stats(proj, plan)
    strength = max(0.0, min(1.0, a.strength))
    params = transfer_params(src, ref, strength)
    key = hashlib.sha1(json.dumps([params, [r.get("name") for r in refs], LUT_VERSION], sort_keys=True).encode()).hexdigest()[:10]
    lut_rel = f"color/match_{key}.cube"
    lut = proj.work / lut_rel
    if not lut.exists():
        write_cube(lut, params)

    # preview: rows of [원본 | 적용] for up to 3 clips, plus one reference frame on the right
    s = {**proj.settings, **(plan.get("settings") or {})}
    first = media_info(picks[0][0])
    w, h = output_size(s.get("aspect") or "9:16", first)
    fit = s.get("fit") or "fill"
    pv = proj.work / "_preview"
    pv.mkdir(exist_ok=True)
    th = 640 if h >= w else 360
    rows = []
    sel = picks if len(picks) <= 3 else [picks[0], picks[len(picks) // 2], picks[-1]]
    for i, (path, t) in enumerate(sel):
        run(["ffmpeg", "-hide_banner", "-y", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1", "-filter_complex",
             fit_filter(fit, w, h, "0:v", "f") + f";[f]split[o][c];[c]lut3d=file={lut_rel}:interp=tetrahedral[g];"
             f"[o]scale=-2:{th}[o2];[g]scale=-2:{th}[g2];[o2][g2]hstack=inputs=2[r]",
             "-map", "[r]", f"_preview/color_row{i}.png"], cwd=proj.work)
        rows.append(f"_preview/color_row{i}.png")
    inputs, chain = [], []
    for i, r in enumerate(rows):
        inputs += ["-i", r]
    stack = "".join(f"[{i}:v]" for i in range(len(rows))) + (f"vstack=inputs={len(rows)}[v]" if len(rows) > 1 else "null[v]")
    graph = stack
    ref_file = next((Path(r["still"]) for r in refs if r.get("still") and Path(r["still"]).exists()), None)
    if ref_file:
        inputs += ["-i", str(ref_file)]
        k = len(rows)
        H = th * len(rows)
        graph += (f";[{k}:v]scale=-2:{th}:force_original_aspect_ratio=decrease,"
                  f"pad=iw+8:{H}:8:0:color=white[rf];[v][rf]hstack=inputs=2[out]")
    else:
        graph += ";[v]null[out]"
    run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", graph, "-map", "[out]", "-frames:v", "1",
         "_preview/color_out.png"], cwd=proj.work)
    final = proj.work / "미리보기_색감.png"
    final.unlink(missing_ok=True)
    (pv / "color_out.png").replace(final)

    after, _ = footage_stats(proj, plan, lut_rel)  # measured through the LUT
    res = {"ok": True, "lut": str(lut), "lut_rel": lut_rel, "strength": strength,
           "references": [r.get("name") for r in refs], "preview": str(final),
           "preview_note": "왼쪽 = 지금 편집, 가운데 = 레퍼런스 색감 적용, 오른쪽 = 레퍼런스 장면" if ref_file else "왼쪽 = 지금, 오른쪽 = 적용",
           "now": describe(src), "after": describe(after), "reference": describe(ref),
           "numbers": {"now": src, "after": after, "reference": ref, "params": params}}
    if a.save:
        plan.setdefault("settings", {})["color"] = {"lut": lut_rel, "strength": strength,
                                                    "references": [r.get("name") for r in refs]}
        plan_p.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        res["saved"] = "edit_plan.json settings.color에 저장함. assemble.py를 실행하면 색감이 적용된 새 버전이 나옴"
    out_json(res)
    return 0


def cmd_off(a) -> int:
    proj = Project(a.project)
    plan_p, plan = load_plan(proj)
    had = (plan.get("settings") or {}).pop("color", None)
    plan_p.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    out_json({"ok": True, "removed": bool(had)})
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("match")
    m.add_argument("--project", required=True)
    m.add_argument("--ref", default="all")
    m.add_argument("--strength", type=float, default=0.6)
    m.add_argument("--save", action="store_true")
    o = sub.add_parser("off")
    o.add_argument("--project", required=True)
    a = ap.parse_args()
    return cmd_match(a) if a.cmd == "match" else cmd_off(a)


if __name__ == "__main__":
    raise SystemExit(main())
