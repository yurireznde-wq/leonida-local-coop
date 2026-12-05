@echo off
setlocal
call "C:\Program Files\Microsoft Visual Studio\18\Community\Common7\Tools\VsDevCmd.bat" -arch=x64 -host_arch=x64 >nul
if errorlevel 1 exit /b 1
cl /nologo /std:c11 /W4 /GS- /TC "%~dp0entrada_base.c" /Fo:"%TEMP%\leonida_entrada_base.obj" /Fe:"%TEMP%\leonida_entrada_base.exe" /link /NODEFAULTLIB /ENTRY:main /SUBSYSTEM:CONSOLE
if errorlevel 1 exit /b 1
"%TEMP%\leonida_entrada_base.exe"
if errorlevel 1 (
    echo Teste de entrada: FALHOU
    exit /b 1
)
echo Teste de entrada: 10 verificacoes passaram.
exit /b 0
