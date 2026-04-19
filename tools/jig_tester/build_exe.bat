@echo off
REM ═══════════════════════════════════════════════════════════════════
REM   Build THW JIG Tester — Windows .exe (onefile, windowed)
REM
REM   PRE-REQUISITO: Python 3.10+ instalado no PATH do Windows
REM   Download: https://www.python.org/downloads/
REM   (Marque "Add Python to PATH" durante instalação)
REM ═══════════════════════════════════════════════════════════════════

echo.
echo ======================================
echo    THW JIG Tester - Build Windows
echo ======================================
echo.

REM Verificar se Python esta disponivel
python --version >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo ERRO: Python nao encontrado no PATH!
    echo.
    echo Instale Python 3.10+ em: https://www.python.org/downloads/
    echo IMPORTANTE: Marque "Add Python to PATH" durante instalacao.
    echo.
    pause
    exit /b 1
)

echo [1/4] Python encontrado:
python --version
echo.

REM Instalar dependencias
echo [2/4] Instalando dependencias...
python -m pip install --upgrade pip --quiet
python -m pip install pyserial pyinstaller --quiet
if %ERRORLEVEL% neq 0 (
    echo ERRO: Falha ao instalar dependencias
    pause
    exit /b 1
)
echo       OK
echo.

REM Gerar executavel
echo [3/4] Gerando executavel...
python -m PyInstaller --clean --noconfirm thw_jig_tester.spec
if %ERRORLEVEL% neq 0 (
    echo ERRO: Falha ao gerar executavel
    pause
    exit /b 1
)
echo       OK
echo.

REM Montar estrutura final
echo [4/4] Montando estrutura final...

set OUTPUT_DIR=dist\THW_JIG
if exist "%OUTPUT_DIR%" rmdir /s /q "%OUTPUT_DIR%"
mkdir "%OUTPUT_DIR%"
mkdir "%OUTPUT_DIR%\config"

REM Copiar executavel
copy dist\THW_JIG_Tester.exe "%OUTPUT_DIR%\" >nul

REM Copiar config
copy config\config.json "%OUTPUT_DIR%\config\" >nul

REM Copiar pasta Gravar
xcopy ..\Gravar "%OUTPUT_DIR%\Gravar\" /E /I /Q >nul

REM Desbloquear todos os executaveis (remove Zone.Identifier do Windows)
echo       Desbloqueando arquivos...
powershell -Command "Get-ChildItem -Path '%OUTPUT_DIR%\Gravar' -Recurse -Include *.exe,*.dll | Unblock-File" >nul 2>&1
powershell -Command "Unblock-File -Path '%OUTPUT_DIR%\THW_JIG_Tester.exe'" >nul 2>&1

echo.
echo ======================================
echo   BUILD COMPLETO!
echo ======================================
echo.
echo   Pasta pronta: dist\THW_JIG\
echo.
echo   Conteudo:
echo     THW_JIG_Tester.exe
echo     config\config.json
echo     Gravar\commander\...
echo     Gravar\fws\...
echo.
echo   Copie a pasta THW_JIG para o desktop
echo   ou pendrive e execute o .exe
echo ======================================
echo.
pause

