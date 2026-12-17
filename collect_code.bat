@echo off
setlocal enabledelayedexpansion

:: Create AllCode directory if it doesn't exist
if not exist "%~dp0AllCode" mkdir "%~dp0AllCode"

echo Copying files to AllCode...

:: Copy all .js files
for /r "%~dp0" %%f in (*.js) do (
    echo %%f | findstr /i "\\data\\ \\build\\ \\dist\\ \\AllCode\\ \\.git\\" >nul
    if errorlevel 1 (
        copy "%%f" "%~dp0AllCode" >nul
        echo Copied: %%~nxf
    )
)

:: Copy all .html files
for /r "%~dp0" %%f in (*.html) do (
    echo %%f | findstr /i "\\data\\ \\build\\ \\dist\\ \\AllCode\\ \\.git\\" >nul
    if errorlevel 1 (
        copy "%%f" "%~dp0AllCode" >nul
        echo Copied: %%~nxf
    )
)

:: Copy all .py files, excluding __init__.py
for /r "%~dp0" %%f in (*.py) do (
    echo %%f | findstr /i "\\data\\ \\build\\ \\dist\\ \\AllCode\\ \\.git\\" >nul
    if errorlevel 1 (
        if /i not "%%~nxf"=="__init__.py" (
            copy "%%f" "%~dp0AllCode" >nul
            echo Copied: %%~nxf
        )
    )
)

:: Copy all .css files
for /r "%~dp0" %%f in (*.css) do (
    echo %%f | findstr /i "\\data\\ \\build\\ \\dist\\ \\AllCode\\ \\.git\\" >nul
    if errorlevel 1 (
        copy "%%f" "%~dp0AllCode" >nul
        echo Copied: %%~nxf
    )
)

:: Copy all .json files, excluding discussion.json
for /r "%~dp0" %%f in (*.json) do (
    echo %%f | findstr /i "\\data\\ \\build\\ \\dist\\ \\AllCode\\ \\.git\\" >nul
    if errorlevel 1 (
        if /i not "%%~nxf"=="discussion.json" (
            copy "%%f" "%~dp0AllCode" >nul
            echo Copied: %%~nxf
        )
    )
)

:: Copy all files inside default_prompts to AllCode root, excluding __init__.py
if exist "%~dp0default_prompts" (
    for /r "%~dp0default_prompts" %%f in (*) do (
        if /i not "%%~nxf"=="__init__.py" (
            copy "%%f" "%~dp0AllCode" >nul
            echo Copied: %%~nxf
        )
    )
)


echo.
echo Done! All files copied to AllCode folder.
pause