@echo off
setlocal
set P=%~dp0..\prototipos
py -m ziglang cc -std=c11 -Wall -Wextra -Werror -o "%TEMP%\leonida_modulo_coop.exe" "%~dp0modulo_coop.c" "%P%\ponte_nativas.c" "%P%\camera_compartilhada.c" "%P%\camera_quadro.c" "%P%\movimento_p2.c" "%P%\gancho_quadros.c" "%P%\p2_nativas.c" "%P%\etapa_p2.c" "%P%\fluxo_diagnostico_p2.c" "%P%\gancho_memoria.c" "%P%\diagnostico_p1_integrado.c"
if errorlevel 1 exit /b 1
"%TEMP%\leonida_modulo_coop.exe"
exit /b %errorlevel%
