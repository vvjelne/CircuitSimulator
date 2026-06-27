@echo off
setlocal enabledelayedexpansion
echo ============================================
echo  Circuit Simulator - ngspice Installation
echo ============================================
echo.

REM Check if already installed
where ngspice >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    echo [OK] ngspice already in PATH
    ngspice --version 2>nul
    goto :done
)

REM Check common install locations
set "NGSPICE_DIR=C:\ngspice"
if exist "%NGSPICE_DIR%\Spice64\bin\ngspice.exe" (
    echo [OK] Found at %NGSPICE_DIR%\Spice64\bin
    goto :add_path
)

echo [INFO] ngspice not found. Starting download...
echo.

set "ZIP_FILE=%TEMP%\ngspice.zip"
set "DL_SCRIPT=%TEMP%\dl_ngspice.ps1"

echo $url = 'https://sourceforge.net/projects/ngspice/files/ng-spice-rework/46/ngspice-46_64.zip/download' > "%DL_SCRIPT%"
echo $out = '%ZIP_FILE%' >> "%DL_SCRIPT%"
echo $client = New-Object System.Net.WebClient >> "%DL_SCRIPT%"
echo $client.Headers.Add('User-Agent', 'Wget/1.21.4') >> "%DL_SCRIPT%"
echo try { >> "%DL_SCRIPT%"
echo     $client.DownloadFile($url, $out) >> "%DL_SCRIPT%"
echo     Write-Output 'OK' >> "%DL_SCRIPT%"
echo } catch { >> "%DL_SCRIPT%"
echo     Write-Output ('FAIL:' + $_.Exception.Message) >> "%DL_SCRIPT%"
echo } >> "%DL_SCRIPT%"
echo $client.Dispose() >> "%DL_SCRIPT%"

echo Downloading ngspice v46 (this may take a while)...
PowerShell -ExecutionPolicy Bypass -File "%DL_SCRIPT%"
del "%DL_SCRIPT%" >nul 2>nul

if not exist "%ZIP_FILE%" (
    echo [ERROR] Download failed!
    goto :manual
)

REM Check if it's a real ZIP (not HTML)
PowerShell -Command "& { try { $fs = [System.IO.File]::OpenRead('%ZIP_FILE%'); $b = New-Object byte[] 4; $fs.Read($b,0,4); $fs.Close(); if ($b[0] -eq 0x50 -and $b[1] -eq 0x4B) { exit 0 } else { exit 1 } } catch { exit 1 } }"
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Downloaded file is not a valid ZIP (possibly an HTML redirect page^)
    del "%ZIP_FILE%" >nul 2>nul
    goto :manual
)

echo [OK] Download complete.
echo Extracting to %NGSPICE_DIR%...

if exist "%NGSPICE_DIR%" rmdir /s /q "%NGSPICE_DIR%" >nul 2>nul
mkdir "%NGSPICE_DIR%" >nul 2>nul

PowerShell -Command "& { Expand-Archive -Path '%ZIP_FILE%' -DestinationPath '%NGSPICE_DIR%' -Force }"

if exist "%ZIP_FILE%" del "%ZIP_FILE%" >nul 2>nul

if not exist "%NGSPICE_DIR%\Spice64\bin\ngspice.exe" (
    REM Maybe the ZIP has a different structure - search for ngspice.exe
    for /r "%NGSPICE_DIR%" %%f in (ngspice.exe) do (
        set "FOUND=%%f"
        goto :found_exe
    )
    echo [ERROR] ngspice.exe not found in extracted files!
    goto :manual
)

:found_exe
echo [OK] ngspice extracted successfully!

:add_path
echo Adding to PATH...
setx PATH "%PATH%;%NGSPICE_DIR%\Spice64\bin" >nul

echo.
echo ============================================
echo   Installation Complete!
echo ============================================
echo.
echo Location: %NGSPICE_DIR%\Spice64\bin\ngspice.exe
echo.
echo You can now run CircuitSimulator.exe
echo.
"%NGSPICE_DIR%\Spice64\bin\ngspice.exe" --version 2>nul
echo.
goto :done

:manual
echo.
echo ============================================
echo   AUTOMATIC INSTALL FAILED
echo ============================================
echo.
echo Please install ngspice manually:
echo.
echo 1. Open your browser and go to:
echo    https://sourceforge.net/projects/ngspice/files/ng-spice-rework/46/
echo.
echo 2. Download: ngspice-46_64.zip
echo.
echo 3. Extract it to: C:\ngspice\
echo.
echo 4. Add to PATH: C:\ngspice\Spice64\bin
echo    (or run: setx PATH "%%PATH%%;C:\ngspice\Spice64\bin"^)
echo.

:done
pause