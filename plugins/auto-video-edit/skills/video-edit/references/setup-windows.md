# 1단계: Windows 환경 점검·설치

## 필요한 것

| 항목 (`-Items` 이름) | 용도 | 설치 방법 | 대략 용량 | 필수 |
|---|---|---|---|---|
| `node` | HyperFrames 실행 (22.19 이상) | winget `OpenJS.NodeJS.LTS` | 약 100MB | 필수 |
| `ffmpeg` | 자르기·잇기·자막·음량·내보내기 | winget `Gyan.FFmpeg` | 약 200MB | 필수 |
| `python` | 스크립트·Whisper (3.10 이상) | winget `Python.Python.3.13` | 약 100MB | 필수 |
| `fonts` | 무료 한글 폰트(OFL) 5종 | 내려받아 `%USERPROFILE%\.auto-video-edit\fonts\` | 약 30MB | 필수 |
| `hyperframes` | 꾸민 자막·타이틀·엔딩 카드 | `npx -y hyperframes@0.10.22` 캐시(검증한 판으로 고정, `cards.py`의 `HF_VERSION`과 같게) | 약 50MB (첫 렌더 때 Chrome이 없으면 약 290MB 추가) | 권장 |
| `ytdlp` | 유튜브·인스타 링크 레퍼런스 분석 | winget `yt-dlp.yt-dlp` | 약 20MB | 링크 레퍼런스 쓸 때 |
| `whisper` | 말하는 영상의 음성 → 자막 | `python -m pip install -U openai-whisper` | 약 1GB (+ 첫 사용 때 모델 약 1.6GB) | 말하는 영상일 때 |

링크 레퍼런스 분석에는 **watch 플러그인**(claude-video)도 쓴다. `check_env`의 `watch_plugin`이 false이면 설치를 안내만 한다. 플러그인 설치는 사용자가 직접 한다.

## 동의 받기
1. `check_env.ps1` 결과의 `missing`을 위 표 형식으로 보여 준다(항목·용도·용량·명령).
2. winget 설치는 패키지 약관 동의(`--accept-package-agreements`)를 포함한다고 함께 알린다.
3. 사용자가 고른 항목만 설치한다. `whisper`는 용량이 커서 따로 한 번 더 묻는다. 클립 모음만 편집할 거라면 건너뛰어도 된다고 알린다.

## Windows 함정: Claude 데스크톱 앱 안에서는 설치가 실제 PC에 안 들어갈 수 있다
Windows용 Claude 데스크톱 앱은 MSIX 패키지 앱이다. 앱의 셸 도구로 설치하면 `%LOCALAPPDATA%`·`%APPDATA%`에 쓰는 파일이 앱 전용 공간으로 가상화된다. 그러면 앱 안에서는 설치된 것처럼 보이지만, 사용자의 실제 PC(일반 터미널)에는 없다. pip 패키지·npm 캐시·사용자 설치 프로그램이 여기에 해당한다. winget(MSI) 설치는 대체로 실제로 들어간다.

`check_env`의 `in_claude_desktop_msix`가 true이면 아래처럼 설치한다.
1. 설치 스크립트를 ASCII 경로로 복사한다. 사용자 이름이 한글이면 경로에 한글이 섞이는데, 터미널 패널 명령은 ASCII만 받기 때문이다.
   ```powershell
   New-Item -ItemType Directory -Force C:\Users\Public\auto-video-edit | Out-Null
   Copy-Item "SKILL_DIR\scripts\install_windows.ps1","SKILL_DIR\scripts\check_env.ps1" C:\Users\Public\auto-video-edit\ -Force
   ```
2. **터미널 패널 도구**(사용자의 실제 PowerShell 탭에서 실행하는 도구, 예: `run_in_terminal`)가 있으면 그 도구로 실행한다.
   ```
   powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\Public\auto-video-edit\install_windows.ps1 -Items ffmpeg,fonts,whisper
   ```
   터미널 패널 도구가 없으면 위 한 줄을 사용자에게 주고, **시작 메뉴의 Windows PowerShell 창**에 붙여 넣어 실행해 달라고 안내한다.
3. 진행은 터미널 출력이나 로그(`%USERPROFILE%\.auto-video-edit\logs\install-*.log`)로 확인한다. 끝나면 같은 방식으로 `check_env.ps1`을 실행해 확인한다. **앱 도구 쪽 점검 결과만으로 "설치 완료"라고 말하지 않는다.**

`in_claude_desktop_msix`가 false이면(일반 터미널의 Claude Code 등) 셸 도구로 바로 실행해도 된다.
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "SKILL_DIR\scripts\install_windows.ps1" -Items ffmpeg,fonts
```
`-DryRun`을 붙이면 실행하지 않고 실행할 명령만 보여 준다.

## 막혔을 때

| 증상 | 대처 |
|---|---|
| `winget`이 없음 | Microsoft Store에서 "앱 설치 관리자(App Installer)"를 설치하거나 업데이트한다. 그래도 안 되면 공식 사이트 설치 파일 링크를 안내한다(nodejs.org, gyan.dev/ffmpeg, python.org) |
| 설치 후에도 명령을 못 찾음 | 새 터미널 창에서 다시 확인한다. 스크립트는 PATH를 새로 읽지만, 이미 열린 다른 창에는 반영되지 않는다 |
| `python`이 Microsoft Store를 엶 | Store 별칭(스텁)이다. `python` 항목을 설치하고 새 창에서 확인한다 |
| Node 버전이 22.19보다 낮음 | `node` 항목으로 LTS를 다시 설치한다 |
| pip 설치가 권한 오류 | `python -m pip install --user -U openai-whisper`로 다시 시도한다 |
| 폰트 다운로드 실패 | 네트워크·회사 방화벽 문제일 수 있다. 폰트 파일을 직접 받아 프로젝트의 `폰트\` 폴더에 넣으라고 안내한다 |
