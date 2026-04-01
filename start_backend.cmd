@echo off
cd /d "D:\Python\PlantManager"
timeout /t 20 /nobreak >nul
"D:\Python\PlantManager\.venv\Scripts\python.exe" -m backend.main >> "D:\Python\PlantManager\data\backend.log" 2>&1
