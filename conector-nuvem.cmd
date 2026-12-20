@echo off
rem Abre o conector deste computador ligado ao painel publicado na Cloudflare.
setlocal
cd /d "%~dp0connector"
if "%PAINEL_VENV%"=="" set "PAINEL_VENV=%USERPROFILE%\.venvs\painel"
if not exist "%PAINEL_VENV%\Scripts\pythonw.exe" (
  echo Abra iniciar-local.cmd uma vez para preparar o ambiente.
  pause
  exit /b 1
)
start "" "%PAINEL_VENV%\Scripts\pythonw.exe" -m conector https://painel-financeiro.vitordutra1125.workers.dev
