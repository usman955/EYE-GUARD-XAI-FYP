@echo off
rem EyeGuard on this laptop: the server (website + API, port 8000) and Expo for the mobile app (port 8081).
rem Phone and laptop must be on the same Wi-Fi.
set "ROOT=%~dp0"

rem Allow phones on the Wi-Fi to reach ports 8000 (EyeGuard) and 8081 (Expo). Windows asks once.
netsh advfirewall firewall show rule name=EyeGuard-8000 >nul 2>&1
if errorlevel 1 (
  echo Windows will ask once for permission so your phone can reach this laptop...
  powershell -NoProfile -Command "Start-Process cmd -Verb RunAs -Wait -ArgumentList '/c netsh advfirewall firewall add rule name=EyeGuard-8000 dir=in action=allow protocol=TCP localport=8000 profile=any & netsh advfirewall firewall add rule name=EyeGuard-Expo-8081 dir=in action=allow protocol=TCP localport=8081 profile=any'"
)

start "EyeGuard server" /d "%ROOT%" cmd /k start_lan.bat
start "EyeGuard mobile app (Expo)" /d "%ROOT%mobile" cmd /k npx expo start --lan --clear

echo.
echo Two windows are opening:
echo   "EyeGuard server"            - wait until it shows the addresses
echo   "EyeGuard mobile app (Expo)" - wait for the QR code, scan it with Expo Go
echo.
echo Website on this laptop: http://127.0.0.1:8000
echo The app finds the laptop by itself; if not, tap Change and then "Use this laptop".
echo Close both windows to stop everything.
echo.
pause
