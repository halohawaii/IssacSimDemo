@echo off
setlocal
echo 移除 omni 自带旧版 MSVC 运行时 (避免 MSVCP140 冲突) ...
set "OMNI=%~dp0env_isaacsim\Lib\site-packages\omni"
for %%f in (msvcp140.dll msvcp140_1.dll msvcp140_2.dll msvcp140_atomic_wait.dll msvcp140_codecvt_ids.dll vcruntime140.dll vcruntime140_1.dll) do (
    if exist "%OMNI%\%%f" (
        if not exist "%OMNI%\%%f.bak" move "%OMNI%\%%f" "%OMNI%\%%f.bak" >nul
        del "%OMNI%\%%f" >nul 2>&1
    )
)
echo 完成。系统将使用 C:\Windows\System32 中的 VC++ 运行时。
