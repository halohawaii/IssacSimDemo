@echo off
setlocal EnableDelayedExpansion

echo ========================================
echo  迁移虚拟环境到 python.org Python 3.10
echo ========================================

if not exist "C:\Python310\python.exe" (
    echo [错误] 未找到 C:\Python310\python.exe
    exit /b 1
)

if exist "%~dp0env_isaacsim_old" (
    echo [信息] env_isaacsim_old 已存在，跳过备份。
) else if exist "%~dp0env_isaacsim" (
    echo [1/4] 备份旧环境 ...
    move "%~dp0env_isaacsim" "%~dp0env_isaacsim_old"
)

if not exist "%~dp0env_isaacsim\Scripts\python.exe" (
    echo [2/4] 创建新虚拟环境 ...
    "C:\Python310\python.exe" -m venv "%~dp0env_isaacsim"
)

if exist "%~dp0env_isaacsim_old\Lib\site-packages" (
    echo [3/4] 迁移已安装的包 (约需 1-2 分钟) ...
    if exist "%~dp0env_isaacsim\Lib\site-packages" rmdir /s /q "%~dp0env_isaacsim\Lib\site-packages"
    xcopy /E /I /Q /Y "%~dp0env_isaacsim_old\Lib\site-packages" "%~dp0env_isaacsim\Lib\site-packages"
)

echo [4/4] 迁移启动脚本 ...
for %%f in (isaacsim.exe isaacsim-script.py pip.exe pip3.exe pip3.10.exe) do (
    if exist "%~dp0env_isaacsim_old\Scripts\%%f" copy /Y "%~dp0env_isaacsim_old\Scripts\%%f" "%~dp0env_isaacsim\Scripts\" >nul
)

call "%~dp0env_isaacsim\Scripts\activate.bat"
python -m pip install --upgrade pip requests

echo.
echo 迁移完成。请运行 run_isaacsim.bat 测试。
pause
