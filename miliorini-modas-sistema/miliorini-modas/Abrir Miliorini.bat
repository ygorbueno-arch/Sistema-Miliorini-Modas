@echo off
chcp 65001 >nul
title Miliorini Modas
cd /d "%~dp0"

REM Abre como aplicativo (sem barra do navegador), se Chrome/Edge existir
set "URL=%~dp0index.html"

if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" (
  start "" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" --app="file:///%URL:\=/%"
  exit /b
)
if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" (
  start "" "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" --app="file:///%URL:\=/%"
  exit /b
)
if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" (
  start "" "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" --app="file:///%URL:\=/%"
  exit /b
)

start "" "%URL%"
