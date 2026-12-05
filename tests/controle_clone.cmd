@echo off
setlocal
set P=%~dp0..\prototipos
py -m ziglang cc -std=c11 -Wall -Wextra -Werror -o "%TEMP%\leonida_controle_clone.exe" "%~dp0controle_clone.c" "%P%\controle_clone.c" "%P%\movimento_p2.c" -lm
if errorlevel 1 exit /b 1
"%TEMP%\leonida_controle_clone.exe"
exit /b %errorlevel%
