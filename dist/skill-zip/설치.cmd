@echo off
chcp 65001 >nul
setlocal
set "SRC=%~dp0video-edit"
set "DST=%USERPROFILE%\.claude\skills\video-edit"
if not exist "%SRC%\SKILL.md" (
  echo [오류] 이 파일과 같은 폴더에 video-edit 폴더가 없습니다. 압축을 먼저 모두 풀어 주세요.
  pause
  exit /b 1
)
echo auto-video-edit 스킬을 설치합니다.
echo 설치 위치: %DST%
echo (이미 있으면 새 버전으로 바꿉니다. 작업 폴더와 설정은 그대로 남습니다.)
echo.
robocopy "%SRC%" "%DST%" /MIR /NFL /NDL /NJH /NJS /NP >nul
if %ERRORLEVEL% GEQ 8 (
  echo [오류] 복사하지 못했습니다. 위 경로를 확인해 주세요.
  pause
  exit /b 1
)
echo 설치 완료!
echo Claude Code를 다시 열고 "영상 편집 세팅해 줘"라고 말해 보세요.
echo.
pause