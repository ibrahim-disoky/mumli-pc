@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Mumli PC - setup

echo.
echo  ============================================================
echo   Mumli PC / مُملي للكمبيوتر - إعداد أول مرة
echo  ============================================================
echo.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo [!] Python غير مثبت على الجهاز.
  echo     نزّل Python 3.10 او احدث من: https://www.python.org/downloads/windows/
  echo     اثناء التثبيت علّم على: Add python.exe to PATH
  echo     ثم شغّل هذا الملف مرة اخرى.
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/4] انشاء بيئة العمل .venv ...
  %PY% -m venv .venv
  if errorlevel 1 goto fail
) else (
  echo [1/4] بيئة العمل موجودة.
)

echo [2/4] تحديث pip ...
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
if errorlevel 1 goto fail

echo [3/4] تثبيت المكتبات (مرة واحدة، تحتاج إنترنت) ...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail

echo [4/4] تنزيل النموذج العربي (مرة واحدة، تحتاج إنترنت) ...
".venv\Scripts\python.exe" download_model.py --model turbo
if errorlevel 1 goto fail

echo.
echo  تم الاعداد. شغّل run.bat بعد ذلك، ويعمل البرنامج بلا إنترنت.
echo.
pause
exit /b 0

:fail
echo.
echo  [!] حدث خطأ في خطوة سابقة. راجع الرسائل اعلاه.
echo      اذا كان الخطأ في تنزيل النموذج، يمكنك تشغيل install.bat مرة اخرى.
echo.
pause
exit /b 1
