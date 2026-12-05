@echo off
setlocal
py -m ziglang cc -std=c11 -Wall -Wextra -Werror -o "%TEMP%\leonida_gancho_memoria.exe" "%~dp0gancho_memoria.c" "%~dp0..\prototipos\gancho_memoria.c"
if errorlevel 1 exit /b 1
"%TEMP%\leonida_gancho_memoria.exe"
exit /b %errorlevel%
