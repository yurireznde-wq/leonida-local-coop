@echo off
setlocal
set P=%~dp0..\prototipos
py -m ziglang cc -std=c11 -Wall -Wextra -Werror -o "%TEMP%\leonida_ciclo_p2.exe" "%~dp0ciclo_p2.c" "%P%\ciclo_p2.c" "%P%\etapa_p2.c" "%P%\ponte_nativas.c"
if errorlevel 1 exit /b 1
"%TEMP%\leonida_ciclo_p2.exe"
exit /b %errorlevel%
