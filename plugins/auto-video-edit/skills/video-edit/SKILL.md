---
name: video-edit
description: 영상 자동 편집 — 필요한 무료 도구(FFmpeg·Whisper·HyperFrames·yt-dlp·폰트)를 동의를 받아 설치하고, 작업 폴더를 만들고, 레퍼런스(폴더 영상·유튜브·인스타 링크)·폰트·자막 스타일·색감을 물어본 뒤, 말하는 영상(무음 자르기·음성 자막) 또는 클립 모음(잇기·카피 자막)을 자동으로 편집해 MP4로 내보낸다. "영상 편집해 줘", "자동 편집", "자막 넣어 줘", "무음 잘라 줘", "클립 이어 줘", "영상 편집 세팅", "video edit" 요청에 사용.
---

# 영상 자동 편집

편집을 모르는 사람도 쓸 수 있게, 질문은 짧게 하고 선택지와 기본값을 함께 준다. 안내와 질문은 사용자의 언어(기본 한국어)로 한다.

`SKILL_DIR` = 이 SKILL.md가 있는 폴더. 스크립트는 `SKILL_DIR/scripts/`에 있다.
공용 데이터 폴더 = 홈 폴더의 `.auto-video-edit`(Windows `%USERPROFILE%\.auto-video-edit\`, 리눅스 `~/.auto-video-edit/`). 폰트·로그·설정이 들어 있다. Windows에서 AppData가 아닌 이유는 `references/setup-windows.md`의 "Windows 함정" 참고.

## 운영체제
Windows 10/11과 리눅스를 지원한다(macOS는 아직 아님). 먼저 운영체제를 확인한다.
- 각 문서의 명령은 **Windows 표기**다(`python "SKILL_DIR\scripts\x.py"`).
- **리눅스에서는** 이렇게 바꿔 실행한다.
  - `python` 대신 `PY`를 쓴다. `PY`는 `check_env.sh`가 알려 준 `items.python.command`다(보통 `~/.auto-video-edit/venv/bin/python`, 없으면 `python3`).
  - 경로의 `\`는 `/`로 바꾼다.
  - 명령은 bash로 실행한다.
  - 예: `"$PY" "SKILL_DIR/scripts/probe.py" --project "<프로젝트>"`
- 폰트가 없을 때 쓰는 대체 폰트는 Windows가 **맑은 고딕**, 리눅스가 **Noto Sans KR**(설치 단계에서 받는 무료 폰트)이다. 안내 문구에는 실제 대체 폰트 이름을 쓴다(결과 JSON `font.fallback_to`).

## 진행 순서

| 단계 | 할 일 | 자세한 방법 | 상태 |
|---|---|---|---|
| 1 | 환경 점검·설치 | Windows `references/setup-windows.md` / 리눅스 `references/setup-linux.md` | 사용 가능 |
| 2 | 작업 폴더 | 아래 "2단계" | 사용 가능 |
| 3-0 | 레퍼런스 확인(폴더 → "더 있나요?" → 링크·파일, 링크 내용은 watch) | `references/reference-analysis.md` | 사용 가능 |
| 3 | 스타일 문답(비율·자막·폰트·스타일·색·배경음·전환·타이틀/엔딩 카드) + 자막·카드 미리보기 | `references/interview.md` | 사용 가능 |
| 4-② | 자동 편집: 클립 모음 | `references/pipeline-clips.md` | 사용 가능 |
| 4-① | 자동 편집: 말하는 영상(무음 자르기·음성 자막) | `references/pipeline-talking.md` | 사용 가능 |
| 5 | 검수·수정 + 레퍼런스 색감 질문 | `references/review.md` | 사용 가능 |

레퍼런스가 있으면 3-0 → 3 → 4 → 5 순서로, 편집본을 보여 준 뒤에 **색감을 따라갈지 묻는다**(묻지 않고 적용 금지).

### 클립 모음 한눈에 (자세한 것은 각 문서)
1. `probe.py --project <dir> --write-plan` → 클립 표 + `작업기록\edit_plan.json` 초안
2. 문답(`interview.md`) → 순서·구간·카피·설정을 계획에 반영. 폰트·스타일은 `captions.py preview`로 한 장 비교
3. `assemble.py --project <dir> --dry-run` → 타임라인·자막 시각 표로 확인
4. `assemble.py --project <dir>` → `완성본\<프로젝트>_vNN.mp4` + 검수 자료(콘택트시트·장면 3장·음량)
5. 결과 JSON의 `font.fallback_to`가 있으면 폰트 대체 안내, `warnings`는 모두 알린다

### 말하는 영상 한눈에
1. `talking.py silence` → 잘라 낼 구간 표를 먼저 보여 주고 확인
2. `talking.py transcribe` → Whisper turbo 받아쓰기(처음엔 모델 약 1.6GB 내려받음을 미리 알림)
3. `talking.py plan` → 남길 구간 + 자막 표. 자막 문구 전체를 채팅에 보여 주고 틀린 곳을 고침
4. 문답(폰트·스타일·위치·배경음) → `assemble.py --dry-run` → `assemble.py` → 검수. 말하는 영상에는 자막 스타일 '단어 팝업'을 추천한다(실제 단어 시간에 맞춰 바뀜)

### 타이틀·엔딩 카드
- 설정의 `title_card`·`ending_card`가 있으면 `assemble.py`가 HyperFrames로 카드를 만들어 넣는다(겹치기 = 투명 MOV를 영상 위에, 따로 한 장면 = 앞뒤에 붙임). 문구가 같으면 다시 만들지 않는다.
- 첫 카드 렌더는 30~60초 걸리고 인터넷이 필요하다고 미리 알린다. HyperFrames 사용 통계는 `DO_NOT_TRACK=1`로 끈 채 실행한다.
- 카드 렌더가 실패하면(Node·Chrome 문제) 오류를 보여 주고, 카드 없이 만들지 물어본다.

## 항상 지킬 것
- **설치·다운로드는 먼저 보여 주고 동의를 받는다.** 항목, 대략 용량, 실행할 명령을 표로 보여 준다. Whisper처럼 큰 것은 따로 한 번 더 묻는다.
- **원본 폴더의 파일은 읽기만 한다.** 수정·이동·삭제하지 않는다.
- 레퍼런스 영상은 **스타일 분석에만** 쓰고 결과물에 넣지 않는다.
- 막히면 멈추고, **어느 단계·어느 명령에서 어떤 오류로 막혔는지** 그대로 보여 준다.
- API 키·로그인 쿠키는 자동으로 쓰지 않는다. 키를 채팅이나 명령줄에 출력하지 않는다.
- 스크립트 실행 때는 환경 변수 `DO_NOT_TRACK=1`을 넣는다(도구 사용 통계 전송 끄기).

## 1단계: 환경 점검·설치
1. 점검 실행:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "SKILL_DIR\scripts\check_env.ps1"
   ```
   리눅스:
   ```bash
   bash "SKILL_DIR/scripts/check_env.sh"
   ```
   결과 JSON의 `items`를 표로 보여 준다(도구 / 상태 / 버전 / 필요한 것).
2. `missing`이 비어 있으면 2단계로 간다.
3. 비어 있지 않으면 설치 문서를 읽고 그 순서대로 동의를 받아 설치한다.
   - Windows: `references/setup-windows.md`. **`in_claude_desktop_msix`가 true이면 반드시 그 문서의 "Windows 함정" 방법으로 설치한다.**
   - 리눅스: `references/setup-linux.md`. **관리자 권한이 필요한 항목은 `sudo` 값에 따라 실행 방법이 다르다.**
4. 설치 후 점검을 다시 실행해 버전 표를 보여 준다. 리눅스는 이때 `items.python.command`를 `PY`로 기억한다.

## 2단계: 작업 폴더
1. 프로젝트 이름과 위치를 묻는다. 기본 위치는 `문서\영상편집`이고, 지난번 위치가 있으면 그것을 기본값으로 쓴다.
2. 실행:
   ```powershell
   python "SKILL_DIR\scripts\make_workspace.py" --name "<프로젝트이름>" [--root "<위치>"]
   ```
3. 결과 JSON의 폴더 목록을 보여 주고, 각 폴더에 무엇을 넣는지 안내한다.
   - `원본`: 편집할 영상
   - `레퍼런스`: 따라 하고 싶은 스타일의 영상(링크는 채팅으로)
   - `음악`: 배경음 파일(쓸 권리가 있는 것)
   - `폰트`: 쓰고 싶은 폰트 파일(.ttf/.otf, 선택)
   - `완성본`: 결과물
   - `작업기록`: 중간 파일·명령 기록
4. 이미 있는 프로젝트이면 `project.json`을 덮어쓰지 않고, 저장된 설정을 읽어 "지난번 설정으로 진행할까요?"라고 묻는다.

## 폰트 규칙 (모든 단계 공통)
- 기본 무료 폰트(OFL)는 설치 단계에서 공용 데이터 폴더의 `fonts`에 받는다. Windows는 시스템에 설치하지 않고 파일로 쓴다. 리눅스는 카드 렌더(Chrome)도 찾을 수 있게 `~/.local/share/fonts/auto-video-edit/`에도 등록한다. 부르는 이름·굵기·FFmpeg 옵션은 `references/fonts.md`.
- 사용자가 폰트를 바꾸고 싶어 하면 분위기에 맞는 3~4개를 추천하고 미리보기로 비교하게 한다. 사용자 폰트는 파일 첨부(`폰트\`) 또는 PC 설치 폰트 이름으로 쓴다.
- FFmpeg는 없는 폰트를 **오류 없이 다른 폰트로 대체**한다. 렌더 로그(`-v verbose`의 `fontselect:`)로 실제 폰트를 확인한다. 고른 폰트가 없으면 **대체 폰트(Windows 맑은 고딕, 리눅스 Noto Sans KR)로 진행한 뒤** 이렇게 알린다(예는 Windows): "선택하신 ○○ 폰트가 이 PC에 없어서 맑은 고딕으로 바꿔 만들었어요. 원하시면 그 폰트를 설치하시거나 폰트 파일(.ttf/.otf)을 주세요. 그 폰트로 다시 만들어 드릴게요." 파일을 받으면 자막만 다시 렌더한다.
- 사용자 폰트는 상업 이용이 되는지 사용자가 확인하도록 한 줄로 안내한다.
