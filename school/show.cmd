@echo off
rem A double click on "UAvatar Show" starts the frozen copy of the app: service, pages, the teacher of module 1 and the browser. See school/show.py.
rem   show.cmd          goes on with the practice data as they are
rem   show.cmd fresh    begins with new practice data
title UAvatar Show
set "place=%LOCALAPPDATA%\UAvatar-school\show"
if not exist "%place%\python.txt" (
  echo The show is not made yet. In the folder of the repository:  python -m school.show make
  pause
  exit /b 1
)
set /p python=<"%place%\python.txt"
cd /d "%place%\app"
"%python%" -m school.show %*
if errorlevel 1 pause
