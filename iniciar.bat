@echo off
rem Viajes Aventura: instala bcrypt si falta y abre la aplicacion.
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

%PY% -c "import bcrypt" >nul 2>nul
if errorlevel 1 (
    echo Instalando bcrypt, la unica dependencia...
    %PY% -m pip install --user bcrypt
    if errorlevel 1 (
        echo No se pudo instalar bcrypt. Revise su conexion a internet.
        pause
        exit /b 1
    )
)

%PY% main.py
pause
