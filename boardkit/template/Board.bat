@echo off
rem Opens the task board of {project}.
title {project} Board
chcp 65001 >nul
set "HERE=%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python fehlt. Es gibt es kostenlos auf python.org.
  pause
  exit /b 1
)
%PY% -X utf8 "{kit}" --project "%HERE%." serve
if errorlevel 1 pause
