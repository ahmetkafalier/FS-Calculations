@echo off
rem VEP'i yerelde baslatir: ilk calistirmada sanal ortami kurar, sonra tarayicida acar.
rem Gerekli: Python 3.12 ya da ustu (python.org; kurarken "Add python.exe to PATH" isaretli). Node.js gerekmez.
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto :python_yok

if not exist ".venv\Scripts\python.exe" (
  %PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" || goto :python_eski
  echo Ilk kurulum: sanal ortam olusturuluyor, paketler indiriliyor ^(birkac dakika^)...
  %PY% -m venv .venv || goto :hata
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
)
rem Her acilista bagimliliklari esitle (git pull sonrasi yeni paket olabilir); guncelse birkac saniye surer.
".venv\Scripts\python.exe" -m pip install -q -e ".[api]" || goto :hata

".venv\Scripts\vep.exe" serve --workspace calisma_alani --port 8000 --open
goto :eof

:python_yok
echo Python bulunamadi. https://www.python.org/downloads/ adresinden Python 3.12+ kur ("Add python.exe to PATH" isaretli).
pause
exit /b 1
:python_eski
echo Python 3.12 ya da ustu gerekli. https://www.python.org/downloads/
pause
exit /b 1
:hata
echo Kurulum basarisiz oldu. Ustteki hata mesajini kontrol et.
pause
exit /b 1
