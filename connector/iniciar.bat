@echo off
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" 2>nul
if errorlevel 1 (
  echo Instale o Python 3.11 ou mais novo em https://www.python.org/downloads/ e abra este arquivo de novo.
  pause
  exit /b 1
)
if not exist .venv\ok (
  echo Preparando o conector. Isso so acontece na primeira vez...
  %PY% -m venv .venv || goto erro
  .venv\Scripts\python -m pip install --quiet -r requirements.txt || goto erro
  echo ok> .venv\ok
)
start "" .venv\Scripts\pythonw -m conector
exit /b 0
:erro
echo Nao foi possivel preparar o conector. Verifique sua internet e tente de novo.
pause
