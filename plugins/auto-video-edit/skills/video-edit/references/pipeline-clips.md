# 4단계 ②: 클립 모음 편집

AI 생성 클립·짧은 촬영본을 이어 붙이고 카피 자막·배경음을 넣는다. 모두 FFmpeg로 처리한다.

## 순서
1. **점검·초안**
   ```powershell
   python "SKILL_DIR\scripts\probe.py" --project "<프로젝트>" --write-plan
   ```
   클립 수·길이·화면 크기·소리 유무, 음악 폴더 파일 목록, 경고(읽을 수 없는 파일, 비율 차이)를 보여 준다.
   `edit_plan.json`이 이미 있으면 덮어쓰지 않는다(새로 만들려면 `--force`).
2. **문답** — `references/interview.md` (순서·구간, 비율, 자막, 폰트·스타일, 배경음, 전환)
3. **계획 확정** — 문답 결과를 `작업기록\edit_plan.json`에 쓴다. 이번 영상에만 쓸 설정은 `settings`에 넣는다(렌더 후 project.json 설정으로 저장되어 "지난번 설정"이 된다).
4. **미리 계산**
   ```powershell
   python "SKILL_DIR\scripts\assemble.py" --project "<프로젝트>" --dry-run
   ```
   `timeline`(컷 / 파일 / 사용 구간 / 시작 시각)과 `captions`(시작~끝 / 문구), 총 길이, 출력 파일 이름을 표로 보여 주고 확인받는다.
5. **렌더**
   ```powershell
   python "SKILL_DIR\scripts\assemble.py" --project "<프로젝트>"
   ```
   15초 영상 기준 약 25초 걸린다(클립 처음 변환 포함). 같은 클립·구간은 `작업기록\_cache\`에 남아 다음 수정부터 빨라진다.
6. **검수** — `references/review.md`

## 스크립트가 하는 일
| 단계 | 처리 |
|---|---|
| 클립 변환 | 사용 구간만 잘라 출력 크기·30fps·yuv420p로 맞춤(fill = 가운데 기준 잘라 채움, pad = 검은 띠, blur = 흐린 같은 화면을 뒤에 깔기). 소리 48kHz 스테레오, 소리 없는 클립엔 무음 트랙 |
| 잇기 | 하드컷 = concat, 크로스페이드 = xfade(화면) + acrossfade(소리), 기본 0.3초 |
| 자막 | 계획의 카피 → ASS 파일(`작업기록\vNN\captions.ass`) → subtitles 필터. 크로스페이드 구간에서는 앞뒤 자막이 겹치지 않게 반씩 나눔 |
| 폰트 확인 | 렌더 전에 한 장면을 그려 실제 쓰인 폰트를 확인. 없으면 대체 폰트(Windows 맑은 고딕, 리눅스 Noto Sans KR)로 바꾸고 `font.fallback_to`에 기록 |
| 배경음 | 반복 재생으로 길이 맞춤 → 0.4초 페이드인, 끝 1.5초 페이드아웃 → 클립 소리와 섞기(normalize=0) |
| 음량 | loudnorm 2회 측정 방식으로 -14 LUFS, 피크 -2 dB 목표(AAC 인코딩 뒤 -1.5 dB 아래). 소리가 거의 없으면 건너뜀 |
| 내보내기 | `완성본\<프로젝트>_vNN.mp4` — H.264 CRF 18 yuv420p 30fps, AAC 192k 48kHz, faststart |
| 기록 | `작업기록\vNN\`: edit_plan.json(그때 계획), captions.ass, render.log, result.json, 검수 이미지 |

## 결과 JSON에서 볼 것
- `font.check.status`: `ok` / `fallback`(→ 대체 폰트로 바꿈, 안내 필수) / `unverified`(PC 설치 폰트 이름이 달라 확인만 못 함)
- `warnings`: 비율 맞춤, 지원 예정 기능(레퍼런스 자막 스타일), 음량 맞춤 생략 등. 모두 사용자에게 알린다.
- `cards`: 타이틀·엔딩 카드의 방식(`overlay`·`card`)과 화면에 나오는 시각(`at`). 카드 파일은 `작업기록\_cards\`에 남고, 문구·크기·폰트가 같으면 다시 렌더하지 않는다.
- `review`: 콘택트시트·대표 장면 3장·측정 음량

## 수정 요청 처리
| 요청 예 | 바꿀 곳 |
|---|---|
| "2번 클립 1초 줄여" | `clips[1].out` (또는 `in`) |
| "3번이랑 1번 순서 바꿔" | `clips` 순서. 자막의 `clip` 번호도 함께 고친다 |
| "자막 크게" / "위로" | `settings.caption_size` = `L` / `caption_position` = `top` |
| "음악 작게" | `settings.bgm_volume` 0.35 → 0.2 |
| "부드럽게 넘어가게" | `settings.transition` = `crossfade` |
고친 뒤 `--dry-run` → 렌더. 새 버전(v02, v03…)으로 저장되고 이전 버전은 남는다.
