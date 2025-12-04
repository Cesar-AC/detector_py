@echo off
echo ========================================
echo  Iniciando API del Asistente Visual
echo ========================================
echo.

REM Activar entorno virtual si existe
if exist .venv\Scripts\activate.bat (
    echo Activando entorno virtual...
    call .venv\Scripts\activate.bat
) else (
    echo ADVERTENCIA: No se encontro entorno virtual
    echo Continuando con Python global...
)

echo.
echo Verificando dependencias...
python -c "import fastapi, uvicorn" 2>nul
if errorlevel 1 (
    echo ERROR: FastAPI o Uvicorn no estan instalados
    echo Instalando dependencias...
    pip install fastapi uvicorn[standard] python-multipart
)

echo.
echo Iniciando servidor API en http://localhost:8000
echo Documentacion disponible en http://localhost:8000/docs
echo.
echo Presiona Ctrl+C para detener el servidor
echo.

python api.py

pause
