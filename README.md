# ai-cha — Claude Code 플러그인 모음

| 플러그인 | 설명 | 버전 |
|---|---|---|
| [auto-video-edit](plugins/auto-video-edit/) | 말만 하면 영상 자동 편집 — 도구 설치, 작업 폴더, 레퍼런스 분석, 자막 스타일 문답, 말하는 영상·클립 모음 편집, 단어 팝업 자막, 타이틀·엔딩 카드, 레퍼런스 색감 맞추기 (Windows·리눅스) | 1.1.0 |

[![linux-test](https://github.com/casaoh02-del/ai-cha/actions/workflows/linux-test.yml/badge.svg)](https://github.com/casaoh02-del/ai-cha/actions/workflows/linux-test.yml) — 올릴 때마다 Ubuntu 22.04·24.04에서 설치 → 편집 → 결과 확인을 자동으로 돌립니다.

## 설치
Claude Code에서:
```
/plugin marketplace add casaoh02-del/ai-cha
/plugin install auto-video-edit@ai-cha
```
설치 뒤 "영상 편집 세팅해 줘"라고 말하세요. 자세한 내용은 [플러그인 설명](plugins/auto-video-edit/README.md)을 보세요.

zip 파일로 받으셨다면 플러그인 설명의 "방법 2"를 따르세요.

## License
MIT — see [LICENSE](LICENSE). Third-party tools and fonts keep their own licenses ([THIRD_PARTY.md](plugins/auto-video-edit/THIRD_PARTY.md)).

---
**English:** A Claude Code plugin marketplace. `auto-video-edit` installs free tools (with consent), sets up a project folder, analyses reference videos, asks about caption fonts and styles, then edits talking-head or clip-compilation videos (silence cut, Whisper captions, word-pop captions, title/end cards, reference colour match). Korean UI, Windows and Linux (Ubuntu tested in CI).
