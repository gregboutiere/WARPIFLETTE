@echo off
setlocal
set "ROOT=%~dp0"
set "WARP_RUNTIME=%ROOT%.runtime"
if not exist "%WARP_RUNTIME%\python\python.exe" (
  echo First run: downloading the pinned Python runtime.
  if not exist "%WARP_RUNTIME%" mkdir "%WARP_RUNTIME%" || exit /b 1
  curl.exe -fL --retry 3 "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz" -o "%WARP_RUNTIME%\python.tar.gz" || exit /b 1
  powershell.exe -NoProfile -Command "if ((Get-FileHash -LiteralPath (Join-Path $env:WARP_RUNTIME 'python.tar.gz') -Algorithm SHA256).Hash -ne '51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da') { exit 1 }" || exit /b 1
  tar.exe -xzf "%WARP_RUNTIME%\python.tar.gz" -C "%WARP_RUNTIME%" || exit /b 1
  del "%WARP_RUNTIME%\python.tar.gz"
)
"%WARP_RUNTIME%\python\python.exe" -I -B "%ROOT%launch.py" %*
exit /b %errorlevel%
