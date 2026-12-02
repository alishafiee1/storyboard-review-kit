@echo off
chcp 65001 >nul
cd /d "%~dp0"
for %%I in ("%~dp0.") do set "NAME=%%~nxI"
title "Review: %NAME%"
rem The engine lives in engine\. serve.py picks a free port, reuses this project's server if it is already running, and opens the browser. Nothing is killed.
start "Review: %NAME%" /min python engine\tools\serve.py --open
exit
