# Сетевая проверка и упаковка Windows-сборки (T35)

## 1. Автоматический тест 2-игрокового listen-сервера (`tools/ue/test_listen_server.ps1`)

Запускает без окон (`-nullrhi`, `-WindowStyle Hidden`) хост-сервер на UDP `7777` (`/Game/SaltHorizon/Maps/L_IslandSlice?listen?Name=HostPlayer`) и подключает клиента (`127.0.0.1:7777?Name=ClientPlayer`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File C:\SaltHorizon\tools\ue\test_listen_server.ps1
```

Проверено на `master` (UE 5.8.4):
- Загрузка `L_IslandSlice` на хосте: **0,86 с**;
- Подключение клиента (`NotifyAcceptedConnection` → `Welcomed by server` → `Join succeeded`): **0,28 с**;
- Ошибок `LogNet: Error:` / `Ensure` / `Fatal`: **0 на сервере, 0 на клиенте**.

## 2. Сборка и упаковка автономного Win64-билда (`tools/ue/package_win64.ps1`)

Упаковывает standalone Windows 64-bit сборку (`SaltHorizon.exe` + `.pak`/IoStore) в `C:\SaltHorizon\Build\Windows` (папка в `.gitignore`):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File C:\SaltHorizon\tools\ue\package_win64.ps1 -Config Development
```

- Карты в `Config/DefaultGame.ini` (`MapsToCook`): `/Game/SaltHorizon/Maps/L_IslandSlice` и `/Game/SaltHorizon/Maps/L_MainMenu`.
- Проверенный прогон `RunUAT BuildCookRun`: **846 пакетов, 0 ошибок, 0 предупреждений, ExitCode = 0 (84,7 с)**.
- Для запуска автономного билда: `C:\SaltHorizon\Build\Windows\SaltHorizon.exe`.
