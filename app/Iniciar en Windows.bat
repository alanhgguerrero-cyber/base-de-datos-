@echo off
chcp 65001 >nul
title Reportes IA
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo  No encontre Python en esta computadora.
  echo  Instalalo desde https://www.python.org/downloads/
  echo  y al instalar marca la casilla "Add Python to PATH".
  echo.
  pause
  exit /b
)
if not exist ".venv\Scripts\python.exe" (
  echo.
  echo  Preparando el sistema por primera vez. Tarda unos minutos; solo pasa una vez...
  python -m venv .venv || goto error
  ".venv\Scripts\python" -m pip install --disable-pip-version-check -q -r requirements.txt || goto error
)
echo.
echo  ============================================================
echo    El sistema de reportes esta ENCENDIDO.
echo    Se abrira en el navegador: http://localhost:8000
echo    Para APAGARLO, cierra esta ventana.
echo  ============================================================
echo.
start "" cmd /c "timeout /t 5 >nul & start http://localhost:8000"
".venv\Scripts\python" -m uvicorn main:app --port 8000
echo.
echo  El sistema se detuvo. Si fue un error, revisa el mensaje de arriba.
pause
exit /b
:error
echo.
echo  Algo fallo al preparar el sistema. Revisa tu conexion a internet y vuelve a intentarlo.
pause
