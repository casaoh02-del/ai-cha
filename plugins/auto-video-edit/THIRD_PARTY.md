# 함께 쓰는 도구·폰트

이 플러그인은 아래 프로그램과 폰트를 **포함하지 않습니다.** 사용자의 동의를 받아 각 공식 배포처에서 내려받습니다.

## 프로그램

| 이름 | 라이선스 | 배포처 | 비고 |
|---|---|---|---|
| FFmpeg (Gyan.dev full build) | GPL-3.0 | https://www.gyan.dev/ffmpeg/builds/ (winget `Gyan.FFmpeg`) / 리눅스는 배포판 패키지 | 별도 프로그램으로 실행만 함 |
| Node.js LTS | MIT | https://nodejs.org (winget `OpenJS.NodeJS.LTS` / 리눅스는 nodejs.org 공식 빌드, 체크섬 확인) | |
| Python | PSF License | https://www.python.org (winget `Python.Python.3.13`) / 리눅스는 배포판 패키지 | |
| PyTorch (CPU판, 리눅스) | BSD-3-Clause | https://download.pytorch.org/whl/cpu | Whisper가 씀. 리눅스에서는 용량을 줄이려고 CPU판을 먼저 깖 |
| HyperFrames (HeyGen) | Apache-2.0 | https://github.com/heygen-com/hyperframes (npm `hyperframes`) | 일부 기능이 사용 통계를 보냄 → `DO_NOT_TRACK=1`로 끔 |
| GSAP (카드 애니메이션) | GSAP Standard License(무료, 오픈소스 라이선스 아님) | https://gsap.com (CDN `cdn.jsdelivr.net/npm/gsap@3.15.0`) | 카드 렌더 때 CDN에서 불러옴, 파일로 포함하지 않음. 상업 이용 무료, Webflow와 경쟁하는 시각적 애니메이션 빌더에는 사용 불가(이 플러그인은 해당 없음, 2026-12-08 확인) |
| yt-dlp | Unlicense | https://github.com/yt-dlp/yt-dlp (winget `yt-dlp.yt-dlp` / 리눅스는 공식 릴리스 실행 파일, 체크섬 확인) | 영상 사이트 약관은 사용자가 확인 |
| 헤드리스 Chrome (리눅스) | Chrome for Testing 약관 | HyperFrames가 내려받음 | 카드 렌더용. 필요한 시스템 라이브러리는 배포판 패키지로 깖 |
| openai-whisper | MIT | https://github.com/openai/whisper (pip `openai-whisper`) | PyTorch 포함, 첫 사용 때 모델 내려받음 |
| watch 플러그인 (claude-video) | MIT | Claude Code 플러그인 | 사용자가 직접 설치 |

Remotion은 쓰지 않습니다(직원 4명 이상 회사는 유료 라이선스가 필요해 불특정 다수 배포에 맞지 않음).

## 폰트 (모두 SIL Open Font License 1.1)

| 폰트 | 파일 | 배포처 |
|---|---|---|
| Pretendard | Regular·SemiBold·Bold·ExtraBold (.otf) | https://github.com/orioncactus/pretendard |
| Noto Sans KR | Regular·Bold (.otf, 고정 굵기) | https://github.com/notofonts/noto-cjk |
| Black Han Sans | Regular (.ttf) | https://github.com/google/fonts (ofl/blackhansans) |
| Do Hyeon | Regular (.ttf) | https://github.com/google/fonts (ofl/dohyeon) |
| Nanum Gothic | Regular·Bold (.ttf) | https://github.com/google/fonts (ofl/nanumgothic) |

OFL 폰트는 상업적 영상에 자유롭게 쓸 수 있습니다. 폰트 파일만 따로 판매하는 것은 금지입니다.
사용자가 직접 가져온 폰트의 상업 이용 가능 여부는 사용자가 확인해야 합니다.
