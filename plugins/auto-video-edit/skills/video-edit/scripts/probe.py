"""auto-video-edit: list the clips in 원본 and (optionally) write a draft edit plan.

Usage:
  python probe.py --project "<project dir>" [--write-plan] [--force]

The draft plan (작업기록/edit_plan.json) has every clip in name order, full length,
and one empty caption per clip for the user to fill in.
"""
import argparse
import json

from common import Project, media_info, out_json, output_size


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--write-plan", action="store_true")
    ap.add_argument("--force", action="store_true", help="overwrite an existing edit_plan.json")
    a = ap.parse_args()

    proj = Project(a.project)
    clips = [media_info(p) for p in proj.clips()]
    music = sorted(p.name for p in proj.music.glob("*") if p.is_file()) if proj.music.exists() else []
    s = proj.settings
    w, h = output_size(s.get("aspect", "9:16"), clips[0] if clips else None)
    total = round(sum(c.get("duration", 0) for c in clips if c.get("ok")), 3)

    warnings = []
    for c in clips:
        if not c.get("ok"):
            warnings.append(f"{c['file']}: 영상으로 읽을 수 없음 ({c.get('error', '')[:120]})")
        elif c["width"] * h != c["height"] * w:
            warnings.append(f"{c['file']}: 화면 비율이 출력({w}x{h})과 다름 → '{s.get('fit', 'fill')}' 방식으로 맞춤")
    (proj.work / "probe.json").write_text(json.dumps(clips, ensure_ascii=False, indent=2), encoding="utf-8")

    plan_path = proj.work / "edit_plan.json"
    plan_written = False
    if a.write_plan and (a.force or not plan_path.exists()):
        plan = {
            "schema": 1,
            "clips": [{"file": c["file"], "in": 0, "out": None} for c in clips if c.get("ok")],
            "captions": [{"clip": i + 1, "text": ""} for i, c in enumerate([c for c in clips if c.get("ok")])],
            "settings": {},
        }
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        plan_written = True

    out_json({
        "ok": True,
        "project_dir": str(proj.root),
        "clip_count": len(clips),
        "total_seconds": total,
        "output_size": f"{w}x{h}",
        "clips": clips,
        "music_files": music,
        "warnings": warnings,
        "plan": str(plan_path),
        "plan_written": plan_written,
        "plan_exists": plan_path.exists(),
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
