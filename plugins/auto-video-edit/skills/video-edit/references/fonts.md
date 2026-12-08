# 기본 폰트와 FFmpeg에서 부르는 이름

폴더: Windows `%USERPROFILE%\.auto-video-edit\fonts\` (시스템에 설치하지 않음) / 리눅스 `~/.auto-video-edit/fonts/` (+ `~/.local/share/fonts/auto-video-edit/`에 사용자 폰트로 등록)
스크립트는 이 폴더와 프로젝트 `폰트` 폴더를 `작업기록/_fonts`로 모아 상대 경로로 넘기므로, 아래 경로 이스케이프는 직접 명령을 짤 때만 필요하다.
FFmpeg 자막 필터에서 `fontsdir='<폴더>'` + `force_style='FontName=<이름>,Bold=<0|-1>'`로 쓴다.
경로는 슬래시(`/`)로 바꾸고 드라이브 콜론은 `\:`로 이스케이프한다. 예: `C\:/Users/me/.auto-video-edit/fonts`

| 분위기 | FontName | Bold=0 | Bold=-1 | 파일 |
|---|---|---|---|---|
| 깔끔·기본 | `Pretendard` | Regular | Bold | Pretendard-Regular/Bold.otf |
| 중간 굵기 | `Pretendard SemiBold` | SemiBold | — | Pretendard-SemiBold.otf |
| 아주 굵게(예능·강조) | `Pretendard ExtraBold` | ExtraBold | — | Pretendard-ExtraBold.otf |
| 정갈한 고딕 | `Noto Sans KR` | Regular | Bold | NotoSansKR-Regular/Bold.otf |
| 두껍고 힘 있게(제목) | `Black Han Sans` | Regular | (가짜 볼드, 쓰지 않음) | BlackHanSans-Regular.ttf |
| 귀엽고 둥글게 | `Do Hyeon` | Regular | (가짜 볼드, 쓰지 않음) | DoHyeon-Regular.ttf |
| 친근한 기본 고딕 | `NanumGothic` | Regular | Bold | NanumGothic-Regular/Bold.ttf |
| 대체(없을 때, Windows) | `Malgun Gothic` | Windows 기본 | | C:\Windows\Fonts\malgun.ttf |
| 대체(없을 때, 리눅스) | `Noto Sans KR` | Regular | Bold | 위 기본 폰트 |

## 실제로 쓰인 폰트 확인
렌더에 `-v verbose`를 붙이면 로그에 `fontselect: (<요청 이름>, …) -> <실제 폰트>`가 나온다.
요청한 이름과 다른 폰트(예: `MalgunGothic`, `ArialMT`)가 나오면 대체된 것이다 → SKILL.md "폰트 규칙"의 안내 문구로 알린다.

2026-12-08 확인 결과: Noto Sans KR 0→Regular, -1→Bold / Pretendard -1→Bold / 없는 이름→MalgunGothic.

## 주의
- 가변(variable) 폰트는 libass가 가장 얇은 굵기(Thin)를 고를 수 있다. 고정 굵기 파일을 쓴다.
- 사용자 폰트 파일은 프로젝트의 `폰트\` 폴더에 넣고, 그 폴더를 `fontsdir`로 준다. 폴더는 하나만 줄 수 있으므로 필요하면 기본 폰트와 같은 임시 폴더에 함께 복사한다.
- PC에 설치된 폰트는 이름만으로 쓸 수 있다. 한글 글리프가 없는 폰트는 추천하지 않는다.
