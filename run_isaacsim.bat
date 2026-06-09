@echo off
setlocal

set "PIP_CONFIG_FILE=%~dp0pip.ini"
set "OMNI_KIT_ACCEPT_EULA=YES"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PATH=C:\Windows\System32;C:\Windows\SysWOW64;%PATH%"

call "%~dp0fix_msvc.bat"
call "%~dp0env_isaacsim\Scripts\activate.bat"
chcp 65001 >nul

echo.
echo 首次启动需编译着色器，约 2-3 分钟，请耐心等待...
echo.

isaacsim isaacsim.exp.base --/app/window/width=1280 --/app/window/height=720 --/renderer/multiGpu/enabled=false
