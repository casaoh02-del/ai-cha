"""auto-video-edit: shared helpers (paths, project, ffmpeg/ffprobe, fonts, sizes)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
FONT_EXT = {".ttf", ".otf", ".ttc"}
FPS = 30

ASPECTS = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
}

os.environ.setdefault("DO_NOT_TRACK", "1")
IS_WINDOWS = os.name == "nt"

if not IS_WINDOWS:
    # install_linux.sh puts node/npx and yt-dlp in ~/.local/bin, which a non-login shell may not have on PATH
    _local_bin = str(Path.home() / ".local" / "bin")
    if Path(_local_bin).is_dir() and _local_bin not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = _local_bin + os.pathsep + os.environ.get("PATH", "")


def out_json(obj) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def fail(msg: str, **extra) -> None:
    out_json({"ok": False, "error": msg, **extra})
    sys.exit(1)


def data_dir() -> Path:
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".auto-video-edit"


def natural_key(p: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


# ---------------------------------------------------------------- project
class Project:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        pj = self.root / "project.json"
        if not pj.exists():
            fail(f"project.json이 없습니다: {pj}  (먼저 make_workspace.py로 작업 폴더를 만드세요)")
        self.data = json.loads(pj.read_text(encoding="utf-8"))
        f = self.data.get("folders", {})
        self.src = self.root / f.get("원본", "원본")
        self.ref = self.root / f.get("레퍼런스", "레퍼런스")
        self.music = self.root / f.get("음악", "음악")
        self.fonts = self.root / f.get("폰트", "폰트")
        self.out = self.root / f.get("완성본", "완성본")
        self.work = self.root / f.get("작업기록", "작업기록")
        self.work.mkdir(parents=True, exist_ok=True)

    @property
    def name(self) -> str:
        return self.data.get("name") or self.root.name

    @property
    def settings(self) -> dict:
        return self.data.get("settings", {})

    def save(self) -> None:
        (self.root / "project.json").write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def clips(self) -> list[Path]:
        if not self.src.exists():
            return []
        return sorted([p for p in self.src.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXT], key=natural_key)

    def next_version(self) -> int:
        n = 0
        pat = re.compile(re.escape(safe_file(self.name)) + r"_v(\d+)\.mp4$", re.I)
        if self.out.exists():
            for p in self.out.iterdir():
                m = pat.match(p.name)
                if m:
                    n = max(n, int(m.group(1)))
        for v in self.data.get("versions", []):
            n = max(n, int(v.get("version", 0)))
        return n + 1


def safe_file(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().rstrip(".") or "video"


# ---------------------------------------------------------------- ffmpeg
def need(tool: str) -> str:
    p = shutil.which(tool)
    if not p:
        fail(f"{tool}를 찾을 수 없습니다. 1단계(환경 점검·설치)를 먼저 하세요.")
    return p


def run(cmd: list[str], cwd: Path | None = None, log: Path | None = None) -> subprocess.CompletedProcess:
    """Run a command; on failure stop with the tail of stderr."""
    r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if log:
        with log.open("a", encoding="utf-8") as f:
            f.write("\n$ " + " ".join(_q(c) for c in cmd) + "\n")
            f.write(r.stderr[-20000:] if r.stderr else "")
    if r.returncode != 0:
        tail = "\n".join((r.stderr or "").strip().splitlines()[-15:])
        fail("명령이 실패했습니다.", command=" ".join(_q(c) for c in cmd[:60]), stderr_tail=tail)
    return r


def _q(s: str) -> str:
    return f'"{s}"' if (" " in s or ";" in s) else s


def ffprobe(path: Path) -> dict:
    need("ffprobe")
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        return {"error": (r.stderr or "").strip()[-500:]}
    return json.loads(r.stdout or "{}")


def media_info(path: Path) -> dict:
    j = ffprobe(path)
    if "error" in j:
        return {"file": path.name, "ok": False, "error": j["error"]}
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), None)
    dur = float(j.get("format", {}).get("duration") or 0)
    info = {"file": path.name, "ok": v is not None, "duration": round(dur, 3), "has_audio": a is not None}
    if v:
        w, h = int(v.get("width", 0)), int(v.get("height", 0))
        rot = 0
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rot = int(float(sd["rotation"]))
        if abs(rot) in (90, 270):
            w, h = h, w  # ffmpeg auto-rotates when decoding
        num, _, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "0/1").partition("/")
        fps = float(num) / float(den or 1) if float(den or 1) else 0.0
        if v.get("duration"):
            info["duration"] = round(min(dur or 1e9, float(v["duration"])), 3)
        info.update({"width": w, "height": h, "fps": round(fps, 3), "vcodec": v.get("codec_name"), "rotation": rot})
    return info


def output_size(aspect: str, first_clip: dict | None) -> tuple[int, int]:
    if aspect in ASPECTS:
        return ASPECTS[aspect]
    if first_clip and first_clip.get("width"):
        w, h = first_clip["width"], first_clip["height"]
        return w - w % 2, h - h % 2
    return ASPECTS["9:16"]


def fit_filter(fit: str, w: int, h: int, label_in: str, label_out: str) -> str:
    """Video filter chain that makes any clip w x h, 30fps, yuv420p."""
    tail = f"fps={FPS},setsar=1,format=yuv420p"
    if fit == "pad":
        return (f"[{label_in}]scale={w}:{h}:force_original_aspect_ratio=decrease,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,{tail}[{label_out}]")
    if fit == "blur":
        return (f"[{label_in}]split=2[bg_{label_out}][fg_{label_out}];"
                f"[bg_{label_out}]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=30:3,eq=brightness=-0.08[bgb_{label_out}];"
                f"[fg_{label_out}]scale={w}:{h}:force_original_aspect_ratio=decrease[fgs_{label_out}];"
                f"[bgb_{label_out}][fgs_{label_out}]overlay=(W-w)/2:(H-h)/2,{tail}[{label_out}]")
    # fill (default): cover and crop the centre
    return (f"[{label_in}]scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h},{tail}[{label_out}]")


# ---------------------------------------------------------------- fonts
def prepare_fonts(proj: Project) -> Path:
    """Copy default + project fonts into 작업기록/_fonts (ASCII relative path for the subtitles filter)."""
    dest = proj.work / "_fonts"
    dest.mkdir(exist_ok=True)
    for d in (data_dir() / "fonts", proj.fonts):
        if not d.exists():
            continue
        for f in d.iterdir():
            if f.is_file() and f.suffix.lower() in FONT_EXT:
                t = dest / f.name
                if not t.exists() or t.stat().st_size != f.stat().st_size:
                    shutil.copy2(f, t)
    return dest


def malgun_available() -> bool:
    """Malgun Gothic is the fallback on Windows; elsewhere the bundled Noto Sans KR is used."""
    return IS_WINDOWS and (Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "malgun.ttf").exists()
