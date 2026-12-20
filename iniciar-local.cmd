@echo off
rem Abre o painel neste computador: banco e servidor. O conector tem atalho proprio (conector-nuvem.cmd);
rem para usa-lo com este painel local, rode: iniciar-local.cmd conector
rem Os dados ficam em %USERPROFILE%\.painel-financeiro
setlocal
cd /d "%~dp0"
if "%PAINEL_VENV%"=="" set "PAINEL_VENV=%USERPROFILE%\.venvs\painel"
set "PY=%PAINEL_VENV%\Scripts\python.exe"
if not exist "%PY%" (
  py -3.12 -m venv "%PAINEL_VENV%" || goto erro
  "%PY%" -m pip install --quiet -r backend\requirements.txt -r connector\requirements.txt || goto erro
)
if not exist scripts\devdb\node_modules call npm ci --prefix scripts\devdb || goto erro
if not exist frontend\dist\index.html (
  call npm ci --prefix frontend || goto erro
  call npm run build --prefix frontend || goto erro
)
if not exist "%USERPROFILE%\.painel-financeiro" mkdir "%USERPROFILE%\.painel-financeiro"
start "Painel - banco" /min node scripts\devdb\server.mjs 55432 "%USERPROFILE%\.painel-financeiro\banco"
set "DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:55432/postgres?sslmode=disable"
set "APP_URL=http://localhost:8000"
set ENV=development
rem Neste computador a confirmacao de e-mail e opcional. Em producao ela e sempre obrigatoria.
set REQUIRE_EMAIL_VERIFICATION=false
timeout /t 6 /nobreak >nul
cd backend
"%PY%" -m alembic upgrade head || goto erro
start "Painel - servidor" /min "%PY%" -m uvicorn app.main:app --port 8000 --no-server-header
cd ..\connector
if /i "%~1"=="conector" start "" "%PAINEL_VENV%\Scripts\pythonw.exe" -m conector
timeout /t 6 /nobreak >nul
start "" http://localhost:8000
echo Pronto. Para ativar o envio de e-mails, abra configurar-email.cmd
echo Para encerrar, feche as janelas "Painel - banco" e "Painel - servidor".
pause
exit /b 0
:erro
echo Nao foi possivel iniciar. Veja a mensagem acima.
pause
exit /b 1
