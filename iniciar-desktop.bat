@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title RTL Visualizer

set "VPY="
set "BUNDLED="
if exist "python\python.exe" (
  set "VPY=python\python.exe"
  set "BUNDLED=1"
)
if defined VPY goto :run

set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo Python 3.11+ nao encontrado.
  echo Instale em https://www.python.org/downloads/ e marque "Add python.exe to PATH".
  pause
  exit /b 1
)

if not exist "backend\.venv\Scripts\python.exe" (
  echo Criando ambiente virtual do backend...
  %PY% -m venv "backend\.venv"
  if errorlevel 1 goto :erro
)

set "VPY=backend\.venv\Scripts\python.exe"
echo Instalando dependencias do backend...
"%VPY%" -m pip install --disable-pip-version-check -q -r "backend\requirements.txt"
if errorlevel 1 goto :erro
echo Instalando janela desktop ^(pywebview^)...
"%VPY%" -m pip install --disable-pip-version-check -q -r "backend\requirements-desktop.txt"
if errorlevel 1 echo Aviso: pywebview nao instalou; usarei o navegador padrao.

:run
rem Ferramentas EDA portateis (Yosys/Icarus) empacotadas no pacote Windows.
rem Execucao local sem container: use apenas com RTL proprio/confiavel.
if exist "tools\bin\yosys.exe" (
  set "RTLV_YOSYS_BIN=%~dp0tools\bin\yosys.exe"
  set "RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1"
)
if exist "tools\bin\iverilog.exe" (
  set "RTLV_IVERILOG_BIN=%~dp0tools\bin\iverilog.exe"
  set "RTLV_ALLOW_UNSANDBOXED_SIMULATION=1"
  set "PATH=%~dp0tools\bin;%PATH%"
)

if not exist "frontend\dist\index.html" (
  where npm >nul 2>nul
  if errorlevel 1 (
    echo A interface nao foi compilada e o Node.js/npm nao foi encontrado.
    echo Instale Node.js 20+ ^(https://nodejs.org^) ou use o pacote portatil.
    pause
    exit /b 1
  )
  echo Compilando a interface...
  pushd "frontend"
  call npm install --no-audit --no-fund
  if errorlevel 1 ( popd & goto :erro )
  call npm run build
  if errorlevel 1 ( popd & goto :erro )
  popd
)

echo Abrindo RTL Visualizer...
"%VPY%" "desktop.py"
if errorlevel 1 goto :erro
exit /b 0

:erro
echo Falha ao iniciar o RTL Visualizer.
pause
exit /b 1
