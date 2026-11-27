@echo off
chcp 65001 >nul
cd /d "%~dp0"
title LightEmerge 判断 - 双击即用

set PY=
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe
if not defined PY (
  where python >nul 2>nul && set PY=python
)
if not defined PY (
  echo.
  echo [!] 没找到 Python。装一个 Python 3.10-3.12，然后 pip install -r requirements-lite.txt
  echo.
  pause
  exit /b 1
)

if not exist "models\lightemerge-decide-0.8b\model.safetensors" (
  echo.
  echo [!] 没找到权重：models\lightemerge-decide-0.8b\model.safetensors
  echo     下载方式见 README「快速开始」，或者设 LE_MODEL_DIR 指向权重目录。
  echo.
  pause
  exit /b 1
)
set LE_MODEL_DIR=%CD%\models\lightemerge-decide-0.8b

echo 正在启动…首次加载模型约 25 秒，之后每条判断 4-10 秒。
"%PY%" lite_window.py
if errorlevel 1 (
  echo.
  echo [x] 启动失败，把上面最后几行红字发到 Issues。
  pause
)
