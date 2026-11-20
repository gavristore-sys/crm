@echo off
rem Pasang uploader di PC ini. Jalankan lewat Command Prompt (cd C:\unggah_dbf dulu):
rem   pasang_uploader.bat keuangan | sj_cirebon | sj_gbu | sj_cilacap  [alamat python.exe bila tidak ketemu otomatis]
rem Langkah: (1) cari Python, (2) buat unggah_config.json, (3) uji baca sekali, (4) pasang jadwal tiap jam.
setlocal enabledelayedexpansion
if "%~1"=="" (echo Pemakaian: pasang_uploader.bat keuangan^|sj_cirebon^|sj_gbu^|sj_cilacap [python.exe] & exit /b 1)
cd /d "%~dp0"
set PY=
if not "%~2"=="" set PY=%~2
if not defined PY for /f "delims=" %%i in ('where python 2^>nul ^| findstr /v /i "WindowsApps"') do if not defined PY set PY=%%i
if not defined PY for /f "delims=" %%i in ('py -c "import sys;print(sys.executable)" 2^>nul') do if not defined PY set PY=%%i
if not defined PY for /d %%d in ("%LOCALAPPDATA%\Programs\Python\Python3*" C:\Python3* C:\Python\Python3* "%LOCALAPPDATA%\Programs\Python\Python3*" "%ProgramFiles%\Python3*" "%ProgramFiles(x86)%\Python3*") do if exist "%%~d\python.exe" set PY=%%~d\python.exe
if not defined PY if exist "%LOCALAPPDATA%\Python\bin\python.exe" set PY=%LOCALAPPDATA%\Python\bin\python.exe
if not defined PY (
  echo Python tidak ditemukan di PC ini.
  echo - Bila sudah terpasang, jalankan: pasang_uploader.bat %1 "C:\alamat\python.exe"
  echo - Bila belum: pasang Python 3.8.x ^(versi terakhir yang jalan di Windows 7, centang "Add Python to PATH"^),
  echo   lalu jalankan:  pip install psycopg2-binary   dan ulangi perintah ini.
  exit /b 1
)
echo Python: %PY%
"%PY%" -c "import psycopg2" 2>nul
if errorlevel 1 (
  echo Modul psycopg2 belum ada. Jalankan dulu:  "%PY%" -m pip install psycopg2-binary
  exit /b 1
)
if exist "C:\unggah_dbf\unggah_config.json" (
  "%PY%" buat_config.py %1 --dari "C:\unggah_dbf\unggah_config.json"
) else (
  "%PY%" buat_config.py %1
)
if errorlevel 1 exit /b 1
> "%~dp0jalan_senyap.vbs" echo Set sh = CreateObject("WScript.Shell")
>> "%~dp0jalan_senyap.vbs" echo sh.Run """%PY%"" ""%~dp0unggah_dbf.py""", 0, False
echo.
echo Uji baca pertama (bisa beberapa menit):
"%PY%" unggah_dbf.py
schtasks /delete /f /tn "JTC Unggah DBF" >nul 2>&1
schtasks /create /f /tn "JTC Unggah DBF" /sc hourly /st 08:05 /tr "wscript.exe \"%~dp0jalan_senyap.vbs\""
powercfg /change standby-timeout-ac 0
echo.
echo Selesai. Jadwal: tiap jam menit ke-05. Hasil ada di unggah_log.txt
pause
