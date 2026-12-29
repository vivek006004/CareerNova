@echo off
rem Start the CareerNova web server in the background. Double-click this file.
cd /d "%~dp0.."
start "" pythonw "%~dp0start_server.py"
echo CareerNova is starting at http://127.0.0.1:8000
echo Log file: data\server.log
timeout /t 3 >nul
