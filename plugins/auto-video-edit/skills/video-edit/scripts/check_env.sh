#!/usr/bin/env bash
# auto-video-edit : environment check (Linux). Prints one JSON object to stdout.
# Same keys as check_env.ps1, plus Linux details (package manager, sudo, ffmpeg features).
export DO_NOT_TRACK=1
export PATH="$HOME/.local/bin:$PATH"

DATA_DIR="$HOME/.auto-video-edit"
FONT_DIR="$DATA_DIR/fonts"
VENV_PY="$DATA_DIR/venv/bin/python"

# ---------------------------------------------------------------- helpers
js() {  # JSON string or null
    if [ -z "${1+x}" ] || [ -z "$1" ]; then printf 'null'; return; fi
    local s=$1
    s=${s//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\n'/ }; s=${s//$'\r'/ }; s=${s//$'\t'/ }
    printf '"%s"' "$s"
}
jb() { if [ "$1" = 1 ]; then printf 'true'; else printf 'false'; fi; }
ver_of() { printf '%s' "$1" | grep -oE '[0-9]+\.[0-9]+(\.[0-9]+)?' | head -n1; }
ver_ge() {  # ver_ge <have> <need>
    local have; have=$(ver_of "$1"); [ -n "$have" ] || return 1
    [ "$(printf '%s\n%s\n' "$2" "$have" | sort -V | head -n1)" = "$2" ]
}
first_line() { "$@" 2>&1 | head -n1; }

missing=()

# ---------------------------------------------------------------- system
os_name="$(uname -sr)"
if [ -r /etc/os-release ]; then os_name="$(. /etc/os-release; printf '%s' "${PRETTY_NAME:-$NAME}") ($(uname -m))"; fi
pkg=""
for p in apt-get dnf pacman zypper; do if command -v "$p" >/dev/null 2>&1; then pkg=$p; break; fi; done
if [ "$(id -u)" = 0 ]; then sudo_mode="root"
elif command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then sudo_mode="passwordless"
elif command -v sudo >/dev/null 2>&1; then sudo_mode="password"
else sudo_mode="none"; fi
dl_ok=0; if command -v curl >/dev/null 2>&1 || command -v wget >/dev/null 2>&1; then dl_ok=1; fi

# ---------------------------------------------------------------- node
node_path=""; node_ver=""; node_ok=0
for c in "$HOME/.local/bin/node" "$(command -v node 2>/dev/null)"; do
    [ -n "$c" ] && [ -x "$c" ] || continue
    v="$("$c" -v 2>/dev/null)"
    if ver_ge "$v" 22.19.0; then node_path=$c; node_ver=$v; node_ok=1; break; fi
    [ -z "$node_path" ] && { node_path=$c; node_ver=$v; }
done
[ $node_ok = 1 ] || missing+=(node)

# ---------------------------------------------------------------- ffmpeg
ff_path="$(command -v ffmpeg 2>/dev/null)"; fp_path="$(command -v ffprobe 2>/dev/null)"
ff_ver=""; x264=0; subs=0; lut=0; ff_ok=0
if [ -n "$ff_path" ]; then
    ff_ver="$(first_line ffmpeg -hide_banner -version)"
    ffmpeg -hide_banner -encoders 2>/dev/null | grep -q ' libx264 ' && x264=1
    flt="$(ffmpeg -hide_banner -filters 2>/dev/null)"
    printf '%s' "$flt" | grep -qE '^ *[A-Z.|]+ +subtitles ' && subs=1
    printf '%s' "$flt" | grep -qE '^ *[A-Z.|]+ +lut3d ' && lut=1
fi
if [ -n "$ff_path" ] && [ -n "$fp_path" ] && [ $x264 = 1 ] && [ $subs = 1 ]; then ff_ok=1; else missing+=(ffmpeg); fi

# ---------------------------------------------------------------- python
py_cmd=""; py_ver=""; venv_ok=0
for c in "$VENV_PY" python3 python; do
    if [ "${c#/}" != "$c" ]; then [ -x "$c" ] || continue; else command -v "$c" >/dev/null 2>&1 || continue; fi
    v="$(first_line "$c" --version)"
    if ver_ge "$v" 3.10.0; then py_cmd=$c; py_ver=$v; break; fi
done
if [ -n "$py_cmd" ]; then
    "$py_cmd" -c 'import venv, ensurepip' >/dev/null 2>&1 && venv_ok=1
    [ "$py_cmd" = "$VENV_PY" ] && venv_ok=1
else
    missing+=(python)
fi

# ---------------------------------------------------------------- whisper
wh_ok=0; wh_ver=""
if [ -n "$py_cmd" ]; then
    wh_ver="$("$py_cmd" -c "import whisper; print(getattr(whisper, '__version__', 'ok'))" 2>/dev/null | tail -n1)"
    [ -n "$wh_ver" ] && wh_ok=1
fi
[ $wh_ok = 1 ] || missing+=(whisper)

# ---------------------------------------------------------------- yt-dlp
yt_path="$(command -v yt-dlp 2>/dev/null)"; yt_ver=""
[ -n "$yt_path" ] && yt_ver="$(first_line yt-dlp --version)"
[ -n "$yt_path" ] || missing+=(ytdlp)

# ---------------------------------------------------------------- hyperframes (npx cache)
hf_ver=""
if [ $node_ok = 1 ]; then
    cache="$(npm config get cache 2>/dev/null)"; [ -n "$cache" ] || cache="$HOME/.npm"
    if [ -d "$cache/_npx" ]; then
        hf_ver="$(find "$cache/_npx" -path '*/node_modules/hyperframes/package.json' 2>/dev/null \
            | xargs -r grep -h -m1 '"version"' 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+[^"]*' | sort -V | tail -n1)"
    fi
fi
[ -n "$hf_ver" ] || missing+=(hyperframes)

# ---------------------------------------------------------------- fonts
font_files=(); fonts_ok=0
if [ -d "$FONT_DIR" ]; then
    while IFS= read -r f; do font_files+=("$(basename "$f")"); done < <(find "$FONT_DIR" -maxdepth 1 -type f \( -iname '*.ttf' -o -iname '*.otf' \) | sort)
fi
[ ${#font_files[@]} -ge 5 ] && fonts_ok=1
fc_ok=0; fc_registered=0
if command -v fc-list >/dev/null 2>&1; then
    fc_ok=1
    fc-list : family 2>/dev/null | grep -qi 'Noto Sans KR' && fc_registered=1
fi
[ $fonts_ok = 1 ] || missing+=(fonts)

# ---------------------------------------------------------------- watch plugin
watch_skill="$(find "$HOME/.claude/plugins/cache/claude-video" -path '*/watch/*' -name SKILL.md 2>/dev/null | head -n1)"

# ---------------------------------------------------------------- JSON
req=()
for m in "${missing[@]}"; do case $m in node|ffmpeg|python|fonts) req+=("$m");; esac; done
arr() { local out="" x; for x in "$@"; do out+="${out:+, }$(js "$x")"; done; printf '[%s]' "$out"; }

cat <<EOF
{
  "tool": "auto-video-edit check_env",
  "platform": "linux",
  "os": $(js "$os_name"),
  "data_dir": $(js "$DATA_DIR"),
  "package_manager": $(js "$pkg"),
  "sudo": $(js "$sudo_mode"),
  "downloader_ok": $(jb $dl_ok),
  "in_claude_desktop_msix": false,
  "required_missing": $(arr "${req[@]}"),
  "missing": $(arr "${missing[@]}"),
  "items": {
    "node": {"ok": $(jb $node_ok), "version": $(js "$node_ver"), "path": $(js "$node_path"), "need": ">= 22.19"},
    "ffmpeg": {"ok": $(jb $ff_ok), "version": $(js "$ff_ver"), "path": $(js "$ff_path"), "ffprobe": $(js "$fp_path"), "libx264": $(jb $x264), "subtitles_filter": $(jb $subs), "lut3d_filter": $(jb $lut)},
    "python": {"ok": $([ -n "$py_cmd" ] && echo true || echo false), "version": $(js "$py_ver"), "command": $(js "$py_cmd"), "venv_ok": $(jb $venv_ok), "need": ">= 3.10"},
    "whisper": {"ok": $(jb $wh_ok), "version": $(js "$wh_ver"), "optional": "talking-head videos only"},
    "ytdlp": {"ok": $([ -n "$yt_path" ] && echo true || echo false), "version": $(js "$yt_ver"), "path": $(js "$yt_path"), "optional": "link references only"},
    "hyperframes": {"ok": $([ -n "$hf_ver" ] && echo true || echo false), "version": $(js "$hf_ver")},
    "fonts": {"ok": $(jb $fonts_ok), "dir": $(js "$FONT_DIR"), "count": ${#font_files[@]}, "files": $(arr "${font_files[@]}"), "fontconfig": $(jb $fc_ok), "registered_with_fontconfig": $(jb $fc_registered), "fallback_font": "Noto Sans KR"},
    "watch_plugin": {"ok": $([ -n "$watch_skill" ] && echo true || echo false), "skill": $(js "$watch_skill"), "optional": "link references only; user installs the plugin"}
  }
}
EOF
