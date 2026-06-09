@echo off

setlocal



set "PIP_CONFIG_FILE=%~dp0pip.ini"

set "OMNI_KIT_ACCEPT_EULA=YES"

set "PYTHONUTF8=1"

set "PYTHONIOENCODING=utf-8"

set "PATH=C:\Windows\System32;C:\Windows\SysWOW64;%PATH%"



call "%~dp0env_isaacsim\Scripts\activate.bat"

chcp 65001 >nul



REM 画质说明：

REM   Kit 默认渲染 1280x720 + DLSS Performance，窗口再大也会糊。

REM   下面参数：渲染跟随视口 + DLAA 原生抗锯齿 + 100%% 渲染比例。

REM 可选初始窗口尺寸：set ISAAC_WIDTH=1920 & set ISAAC_HEIGHT=1080

set ISAAC_WIDTH=2560 & set ISAAC_HEIGHT=1440

set "ISAAC_ARGS=--/renderer/multiGpu/enabled=false"

set "ISAAC_ARGS=%ISAAC_ARGS% --/app/window/noResize=false"

set "ISAAC_ARGS=%ISAAC_ARGS% --/app/viewport/defaults/fillViewport=true"

set "ISAAC_ARGS=%ISAAC_ARGS% --/app/renderer/resolution/width=0"

set "ISAAC_ARGS=%ISAAC_ARGS% --/app/renderer/resolution/height=0"

set "ISAAC_ARGS=%ISAAC_ARGS% --/app/renderer/resolution/multiplier=1.0"

set "ISAAC_ARGS=%ISAAC_ARGS% --/app/viewport/defaults/resolutionScale=1.0"

set "ISAAC_ARGS=%ISAAC_ARGS% --/rtx/post/aa/op=4"

set "ISAAC_ARGS=%ISAAC_ARGS% --/rtx/post/aa/sharpness=0.5"



if defined ISAAC_WIDTH (

  set "ISAAC_ARGS=%ISAAC_ARGS% --/app/window/width=%ISAAC_WIDTH%"

)

if defined ISAAC_HEIGHT (

  set "ISAAC_ARGS=%ISAAC_ARGS% --/app/window/height=%ISAAC_HEIGHT%"

)



isaacsim isaacsim.exp.full %ISAAC_ARGS%

