@echo off
rem Dedicated server "Salt Horizon": no window, world is saved every 4 minutes.
rem Players connect to this computer IP, UDP port 7777 (open it in the firewall / router).
rem Options: --port=7777  --slot=server1  --new (start a new world)  --seed=12345
"%~dp0SaltHorizon.console.exe" --headless -- --server --slot=server1 %*
pause
