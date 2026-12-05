@echo off
setlocal
py -m ziglang cc -std=c11 -Wall -Wextra -Werror -o "%TEMP%\leonida_camera_compartilhada.exe" "%~dp0camera_compartilhada.c" "%~dp0..\prototipos\camera_compartilhada.c"
if errorlevel 1 exit /b 1
"%TEMP%\leonida_camera_compartilhada.exe"
exit /b %errorlevel%
