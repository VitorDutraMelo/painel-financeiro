@echo off
rem Cadastra a chave do Brevo e envia um teste. A chave fica em %USERPROFILE%\.painel-financeiro\email.env
setlocal
cd /d "%~dp0backend"
if "%PAINEL_VENV%"=="" set "PAINEL_VENV=%USERPROFILE%\.venvs\painel"
if "%APP_URL%"=="" set "APP_URL=http://localhost:8000"
"%PAINEL_VENV%\Scripts\python.exe" -m app.email_setup
echo.
echo Se o painel ja estava aberto, feche-o e abra iniciar-local.cmd de novo.
pause
