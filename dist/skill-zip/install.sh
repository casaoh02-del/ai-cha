#!/usr/bin/env bash
# auto-video-edit skill installer (Linux): copies video-edit into ~/.claude/skills/
set -e
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
src="$here/video-edit"
dest="$HOME/.claude/skills/video-edit"

echo "auto-video-edit 스킬 설치"
echo
if [ ! -f "$src/SKILL.md" ]; then
    echo "[오류] video-edit 폴더를 찾을 수 없습니다. zip 압축을 모두 푼 뒤 그 폴더에서 실행해 주세요."
    exit 1
fi
mkdir -p "$HOME/.claude/skills"
if [ -d "$dest" ]; then
    echo "이전 버전을 새 버전으로 바꿉니다: $dest"
    rm -rf "$dest"
fi
cp -R "$src" "$dest"
chmod +x "$dest"/scripts/*.sh 2>/dev/null || true
n=$(find "$dest" -type f | wc -l)
echo "설치 완료: $dest ($n개 파일)"
echo
echo "Claude Code를 다시 열고 \"영상 편집 세팅해 줘\"라고 말하세요."
