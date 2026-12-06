@echo off
rem Builds AmericasGame-PS5toPC.exe from AmericasGame-PS5toPC.py (in this folder).
rem Needs Python 3.9+ from https://www.python.org (tick "Add python.exe to PATH").
cd /d "%~dp0"
python AmericasGame-PS5toPC.py selftest || goto :error
python -m pip install --upgrade pyinstaller || goto :error
python -m PyInstaller --noconfirm --onefile --windowed --distpath . --workpath "%TEMP%\americasgame-build" --specpath "%TEMP%\americasgame-build" AmericasGame-PS5toPC.py || goto :error
echo.
echo Done: %~dp0AmericasGame-PS5toPC.exe
pause
exit /b 0
:error
echo.
echo Build failed, see the messages above.
pause
exit /b 1
