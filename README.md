# ai-cha — Claude Code 플러그인 모음

| 플러그인 | 설명 | 버전 |
|---|---|---|
| [auto-video-edit](plugins/auto-video-edit/) | 말만 하면 영상 자동 편집 — 도구 설치, 작업 폴더, 레퍼런스 분석, 자막 스타일 문답, 말하는 영상·클립 모음 편집, 단어 팝업 자막, 타이틀·엔딩 카드, 레퍼런스 색감 맞추기 (Windows·리눅스) | 1.1.0 |

[![linux-test](https://github.com/casaoh02-del/ai-cha/actions/workflows/linux-test.yml/badge.svg)](https://github.com/casaoh02-del/ai-cha/actions/workflows/linux-test.yml) — 올릴 때마다 Ubuntu 22.04·24.04에서 설치 → 편집 → 결과 확인을 자동으로 돌립니다.

## 설치

### 방법 A — 링크로 설치 (Claude 데스크톱 앱 포함, 가장 쉬움)
Claude Code(데스크톱 앱의 Code 탭 또는 터미널)에 이렇게 말하세요.
```
https://github.com/casaoh02-del/ai-cha 에 있는 video-edit 스킬 설치해 줘
```
스킬을 복사한 뒤 **같은 채팅에서** 필요한 도구(FFmpeg·Python·폰트 등)를 점검하고, 설치할지 물어봅니다. 다음부터는 새 대화에서 "영상 편집해 줘"라고 말하면 됩니다.

### 방법 B — 플러그인 명령 (터미널판 Claude Code)
```
/plugin marketplace add casaoh02-del/ai-cha
/plugin install auto-video-edit@ai-cha
```
데스크톱 앱에서는 `/plugin` 명령 창이 뜨지 않으니 방법 A를 쓰세요.

### 방법 C — zip 파일
zip으로 받으셨다면 압축을 풀고 Windows는 `설치.cmd`, 리눅스는 `bash install.sh`를 실행하세요. 자세한 내용은 [플러그인 설명](plugins/auto-video-edit/README.md)을 보세요.

<details>
<summary>Claude에게: 링크로 설치를 요청받았을 때 할 일</summary>

이 저장소는 플러그인 구조라 스킬이 한 단계 깊이 있습니다. 설치할 폴더는 **`plugins/auto-video-edit/skills/video-edit`** 하나이고, 그 안에 스크립트까지 모두 들어 있습니다.

1. 설치 내용(아래 위치에 스킬 폴더 하나 복사, 약 0.3MB)을 사용자에게 알리고 진행한다.
2. 저장소를 임시 폴더에 받는다: `git clone --depth 1 https://github.com/casaoh02-del/ai-cha.git <임시폴더>` (git이 없으면 `https://github.com/casaoh02-del/ai-cha/archive/refs/heads/main.zip`을 받아 푼다)
3. `<임시폴더>/plugins/auto-video-edit/skills/video-edit` 폴더를 사용자 스킬 폴더에 `video-edit`라는 이름으로 복사한다. 이미 있으면 새 것으로 바꾼다.
   - Windows: `%USERPROFILE%\.claude\skills\video-edit` (AppData가 아님)
   - Linux/macOS: `~/.claude/skills/video-edit`
4. 복사된 위치에 `SKILL.md`와 `scripts\`가 있는지 확인하고 임시 폴더를 지운다. "스킬 설치 완료"를 알린다.
5. **같은 채팅에서 이어서** 복사한 `SKILL.md`를 읽고(`SKILL_DIR` = 복사한 `video-edit` 폴더) 그 문서의 "1단계: 환경 점검·설치"를 따른다.
   - 점검 스크립트를 실행해 도구 표를 보여 준다.
   - 빠진 도구가 있으면 항목·용량·명령을 보여 주고 **설치할지 묻는다.** 동의한 것만, `SKILL.md`와 설치 문서(`references/setup-windows.md` / `setup-linux.md`)의 방법대로 설치한다. 묻지 않고 설치하지 않는다.
   - 사용자가 지금은 설치하지 않겠다고 하면 넘어가고, "나중에 '영상 편집 세팅해 줘'라고 하면 다시 점검한다"고 알린다.
6. 1단계가 끝나면 "바로 편집을 시작할까요?"라고 묻고, 원하면 같은 문서의 2단계(작업 폴더)로 이어 간다. 아니면 "다음부터는 새 대화에서 '영상 편집해 줘'라고 말하면 된다"고 안내한다.
</details>

## License
MIT — see [LICENSE](LICENSE). Third-party tools and fonts keep their own licenses ([THIRD_PARTY.md](plugins/auto-video-edit/THIRD_PARTY.md)).

---
**English:** A Claude Code plugin marketplace. `auto-video-edit` installs free tools (with consent), sets up a project folder, analyses reference videos, asks about caption fonts and styles, then edits talking-head or clip-compilation videos (silence cut, Whisper captions, word-pop captions, title/end cards, reference colour match). Korean UI, Windows and Linux (Ubuntu tested in CI).
