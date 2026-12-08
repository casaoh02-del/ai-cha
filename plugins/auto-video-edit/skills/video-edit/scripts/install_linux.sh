#!/usr/bin/env bash
# auto-video-edit : install the items the user agreed to (Linux).
# Usage: bash install_linux.sh --items ffmpeg,fonts [--dry-run]
# Items: node, ffmpeg, python, ytdlp, whisper, hyperframes, fonts
#
# System packages (ffmpeg, python3, fontconfig, Chrome libraries) go through the package manager and need
# root: run as root, with passwordless sudo, or in a terminal where sudo can ask for the password.
# Everything else is installed per user, without sudo:
#   node     -> ~/.auto-video-edit/node (official nodejs.org build, checksum verified) + links in ~/.local/bin
#   ytdlp    -> ~/.local/bin/yt-dlp (official release binary, checksum verified)
#   whisper  -> ~/.auto-video-edit/venv (Python venv, CPU build of PyTorch)
#   fonts    -> ~/.auto-video-edit/fonts + ~/.local/share/fonts/auto-video-edit (registered with fontconfig)
set -u
export DO_NOT_TRACK=1 HYPERFRAMES_NO_UPDATE_CHECK=1
export PATH="$HOME/.local/bin:$PATH"

HF_VERSION="0.10.22"   # keep equal to HF_VERSION in cards.py
NODE_LINE="22"
DATA_DIR="$HOME/.auto-video-edit"
FONT_DIR="$DATA_DIR/fonts"
BIN_DIR="$HOME/.local/bin"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

ITEMS=""; DRY=0
while [ $# -gt 0 ]; do
    case "$1" in
        --items) ITEMS="${2:-}"; shift 2;;
        --items=*) ITEMS="${1#*=}"; shift;;
        --dry-run) DRY=1; shift;;
        -h|--help) sed -n '2,13p' "$0"; exit 0;;
        *) echo "Unknown option: $1"; exit 2;;
    esac
done
ITEMS="$(printf '%s' "$ITEMS" | tr 'A-Z' 'a-z' | tr ',' ' ')"
[ -n "$ITEMS" ] || { echo "Give --items, e.g. --items ffmpeg,fonts"; exit 2; }
KNOWN="node ffmpeg python ytdlp whisper hyperframes fonts"
for it in $ITEMS; do case " $KNOWN " in *" $it "*) ;; *) echo "Unknown item: $it. Known: $KNOWN"; exit 2;; esac; done
has() { case " $ITEMS " in *" $1 "*) return 0;; *) return 1;; esac; }

mkdir -p "$DATA_DIR/logs" "$FONT_DIR"
LOG="$DATA_DIR/logs/install-$(date +%Y%m%d-%H%M%S).log"
if [ $DRY = 0 ]; then exec > >(tee -a "$LOG") 2>&1; fi

declare -A RESULT
ORDER=()
step() { echo; echo "=== $1 : $2"; ORDER+=("$1"); }
ok()   { RESULT[$1]="done${2:+ ($2)}"; }
bad()  { RESULT[$1]="failed: $2"; echo "  FAIL $1: $2"; }
run()  { echo "  \$ $*"; [ $DRY = 1 ] && return 0; "$@"; }

dl() {  # dl <url> <dest>
    if command -v curl >/dev/null 2>&1; then curl -fsSL --retry 3 --connect-timeout 20 -o "$2" "$1"
    elif command -v wget >/dev/null 2>&1; then wget -q -T 60 -t 3 -O "$2" "$1"
    else echo "  curl or wget is needed"; return 1; fi
}
arch() { case "$(uname -m)" in x86_64|amd64) echo x64;; aarch64|arm64) echo arm64;; *) uname -m;; esac; }

# ---------------------------------------------------------------- package manager / sudo
PKG=""
for p in apt-get dnf pacman zypper; do if command -v "$p" >/dev/null 2>&1; then PKG=$p; break; fi; done
SUDO=""
if [ "$(id -u)" != 0 ]; then
    if command -v sudo >/dev/null 2>&1; then SUDO="sudo"; fi
fi
can_root() {
    [ "$(id -u)" = 0 ] && return 0
    [ -n "$SUDO" ] || return 1
    sudo -n true 2>/dev/null && return 0
    [ -t 0 ] && return 0          # an interactive terminal: sudo can ask for the password
    return 1
}
APT_UPDATED=0
pkg_install() {  # pkg_install <packages...>
    [ $# -gt 0 ] || return 0
    if [ -z "$PKG" ]; then echo "  no supported package manager (apt-get, dnf, pacman, zypper)"; return 1; fi
    if [ $DRY = 0 ] && ! can_root; then
        echo "  root rights are needed for: $*"
        echo "  run this in your own terminal (it asks for your password), then run the check again:"
        echo "    bash \"$HERE/install_linux.sh\" --items ${ITEMS// /,}"
        return 3
    fi
    case $PKG in
        apt-get)
            if [ $APT_UPDATED = 0 ]; then run $SUDO env DEBIAN_FRONTEND=noninteractive apt-get update -qq || return 1; APT_UPDATED=1; fi
            run $SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "$@";;
        dnf)    run $SUDO dnf install -y "$@";;
        pacman) run $SUDO pacman -S --needed --noconfirm "$@";;
        zypper) run $SUDO zypper --non-interactive install "$@";;
    esac
}
apt_pick() {  # Ubuntu 24.04+ renamed some libraries with a t64 suffix
    if apt-cache show "${1}t64" >/dev/null 2>&1; then echo "${1}t64"; else echo "$1"; fi
}

# names per package manager
pk_ffmpeg() { echo ffmpeg; }
pk_python() {
    case $PKG in
        apt-get) echo python3 python3-venv python3-pip;;
        pacman)  echo python python-pip;;
        *)       echo python3 python3-pip;;
    esac
}
pk_fontconfig() { echo fontconfig; }
pk_basic() {  # download + certificates
    case $PKG in
        apt-get) echo curl ca-certificates tar gzip;;
        *)       echo curl ca-certificates tar gzip;;
    esac
}
pk_chrome() {  # libraries the headless Chrome used by HyperFrames needs
    case $PKG in
        apt-get) echo libnss3 "$(apt_pick libatk1.0-0)" "$(apt_pick libatk-bridge2.0-0)" "$(apt_pick libcups2)" \
                      libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libpango-1.0-0 \
                      libcairo2 "$(apt_pick libasound2)" libdrm2 libxshmfence1;;
        dnf)     echo nss atk at-spi2-atk cups-libs libxkbcommon libXcomposite libXdamage libXrandr mesa-libgbm pango alsa-lib;;
        pacman)  echo nss atk at-spi2-core libcups libxkbcommon libxcomposite libxdamage libxrandr mesa pango alsa-lib;;
        zypper)  echo mozilla-nss libatk-1_0-0 libatk-bridge-2_0-0 cups-libs libxkbcommon0 libXcomposite1 libXdamage1 libXrandr2 libgbm1 libpango-1_0-0 alsa;;
    esac
}

FONTS=(
  "Pretendard-Regular.otf|https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/public/static/Pretendard-Regular.otf"
  "Pretendard-SemiBold.otf|https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/public/static/Pretendard-SemiBold.otf"
  "Pretendard-Bold.otf|https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/public/static/Pretendard-Bold.otf"
  "Pretendard-ExtraBold.otf|https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/public/static/Pretendard-ExtraBold.otf"
  "NotoSansKR-Regular.otf|https://github.com/notofonts/noto-cjk/raw/main/Sans/SubsetOTF/KR/NotoSansKR-Regular.otf"
  "NotoSansKR-Bold.otf|https://github.com/notofonts/noto-cjk/raw/main/Sans/SubsetOTF/KR/NotoSansKR-Bold.otf"
  "BlackHanSans-Regular.ttf|https://github.com/google/fonts/raw/main/ofl/blackhansans/BlackHanSans-Regular.ttf"
  "DoHyeon-Regular.ttf|https://github.com/google/fonts/raw/main/ofl/dohyeon/DoHyeon-Regular.ttf"
  "NanumGothic-Regular.ttf|https://github.com/google/fonts/raw/main/ofl/nanumgothic/NanumGothic-Regular.ttf"
  "NanumGothic-Bold.ttf|https://github.com/google/fonts/raw/main/ofl/nanumgothic/NanumGothic-Bold.ttf"
)

echo "auto-video-edit installer (Linux)  items: $ITEMS  package manager: ${PKG:-none}$( [ $DRY = 1 ] && echo '  [dry run]')"

# ---------------------------------------------------------------- 1) system packages (one call)
SYS=()
if ! command -v curl >/dev/null 2>&1 && ! command -v wget >/dev/null 2>&1; then SYS+=($(pk_basic)); fi
has ffmpeg && SYS+=($(pk_ffmpeg))
if has python || has whisper; then
    if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import venv, ensurepip' >/dev/null 2>&1; then SYS+=($(pk_python)); fi
fi
if has fonts && ! command -v fc-cache >/dev/null 2>&1; then SYS+=($(pk_fontconfig)); fi
has hyperframes && SYS+=($(pk_chrome))
if [ ${#SYS[@]} -gt 0 ]; then
    step system "${PKG:-?} install ${SYS[*]}"
    pkg_install "${SYS[@]}"; rc=$?
    if [ $rc = 0 ]; then ok system
    elif [ $rc = 3 ]; then bad system "needs root (see the command above)"
    else
        bad system "package install failed (exit $rc)"
        [ "$PKG" = dnf ] && has ffmpeg && echo "  Fedora: full ffmpeg (with libx264) is in RPM Fusion: https://rpmfusion.org/Configuration"
        [ "$PKG" = zypper ] && has ffmpeg && echo "  openSUSE: full ffmpeg is in the Packman repository"
    fi
fi

# ---------------------------------------------------------------- 2) ffmpeg / python: check only
if has ffmpeg; then
    step ffmpeg "check ffmpeg + libx264 + subtitles filter"
    if [ $DRY = 1 ]; then ok ffmpeg dry-run
    elif ! command -v ffmpeg >/dev/null 2>&1; then bad ffmpeg "ffmpeg not found"
    elif ! ffmpeg -hide_banner -encoders 2>/dev/null | grep -q ' libx264 '; then bad ffmpeg "this ffmpeg has no libx264 (Fedora: use RPM Fusion ffmpeg)"
    else ok ffmpeg "$(ffmpeg -hide_banner -version | head -n1 | cut -c1-40)"; fi
fi
if has python; then
    step python "check python3 >= 3.10"
    if [ $DRY = 1 ]; then ok python dry-run
    elif python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then ok python "$(python3 --version)"
    else bad python "python3 3.10+ not found"; fi
fi

# ---------------------------------------------------------------- 3) node (user install)
if has node; then
    A="$(arch)"
    step node "nodejs.org latest v$NODE_LINE linux-$A -> $DATA_DIR/node, links in $BIN_DIR"
    cur="$(command -v node >/dev/null 2>&1 && node -v)"
    if [ -n "$cur" ] && [ "$(printf '%s\n%s\n' 22.19.0 "${cur#v}" | sort -V | head -n1)" = 22.19.0 ]; then
        ok node "already $cur"
    elif [ $DRY = 1 ]; then ok node dry-run
    else
        tmp="$(mktemp -d)"
        base="https://nodejs.org/dist/latest-v$NODE_LINE.x"
        if dl "$base/SHASUMS256.txt" "$tmp/SHASUMS256.txt"; then
            line="$(grep -E "node-v[0-9.]+-linux-$A\.tar\.gz\$" "$tmp/SHASUMS256.txt" | head -n1)"
            file="${line##* }"
            if [ -z "$file" ]; then bad node "no build for linux-$A"
            elif dl "$base/$file" "$tmp/$file" && (cd "$tmp" && echo "$line" | sha256sum -c --status); then
                dir="$DATA_DIR/${file%.tar.gz}"
                rm -rf "$dir"; tar -xzf "$tmp/$file" -C "$DATA_DIR" && ln -sfn "$dir" "$DATA_DIR/node"
                mkdir -p "$BIN_DIR"
                for b in node npm npx; do ln -sf "$DATA_DIR/node/bin/$b" "$BIN_DIR/$b"; done
                hash -r
                ok node "$("$BIN_DIR/node" -v)"
            else bad node "download or checksum failed"; fi
        else bad node "cannot reach nodejs.org"; fi
        rm -rf "$tmp"
    fi
fi

# ---------------------------------------------------------------- 4) whisper (venv)
if has whisper; then
    step whisper "python3 -m venv $DATA_DIR/venv; pip install torch (CPU build) + openai-whisper"
    if [ $DRY = 1 ]; then ok whisper dry-run
    elif ! python3 -c 'import venv, ensurepip' >/dev/null 2>&1; then bad whisper "python3 venv module missing (install the python item first)"
    else
        V="$DATA_DIR/venv"
        { [ -x "$V/bin/python" ] || python3 -m venv "$V"; } \
        && "$V/bin/python" -m pip install -q -U pip \
        && "$V/bin/python" -m pip install -q torch --index-url https://download.pytorch.org/whl/cpu \
        && "$V/bin/python" -m pip install -q -U openai-whisper \
        && ok whisper "$("$V/bin/python" -c 'import whisper; print(whisper.__version__)' 2>/dev/null)" \
        || bad whisper "pip install failed"
    fi
fi

# ---------------------------------------------------------------- 5) yt-dlp (user install)
if has ytdlp; then
    case "$(arch)" in x64) yf=yt-dlp_linux;; arm64) yf=yt-dlp_linux_aarch64;; *) yf="";; esac
    step ytdlp "github.com/yt-dlp/yt-dlp latest $yf -> $BIN_DIR/yt-dlp"
    if [ $DRY = 1 ]; then ok ytdlp dry-run
    elif [ -z "$yf" ]; then bad ytdlp "no release binary for $(uname -m)"
    else
        tmp="$(mktemp -d)"; rel="https://github.com/yt-dlp/yt-dlp/releases/latest/download"
        if dl "$rel/$yf" "$tmp/$yf" && dl "$rel/SHA2-256SUMS" "$tmp/SUMS" \
           && (cd "$tmp" && grep -E " $yf\$" SUMS | sha256sum -c --status); then
            mkdir -p "$BIN_DIR"; install -m 755 "$tmp/$yf" "$BIN_DIR/yt-dlp"; ok ytdlp "$("$BIN_DIR/yt-dlp" --version)"
        else bad ytdlp "download or checksum failed"; fi
        rm -rf "$tmp"
    fi
fi

# ---------------------------------------------------------------- 6) hyperframes (npx cache + headless Chrome)
if has hyperframes; then
    step hyperframes "npx -y hyperframes@$HF_VERSION --version; npx -y hyperframes@$HF_VERSION browser ensure"
    if [ $DRY = 1 ]; then ok hyperframes dry-run
    elif ! command -v npx >/dev/null 2>&1; then bad hyperframes "npx not found (install the node item first)"
    elif v="$(npx -y "hyperframes@$HF_VERSION" --version 2>/dev/null | tail -n1)" && [ -n "$v" ]; then
        if npx -y "hyperframes@$HF_VERSION" browser ensure >/dev/null 2>&1; then ok hyperframes "$v, browser ready"
        else ok hyperframes "$v (browser downloads on the first card render)"; fi
    else bad hyperframes "npx hyperframes failed"; fi
fi

# ---------------------------------------------------------------- 7) fonts
if has fonts; then
    step fonts "download ${#FONTS[@]} OFL fonts into $FONT_DIR, register in ~/.local/share/fonts/auto-video-edit"
    if [ $DRY = 1 ]; then ok fonts dry-run
    else
        failed=()
        for e in "${FONTS[@]}"; do
            f="${e%%|*}"; u="${e#*|}"; d="$FONT_DIR/$f"
            if [ -s "$d" ] && [ "$(wc -c < "$d")" -gt 10000 ]; then echo "  skip (exists) $f"; continue; fi
            if dl "$u" "$d.part" && [ "$(wc -c < "$d.part")" -gt 10000 ]; then mv "$d.part" "$d"; echo "  ok   $f"
            else rm -f "$d.part"; failed+=("$f"); echo "  FAIL $f"; fi
        done
        cat > "$FONT_DIR/FONTS_LICENSE.txt" <<'LIC'
All fonts in this folder are licensed under the SIL Open Font License 1.1 (OFL).
Pretendard: https://github.com/orioncactus/pretendard
Noto Sans KR: https://github.com/notofonts/noto-cjk
Black Han Sans, Do Hyeon, Nanum Gothic: https://github.com/google/fonts (ofl/)
LIC
        reg="$HOME/.local/share/fonts/auto-video-edit"; mkdir -p "$reg"
        cp -f "$FONT_DIR"/*.otf "$FONT_DIR"/*.ttf "$reg/" 2>/dev/null
        command -v fc-cache >/dev/null 2>&1 && fc-cache -f "$reg" >/dev/null 2>&1
        if [ ${#failed[@]} -gt 0 ]; then bad fonts "download failed: ${failed[*]}"; else ok fonts "${#FONTS[@]} files"; fi
    fi
fi

# ---------------------------------------------------------------- summary
echo; echo "=== Summary"
fail=0
for k in "${ORDER[@]}"; do printf '  %-12s %s\n' "$k" "${RESULT[$k]:-?}"; case "${RESULT[$k]:-}" in failed*) fail=1;; esac; done
if [ $DRY = 0 ]; then
    echo "Log: $LOG"
    if ! bash -lc 'echo "$PATH"' 2>/dev/null | tr ':' '\n' | grep -qx "$BIN_DIR"; then
        echo "Note: $BIN_DIR is not on your login PATH. The skill finds its tools anyway; to use them in your own"
        echo "      terminal add this line to ~/.bashrc:  export PATH=\"\$HOME/.local/bin:\$PATH\""
    fi
    if [ -f "$HERE/check_env.sh" ] && command -v python3 >/dev/null 2>&1; then
        echo; echo "=== Re-check"
        bash "$HERE/check_env.sh" | python3 -c '
import json, sys
j = json.load(sys.stdin)
for k, v in j["items"].items():
    print("  %-12s ok=%-5s %s" % (k, v["ok"], v.get("version") or v.get("count") or ""))
print("  missing:", ", ".join(j["missing"]) or "none")'
    fi
fi
exit $fail
