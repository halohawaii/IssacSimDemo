@echo off
setlocal EnableDelayedExpansion

echo ========================================
echo  Isaac Sim 4.5 环境配置 (Python 3.10)
echo ========================================

:: 启用 Windows 长路径支持提示
reg query "HKLM\SYSTEM\CurrentControlSet\Control\FileSystem" /v LongPathsEnabled 2>nul | find "0x1" >nul
if errorlevel 1 (
    echo [警告] 建议启用 Windows 长路径支持，否则安装可能失败。
    echo        以管理员身份运行: reg add HKLM\SYSTEM\CurrentControlSet\Control\FileSystem /v LongPathsEnabled /t REG_DWORD /d 1 /f
    echo.
)

:: 使用项目 pip 配置（清华镜像 + NVIDIA 源）
set "PIP_CONFIG_FILE=%~dp0pip.ini"
set "OMNI_KIT_ACCEPT_EULA=YES"

:: 创建虚拟环境
if not exist "%~dp0env_isaacsim\Scripts\python.exe" (
    echo [1/4] 创建虚拟环境 env_isaacsim ...
    python -m venv "%~dp0env_isaacsim"
    if errorlevel 1 (
        echo [错误] 虚拟环境创建失败，请确认 Python 3.10 已安装。
        exit /b 1
    )
) else (
    echo [1/4] 虚拟环境已存在，跳过创建。
)

call "%~dp0env_isaacsim\Scripts\activate.bat"

echo [2/4] 升级 pip ...
python -m pip install --upgrade pip

echo [3/4] 安装 PyTorch (CUDA 12.1) ...
python -m pip install torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cu121

echo [4/4] 安装 Isaac Sim 4.5.0 (约 15GB+, 请耐心等待) ...
python -m pip install "isaacsim[all,extscache]==4.5.0" --extra-index-url https://pypi.nvidia.com

echo [5/5] 安装 Isaac Sim 额外依赖 ...
python -m pip install requests

if errorlevel 1 (
    echo [错误] Isaac Sim 安装失败，请检查网络或长路径设置。
    exit /b 1
)

echo.
echo ========================================
echo  安装完成！
echo  激活环境: env_isaacsim\Scripts\activate
echo  启动 GUI:  run_isaacsim.bat
echo  运行示例:  run_demo.bat
echo ========================================
