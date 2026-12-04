# Контракт главного меню (`WBP_MainMenu`) и карты (`L_MainMenu`)

Документ для связки C++ (`cx`, `USHMainMenuWidget` / `ASHMenuGameMode`) с готовым UMG-ассетом `/Game/SaltHorizon/UI/WBP_MainMenu` и уровнем `/Game/SaltHorizon/Maps/L_MainMenu` (создано в **T29**).

## 1. Карта `/Game/SaltHorizon/Maps/L_MainMenu`

- Копия тропической бухты `L_IslandSlice` в фиксированном закатном свете (`SunLight_Day` pitch `-7.5°`, yaw `-112°`, без `DayNightSequencer` и `SHDebrisSpawner`).
- В папке `Menu` размещён актор `CameraActor` с меткой **`MenuCamera`** в точке `(8200, 400, 260)`, `Rotator(-2, 122, 0)` — направлен вдоль песчаного берега, пальм и закатной лагуны.
- `PlayerStart` стоит в той же точке, так что даже до отдельного `ASHMenuGameMode` при входе в карту камера сразу смотрит на бухту.
- Для `ASHMenuGameMode` (когда будет добавлен): при `BeginPlay` найти актор с тегом/меткой `MenuCamera` (или использовать `PlayerStart`), переключить `PlayerController->SetViewTarget(MenuCamera)`, создать `WBP_MainMenu`, включить `FInputModeUIOnly` и `bShowMouseCursor = true`.

## 2. Имена `BindWidget` в `/Game/SaltHorizon/UI/WBP_MainMenu`

Все элементы ниже помечены `is_variable = true` и готовы к прямому `UPROPERTY(meta = (BindWidget))` при перенаследовании `WBP_MainMenu` от C++-класса `USHMainMenuWidget : public UUserWidget`.

| Имя виджета | Класс UMG | Назначение |
|---|---|---|
| `Btn_Singleplayer` | `UButton` | Запуск одиночной игры (`UGameplayStatics::OpenLevel(this, TEXT("/Game/SaltHorizon/Maps/L_IslandSlice"))`) |
| `Btn_Host` | `UButton` | Запуск хоста (`OpenLevel` с опцией `?listen`, порт `7777` + имя игрока из `Input_PlayerName`) |
| `Input_PlayerName` | `UEditableTextBox` | Имя выжившего (по умолчанию `Робинзон`) |
| `Input_ServerIP` | `UEditableTextBox` | Адрес сервера `IP:порт` (по умолчанию `127.0.0.1:7777`) |
| `Btn_Join` | `UButton` | Подключение клиента (`PlayerController->ClientTravel(Address, TRAVEL_Absolute)`) |
| `Btn_Settings` | `UButton` | Открытие панели настроек (или переиспользование секции настроек `WBP_PauseMenu`) |
| `Btn_Quit` | `UButton` | Выход из игры (`UKismetSystemLibrary::QuitGame`) |
| `Txt_Status` | `UTextBlock` | Строка статуса подключения / ошибки (по умолчанию пустая) |
| `Txt_Version` | `UTextBlock` | Метка версии и этапа внизу панели |

## 3. Стиль и композиция

- Левая панель закреплена по вертикальному центру с отступом `56 px` от левого края (ширина `384 px` + отступы), оставляя ~65 % экрана под живую сцену бухты.
- Единый визуальный стиль «тёмное выветренное дерево и парусина» (`T_UI_PanelWood`, `T_UI_SlotBg`, `T_UI_SlotSelected`), идентичный `WBP_HUD`, `WBP_Inventory` и `WBP_PauseMenu`.
- Картой по умолчанию в `Config/DefaultEngine.ini` пока остаётся `L_IslandSlice`, чтобы автотесты и быстрый запуск PIE сразу попадали на остров; переключение `GameDefaultMap` на `L_MainMenu` выполним вместе с C++-классом `ASHMenuGameMode` / `USHMainMenuWidget`.
