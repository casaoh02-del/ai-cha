# 1단계: 리눅스 환경 점검·설치

Ubuntu 22.04·24.04는 GitHub 자동 시험(Actions)에서 설치부터 편집까지 확인했다. Debian·Fedora·Arch·openSUSE는 패키지 이름만 맞춰 두었고 시험하지 않았다. 처음 안내할 때 이 점을 한 줄로 알린다.

## 필요한 것

| 항목 (`--items` 이름) | 용도 | 설치 방법 | 대략 용량 | 관리자 권한 |
|---|---|---|---|---|
| `ffmpeg` | 자르기·잇기·자막·음량·내보내기 | 패키지 관리자(`apt install ffmpeg` 등) | 약 100MB | 필요 |
| `python` | 스크립트 (3.10 이상) | 패키지 관리자(`python3 python3-venv python3-pip`) | 약 50MB | 필요(이미 있으면 안 함) |
| `fonts` | 무료 한글 폰트(OFL) | 내려받아 `~/.auto-video-edit/fonts/` + `~/.local/share/fonts/auto-video-edit/`에 등록(fc-cache) | 약 30MB | 필요 없음 |
| `node` | HyperFrames 실행 (22.19 이상) | nodejs.org 공식 빌드를 `~/.auto-video-edit/node`에 풀고 `~/.local/bin`에 연결(체크섬 확인) | 약 120MB | 필요 없음 |
| `hyperframes` | 타이틀·엔딩 카드 | `npx -y hyperframes@0.10.22` 캐시 + 헤드리스 Chrome과 그 라이브러리 | 약 50MB + Chrome 약 290MB | Chrome 라이브러리에 필요 |
| `ytdlp` | 링크 레퍼런스 분석 | yt-dlp 공식 실행 파일을 `~/.local/bin/yt-dlp`에(체크섬 확인) | 약 35MB | 필요 없음 |
| `whisper` | 말하는 영상의 음성 → 자막 | `~/.auto-video-edit/venv`(Python 가상환경)에 PyTorch CPU판 + openai-whisper | 약 1GB (+ 첫 사용 때 모델 약 1.6GB) | 필요 없음 |

- 리눅스에서는 **스크립트를 `check_env`의 `items.python.command`로 실행한다**(보통 `~/.auto-video-edit/venv/bin/python`, 없으면 `python3`). Whisper는 이 가상환경에만 있다.
- Whisper는 CPU판 PyTorch로 깐다(용량 약 200MB, NVIDIA용은 약 2.5GB). NVIDIA GPU가 있고 빠른 받아쓰기를 원하면 가상환경에 GPU판 torch를 직접 깔도록 안내만 한다.
- 링크 레퍼런스 분석에 쓰는 **watch 플러그인**(claude-video)은 사용자가 직접 설치한다.

## 점검
```bash
bash "SKILL_DIR/scripts/check_env.sh"
```
결과 JSON: `missing`, `required_missing`, `items.*`(Windows판과 같은 키) + `package_manager`, `sudo`(`root` / `passwordless` / `password` / `none`), `items.ffmpeg.libx264`·`subtitles_filter`.

## 동의 받기
1. `missing`을 위 표 형식으로 보여 준다(항목·용도·용량·관리자 권한 여부·명령).
2. 사용자가 고른 항목만 설치한다. `whisper`는 용량이 커서 따로 한 번 더 묻는다.
3. `--dry-run`으로 실제 실행할 명령을 먼저 보여 줄 수 있다.

## 설치 실행: sudo 비밀번호 문제
`ffmpeg`·`python`·`hyperframes`(Chrome 라이브러리)·`fonts`(fontconfig가 없을 때)는 패키지 관리자를 쓰므로 관리자 권한이 필요하다. Claude의 셸 도구는 sudo 비밀번호를 입력할 수 없다.

| `check_env`의 `sudo` | 실행 방법 |
|---|---|
| `root` 또는 `passwordless` | 셸 도구로 바로 실행: `bash "SKILL_DIR/scripts/install_linux.sh" --items ffmpeg,fonts` |
| `password` | **터미널 패널 도구**(사용자의 실제 셸 탭에서 실행, 예: `run_in_terminal`)가 있으면 그 도구로 실행해 사용자가 비밀번호를 치게 한다. 없으면 위 한 줄을 주고 사용자의 터미널에서 실행해 달라고 안내한다 |
| `none` | 관리자 권한이 필요한 항목은 시스템 관리자에게 부탁하라고 안내하고, 나머지(`node`·`ytdlp`·`whisper`·`fonts`)만 설치한다 |

관리자 권한이 필요 없는 항목만 고른 경우에는 언제나 셸 도구로 바로 실행해도 된다.

설치 스크립트는 로그를 `~/.auto-video-edit/logs/install-*.log`에 남기고, 끝에 점검을 다시 돌려 표로 보여 준다. 사용자 터미널에서 실행한 경우 그 출력이나 로그를 확인하고 `check_env.sh`를 다시 실행해 확인한 뒤에 "설치 완료"라고 말한다.

## 막혔을 때

| 증상 | 대처 |
|---|---|
| `root rights are needed` | 위 "sudo 비밀번호 문제" 표대로 사용자 터미널에서 실행 |
| Fedora에서 `libx264`가 없다고 나옴 | 기본 `ffmpeg-free`에는 H.264 인코더가 없다. RPM Fusion을 켜고 `sudo dnf swap ffmpeg-free ffmpeg --allowerasing` |
| openSUSE에서 ffmpeg가 부족함 | Packman 저장소의 ffmpeg를 쓴다 |
| 설치 후 `node`·`yt-dlp`를 못 찾음(사용자 터미널) | `~/.local/bin`이 PATH에 없는 것. 스킬 스크립트는 알아서 찾는다. 사용자 터미널에서도 쓰려면 `~/.bashrc`에 `export PATH="$HOME/.local/bin:$PATH"` |
| `python3 -m venv` 실패 | Debian·Ubuntu는 `python3-venv` 패키지가 따로다. `python` 항목을 설치한다 |
| pip가 `externally-managed-environment` 오류 | 시스템 파이썬에 직접 깔려고 한 것. 설치 스크립트는 가상환경에 깔므로 `whisper` 항목으로 다시 설치한다 |
| 카드 렌더가 Chrome 라이브러리 오류(`libnss3.so` 등) | `hyperframes` 항목을 다시 설치한다(라이브러리를 함께 깖) |
| 폰트 다운로드 실패 | 네트워크·방화벽 문제일 수 있다. 폰트 파일을 직접 받아 프로젝트의 `폰트/` 폴더에 넣으라고 안내한다 |
