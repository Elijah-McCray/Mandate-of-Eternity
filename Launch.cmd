@echo off
setlocal
cd /d "%~dp0"
set "mandate_python=python"
where py >nul 2>nul
if not errorlevel 1 set "mandate_python=py -3"
%mandate_python% --version >nul 2>nul
if errorlevel 1 (
    echo Install Python 3.10 or newer and enable the Python launcher or PATH.
    pause
    exit /b 1
)
if "%~1"=="" (
    if exist "world.db" (
        %mandate_python% mandate.py "world.db"
    ) else (
        %mandate_python% mandate.py "world.db" --new --preset cultivation
    )
) else (
    %mandate_python% mandate.py %*
)
if errorlevel 1 pause
