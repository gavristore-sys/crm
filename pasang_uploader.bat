@echo off
rem Pasang uploader di PC ini. Pemakaian (klik dua kali tidak cukup, jalankan lewat Command Prompt di folder ini):
rem   pasang_uploader.bat keuangan | sj_cirebon | sj_gbu | sj_cilacap
rem Langkah: (1) buat unggah_config.json untuk PC ini, (2) uji baca sekali, (3) pasang jadwal tiap jam.
setlocal
if "%~1"=="" (echo Pemakaian: pasang_uploader.bat keuangan^|sj_cirebon^|sj_gbu^|sj_cilacap & exit /b 1)
cd /d "%~dp0"
set PY=
for /f "delims=" %%i in ('where python 2^>nul') do if not defined PY set PY=%%i
if not defined PY (echo Python tidak ditemukan. Pasang Python dulu. & exit /b 1)
echo Python: %PY%
if exist "C:\unggah_dbf\unggah_config.json" (
  python buat_config.py %1 --dari "C:\unggah_dbf\unggah_config.json"
) else (
  python buat_config.py %1
)
if errorlevel 1 exit /b 1
> "%~dp0jalan_senyap.vbs" echo Set sh = CreateObject("WScript.Shell")
>> "%~dp0jalan_senyap.vbs" echo sh.Run """%PY%"" ""%~dp0unggah_dbf.py""", 0, False
echo.
echo Uji baca pertama (bisa beberapa menit, berkas yang sama tidak dikirim ulang nanti):
python unggah_dbf.py
schtasks /delete /f /tn "JTC Unggah DBF" >nul 2>&1
schtasks /create /f /tn "JTC Unggah DBF" /sc hourly /st 08:05 /tr "wscript.exe \"%~dp0jalan_senyap.vbs\""
powercfg /change standby-timeout-ac 0
echo.
echo Selesai. Jadwal: tiap jam menit ke-05. Hasil ada di unggah_log.txt
pause
