"""auto-video-edit: create (or reopen) a project workspace.

Usage:
  python make_workspace.py --name "My Project" [--root "D:\\Videos"]

Prints one JSON object. Never overwrites an existing project.json.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

FOLDERS = [
    ("원본", "편집할 영상을 넣는 곳. 이 폴더의 파일은 읽기만 하고 수정하지 않습니다."),
    ("레퍼런스", "따라 하고 싶은 스타일의 영상. 유튜브·인스타 링크는 채팅으로 주세요."),
    ("음악", "배경음 파일(mp3·wav). 쓸 권리가 있는 파일만 넣어 주세요."),
    ("폰트", "쓰고 싶은 폰트 파일(.ttf·.otf). 선택 사항입니다."),
    ("완성본", "완성된 영상이 저장되는 곳."),
    ("작업기록", "중간 파일·실행 기록·검수 이미지. 지워도 완성본에는 영향이 없습니다."),
]

DEFAULT_SETTINGS = {
    "video_type": None,          # "talking" | "clips"
    "aspect": "9:16",            # "9:16" | "16:9" | "1:1" | "source"
    "fit": "fill",               # "fill" | "pad" | "blur"
    "target_length": "source",   # "source" | "60s" | "30s"
    "captions": "auto",          # "auto" | "manual" | "none"
    "font": {"family": "Pretendard", "weight": "Bold", "file": None},
    "caption_style": "basic",    # "basic" | "box" | "highlight" | "word-pop" | "reference"
    "accent_color": None,        # "#RRGGBB"
    "caption_position": "bottom",
    "bgm": None,                 # file name in 음악
    "transition": "cut",         # "cut" | "crossfade"
    "title_card": None,
    "ending_card": None,
    "color_match": None,         # None | {"reference": ..., "strength": 0.6}
}


def documents_dir() -> Path:
    """Real Documents folder (handles OneDrive redirection on Windows)."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            # CSIDL_PERSONAL = 5
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:
            pass
    else:
        # Linux desktops may localize it (e.g. ~/문서); xdg-user-dir knows the real one
        try:
            import subprocess

            r = subprocess.run(["xdg-user-dir", "DOCUMENTS"], capture_output=True, text=True, timeout=5)
            p = Path(r.stdout.strip())
            if r.returncode == 0 and p.is_dir() and p != Path.home():
                return p
        except Exception:
            pass
    return Path.home() / "Documents"


def data_dir() -> Path:
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".auto-video-edit"


def load_config() -> dict:
    p = data_dir() / "config.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_config(cfg: dict) -> None:
    d = data_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def safe_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().rstrip(".")
    return name or "새프로젝트"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, help="프로젝트 이름")
    ap.add_argument("--root", help="프로젝트들을 담을 상위 폴더 (기본: 지난번 위치 또는 문서\\영상편집)")
    args = ap.parse_args()

    cfg = load_config()
    root = Path(args.root) if args.root else Path(cfg.get("workspace_root") or (documents_dir() / "영상편집"))
    project = root / safe_name(args.name)
    existed = (project / "project.json").exists()

    created = []
    for folder, _ in FOLDERS:
        p = project / folder
        if not p.exists():
            p.mkdir(parents=True, exist_ok=True)
            created.append(folder)

    readme = project / "폴더안내.txt"
    if not readme.exists():
        readme.write_text(
            "\n".join(f"[{f}] {desc}" for f, desc in FOLDERS) + "\n",
            encoding="utf-8-sig",
        )

    pj = project / "project.json"
    if existed:
        data = json.loads(pj.read_text(encoding="utf-8"))
    else:
        data = {
            "schema": 1,
            "name": args.name,
            "created": dt.datetime.now().isoformat(timespec="seconds"),
            "folders": {f: f for f, _ in FOLDERS},
            "settings": DEFAULT_SETTINGS,
            "references": [],
            "versions": [],
        }
        pj.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    cfg["workspace_root"] = str(root)
    cfg["last_project"] = str(project)
    save_config(cfg)

    out = {
        "project_dir": str(project),
        "existed": existed,
        "created_folders": created,
        "folders": {f: str(project / f) for f, _ in FOLDERS},
        "counts": {
            f: len([x for x in (project / f).iterdir() if x.is_file()]) for f, _ in FOLDERS
        },
        "settings": data.get("settings"),
    }
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
