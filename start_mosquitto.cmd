@echo off
cd /d "D:\Python\PlantManager"
"C:\Program Files\mosquitto\mosquitto.exe" -c "D:\Python\PlantManager\data\mosquitto.conf" -v >> "D:\Python\PlantManager\data\mosquitto.log" 2>&1
