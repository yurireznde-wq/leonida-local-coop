@echo off
setlocal
py -m ziglang cc -std=c11 -Wall -Wextra -Werror -o "%TEMP%\leonida_estado_coop.exe" "%~dp0estado_coop.c" "%~dp0..\prototipos\estado_coop.c"
if errorlevel 1 exit /b 1
"%TEMP%\leonida_estado_coop.exe"
exit /b %errorlevel%
