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
python "%~dp0scripts\visual_effects_demo.py"
