# auto-video-edit — Claude Code 영상 자동 편집 플러그인

편집을 몰라도 Claude Code에게 "영상 편집해 줘"라고 말하면,
필요한 무료 도구를 설치하고 → 작업 폴더를 만들고 → 레퍼런스·폰트·자막 스타일을 물어본 뒤 → 영상을 자동으로 편집해 MP4로 내보내고 → 레퍼런스 색감을 따라갈지 물어봅니다.

버전 1.1.0 · MIT 라이선스 · Windows 10/11 · 리눅스(Ubuntu 22.04/24.04 자동 시험 통과)

## 할 수 있는 것

| 단계 | 내용 |
|---|---|
| 1 | 필요한 도구 점검 → 동의 받고 설치 |
| 2 | 작업 폴더 만들기(원본·레퍼런스·음악·폰트·완성본·작업기록) |
| 3-0 | 레퍼런스 분석: 폴더 영상 → "더 있나요?" → 유튜브·인스타 링크나 파일(컷 템포·색·자막 모양) |
| 3 | 스타일 문답(비율·자막·폰트·스타일·색·배경음·전환·타이틀/엔딩 카드) + 미리보기 |
| 4 | 자동 편집 — 클립 모음(잇기·카피 자막·배경음·음량 -14 LUFS) |
| 4 | 자동 편집 — 말하는 영상(무음 자르기·Whisper 음성 자막·추임새 빼기) |
| 5 | 검수(콘택트시트·장면·음량) → 레퍼런스 색감 맞추기(묻고 나서) → 수정 |

자막 스타일: 기본 · 박스형 · 강조형 · 단어 팝업(말하는 단어가 차례로 톡). 고른 폰트가 PC에 없으면 대체 폰트(Windows 맑은 고딕, 리눅스 Noto Sans KR)로 만들고 알려 줍니다.

## 설치

### 방법 0 — 링크로 (Claude 데스크톱 앱 포함, 가장 쉬움)
Claude Code(데스크톱 앱의 Code 탭 또는 터미널)에 이렇게 말하세요.
```
https://github.com/casaoh02-del/ai-cha 에 있는 video-edit 스킬 설치해 줘
```
Claude가 이 플러그인의 `skills/video-edit` 폴더를 내 스킬 폴더에 복사하고, 같은 채팅에서 필요한 도구를 점검해 설치할지 물어봅니다(Claude용 순서는 [저장소 README](../../README.md)에 있음).

### 방법 1 — 플러그인 명령 (터미널판 Claude Code, 업데이트 쉬움)
Claude Code에서:
```
/plugin marketplace add casaoh02-del/ai-cha
/plugin install auto-video-edit@ai-cha
```
데스크톱 앱에서는 `/plugin` 명령 창이 뜨지 않으니 방법 0을 쓰세요.

### 방법 2 — 받은 zip 파일로
- **스킬 zip**(`auto-video-edit_v1.1.0_스킬.zip`): 압축을 풀고
  - Windows: `설치.cmd`를 두 번 누르면 `%USERPROFILE%\.claude\skills\video-edit\`에 복사됩니다.
  - 리눅스: 압축 푼 폴더에서 `bash install.sh` → `~/.claude/skills/video-edit/`에 복사됩니다.
  - Claude Code를 다시 열면 끝.
- **플러그인 zip**(`auto-video-edit_v1.1.0_플러그인.zip`): 원하는 곳에 압축을 풀고 Claude Code에서
  ```
  /plugin marketplace add C:\압축푼곳\ai-cha
  /plugin install auto-video-edit@ai-cha
  ```
  (리눅스는 `/plugin marketplace add ~/압축푼곳/ai-cha`)

설치 뒤 "영상 편집 세팅해 줘"라고 말하면 1단계부터 시작합니다.

## 요구 사항
- Windows 10/11, 또는 리눅스(x64·arm64)
  - Ubuntu 22.04·24.04: GitHub 자동 시험으로 설치부터 편집까지 확인
  - Debian·Fedora·Arch·openSUSE: 설치 스크립트는 맞춰 두었지만 시험 전(Fedora는 RPM Fusion의 ffmpeg 필요)
  - macOS: 아직 지원하지 않음
- Claude Code (터미널 CLI 또는 Claude 데스크톱 앱의 Code 탭)
- 인터넷 연결(도구 설치, 타이틀·엔딩 카드 렌더, 링크 레퍼런스)
- 리눅스에서 ffmpeg·python·Chrome 라이브러리를 새로 깔 때는 관리자 권한(sudo)이 필요합니다. 나머지(Node·yt-dlp·Whisper·폰트)는 내 계정 폴더에 깔립니다.

아래 도구는 플러그인이 **물어본 뒤** 설치합니다.

| 도구 | 용도 | 필요할 때 |
|---|---|---|
| FFmpeg | 자르기·잇기·자막·음량·색·내보내기 | 항상 |
| Python 3.10+ | 스크립트 | 항상 |
| 무료 한글 폰트(OFL) | 자막 | 항상 |
| Node.js 22.19+ · HyperFrames | 타이틀·엔딩 카드 | 카드를 쓸 때 |
| Whisper (약 1.6GB 모델) | 음성 → 자막 | 말하는 영상 |
| yt-dlp | 링크 레퍼런스 숫자 분석 | 링크를 줄 때 |
| watch 플러그인 | 링크 레퍼런스 내용 분석 | 링크를 줄 때(직접 설치) |

## 데이터 위치
- 공용 데이터(폰트·설치 로그·설정): Windows `%USERPROFILE%\.auto-video-edit\` / 리눅스 `~/.auto-video-edit/`(Node·Whisper 가상환경도 여기)
- 작업 폴더 기본 위치: `문서\영상편집\<프로젝트이름>\` (리눅스는 `~/Documents` 또는 데스크톱이 정한 문서 폴더)

## 개인정보·안전
- 설치·다운로드는 항상 먼저 보여 주고 동의를 받습니다.
- `원본` 폴더의 파일은 읽기만 합니다.
- API 키·로그인 쿠키를 자동으로 쓰지 않습니다.
- 도구 사용 통계 전송을 끄기 위해 실행 때 `DO_NOT_TRACK=1`을 넣습니다.
- 레퍼런스 영상은 분석에만 쓰고 결과물에 넣지 않습니다. 링크 영상은 분석 뒤 바로 지웁니다.
- 배경음·폰트·레퍼런스의 사용 권리는 사용자가 확인해야 합니다.

## Claude 데스크톱 앱(Windows)에서 쓸 때
데스크톱 앱 안의 셸로 설치하면 일부 파일(pip·npm 등)이 앱 전용 공간에만 들어갈 수 있습니다. 플러그인이 이를 감지하면 터미널 패널(또는 Windows PowerShell 창)에서 설치 명령을 실행하도록 안내합니다.

## 라이선스
이 플러그인: MIT ([LICENSE](LICENSE)). 함께 쓰는 도구·폰트의 라이선스는 [THIRD_PARTY.md](THIRD_PARTY.md)를 보세요.
