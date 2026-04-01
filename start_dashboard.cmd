@echo off
cd /d "D:\Python\PlantManager"
timeout /t 30 /nobreak >nul
"D:\Python\PlantManager\.venv\Scripts\python.exe" -m backend.dashboard >> "D:\Python\PlantManager\data\dashboard.log" 2>&1
