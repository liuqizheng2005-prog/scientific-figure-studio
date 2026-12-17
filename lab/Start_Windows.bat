@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0" || goto :folder
if not exist "Program\launch.py" goto :folder
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="
set "NoDefaultCurrentDirectoryInExePath=1"
set "FOUND="
set "TAG="
set "CHECK=import sys,venv,ensurepip; sys.exit(not (sys.implementation.name=='cpython' and sys.maxsize>2**32 and (3,11)<=sys.version_info[:2]<=(3,14)))"
echo Checking Python… / 正在检查 Python 环境……
for %%V in (3.14 3.13 3.12 3.11) do (
  py -%%V -I -B -X utf8 -c "%CHECK%" >nul 2>&1
  if not errorlevel 1 (
    set "PYEXE=py"
    set "TAG=-%%V"
    goto :launch
  )
)
set "TAG="
for %%V in (314 313 312 311) do (
  for %%P in ("%LocalAppData%\Programs\Python\Python%%V\python.exe" "%ProgramFiles%\Python%%V\python.exe" "%LocalAppData%\Python\pythoncore-%%V-64\python.exe") do (
    if exist "%%~P" (
      set "FOUND=1"
      "%%~P" -I -B -X utf8 -c "%CHECK%" >nul 2>&1
      if not errorlevel 1 (
        set "PYEXE=%%~P"
        goto :launch
      )
    )
  )
)
for %%P in (python.exe python3.exe py.exe) do (
  if not "%%~$PATH:P"=="" (
    "%%~$PATH:P" -I -B -X utf8 -c "import sys" >nul 2>&1
    if not errorlevel 1 set "FOUND=1"
    "%%~$PATH:P" -I -B -X utf8 -c "%CHECK%" >nul 2>&1
    if not errorlevel 1 (
      set "PYEXE=%%~$PATH:P"
      goto :launch
    )
  )
)
if defined FOUND (echo Incompatible or incomplete Python installation. / 现有 Python 版本不兼容或安装不完整。) else (echo Python was not found. / 未找到可用的 Python。)
echo Install standard 64-bit Python 3.11-3.14, then double-click again. / 请安装 64 位 Python 3.11 至 3.14 标准版，然后重新双击。
echo Download / 官方下载 https://www.python.org/downloads/windows/
goto :error
:launch
"%PYEXE%" %TAG% -I -B -X utf8 Program\launch.py
if errorlevel 1 goto :error
popd
exit /b 0
:folder
echo Extract all files together to a writable local folder. / 请先完整解压 ZIP 到本机可写目录，不要单独移动启动文件。
:error
echo Press any key to close. / 按任意键关闭。
pause >nul
exit /b 1
