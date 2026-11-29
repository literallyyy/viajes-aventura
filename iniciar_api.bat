@echo off
rem Viajes Aventura: instala las dependencias si faltan y levanta la API REST en http://127.0.0.1:5000/api
chcp 65001 >nul
cd /d "%~dp0"

set PY=python
where py >nul 2>nul && set PY=py

%PY% --version >nul 2>nul
if errorlevel 1 (
    echo No se encontro Python. Instalelo desde https://www.python.org/downloads/ ^(version 3.10 o superior^).
    pause
    exit /b 1
)

%PY% -c "import bcrypt, flask" >nul 2>nul
if errorlevel 1 (
    echo Instalando dependencias ^(bcrypt y flask^)...
    %PY% -m pip install --user -r requirements.txt
    if errorlevel 1 (
        echo No se pudieron instalar las dependencias. Revise su conexion a internet.
        pause
        exit /b 1
    )
)

%PY% api.py
pause
