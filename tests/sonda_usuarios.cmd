@echo off
setlocal
py -m ziglang cc -std=c11 -Wall -Wextra -Werror -o "%TEMP%\leonida_sonda_usuarios.exe" "%~dp0sonda_usuarios.c" "%~dp0..\sonda\sonda_usuarios.c"
if errorlevel 1 exit /b 1
"%TEMP%\leonida_sonda_usuarios.exe"
exit /b %errorlevel%
