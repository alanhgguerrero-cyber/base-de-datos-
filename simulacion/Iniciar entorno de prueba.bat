@echo off
chcp 65001 >nul
title Entorno de prueba
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist "..\app\.venv\Scripts\python.exe" (
  echo.
  echo  Primero abre una vez "Iniciar en Windows.bat", en la carpeta app.
  echo.
  pause
  exit /b
)
if not exist "resultados\informe.html" (
  echo.
  echo  Simulando dos semanas de trabajo. Tarda varios minutos; solo pasa la primera vez...
  "..\app\.venv\Scripts\python" correr.py --rapido || goto error
)
start "" "resultados\informe.html"
"..\app\.venv\Scripts\python" correr.py --ver
exit /b
:error
echo.
echo  La prueba no termino. Revisa el mensaje de arriba.
pause
