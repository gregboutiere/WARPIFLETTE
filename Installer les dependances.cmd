@echo off
cd /d "%~dp0"
python -m venv .venv || goto :fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :fail
".venv\Scripts\python.exe" -c "from warp_core import ff; print(ff('ffmpeg')); print(ff('ffprobe'))" || goto :fail
echo WARPIFLETTE pret. Lance Lancer WARPIFLETTE.cmd.
pause
exit /b 0
:fail
echo Python, PySide6 et une version FFmpeg avec libx264/libx265 et ffprobe sont necessaires.
echo FFmpeg et FFprobe peuvent etre places dans le dossier bin ou le PATH.
pause
exit /b 1
