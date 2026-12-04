# C++ каркас (T7)

Классы в `Source/SaltHorizon/`. Всё серверно-авторитарное, работает на listen-сервере.

| Класс | Файл | Что делает |
|---|---|---|
| `ASHCharacter` | `Player/SHCharacter.h` | Игрок. Наследник шаблонного `ASaltHorizonCharacter` (камера, руки, ввод), добавляет бег, плавание, ныряние, компоненты ниже |
| `USHCharacterMovementComponent` | `Player/SHCharacterMovementComponent.h` | Ходьба 4,6 м/с, бег 7 м/с, плавание 3,4 м/с (×1,4 с Shift). Плавание — свой режим `MOVE_Custom/Swim`: держится на поверхности (глаза над водой), ныряние взглядом вниз + W или C, всплытие Space. Бег реплицируется через saved moves |
| `USHWaterSubsystem`, `ASHOceanLevel` | `World/SHWaterSubsystem.h` | Где поверхность моря. **Без `ASHOceanLevel` на уровне воды нет.** Z актёра = уровень моря |
| `USHSurvivalComponent` | `Survival/SHSurvivalComponent.h` | Здоровье, сытость, вода, воздух, бодрость. Темпы как в Godot: еда 25 мин, вода 15 мин (в воде ×1,5), воздух 30 с. Смерть → `OnDied` на сервере и клиентах |
| `USHInventoryComponent` | `Inventory/SHInventoryComponent.h` | 36 ячеек, первые 9 — хотбар. Стаки из `DT_Items` (`MaxStack`). Перетаскивание, деление, выбор слота; предмет в руке виден всем |
| `ISHInteractable`, `USHInteractionComponent` | `Interaction/` | Интерфейс «можно использовать на E» (подсказка, проверка, действие). Компонент 10 раз в секунду смотрит из камеры (2,5 м), подсказка — `OnFocusChanged`, действие проверяет сервер |
| Тесты | `Tests/SHCoreTests.cpp` | `SaltHorizon.Survival.*`, `SaltHorizon.Inventory.*` |

## Настройка в редакторе (Antigravity)

1. `BP_FirstPersonCharacter` → Class Settings → Parent Class = `SHCharacter`. Меши и старые Input Actions сохранятся. GameMode → Default Pawn = этот BP.
2. Новые Input Actions (Enhanced Input) и привязки в `IMC_Default`:
   - `IA_Sprint` (Digital) — Left Shift;
   - `IA_Dive` (Digital) — C и Left Ctrl;
   - `IA_Interact` (Digital) — E;
   - `IA_HotbarScroll` (Axis1D) — Mouse Wheel Axis;
   - `IA_Hotbar1`…`IA_Hotbar9` (Digital) — клавиши 1…9, в BP по порядку в массив `Hotbar Slot Actions`.
3. В BP персонажа: `Inventory → Item Table = DT_Items` (T8). Для проверки `Starting Items`: `coconut ×3`, `stick ×10`.
4. На уровень с водой поставить `SHOceanLevel` на высоту поверхности Water plugin-океана.
5. Тесты: Session Frontend → Automation → `SaltHorizon` (или `UnrealEditor-Cmd SaltHorizon.uproject -ExecCmds="Automation RunTests SaltHorizon; Quit" -unattended -nullrhi`).

## Проверить руками

- Зайти в воду: на глубине ~1,2 м персонаж плывёт, голова над водой; на берегу встаёт.
- Взгляд вниз + W или C — ныряет; Space — всплывает и не выпрыгивает из воды.
- Под водой ~30 с воздуха, затем урон (`Drowned`).
- Shift — бег, тратит бодрость; при 0 бег отключается.
- Сеть: два окна (Net Mode = Listen Server, 2 игрока) — плавание и бег клиента без рывков.

## Что дальше (T12)

Подбор и использование предметов (`ISHInteractable` на предметах), еда/питьё через `ApplyConsumable`, плавучесть по волнам Water plugin (заменить `USHWaterSubsystem::GetWaterSurfaceZ`), возрождение (`Revive` + `SetMovementMode(MOVE_Walking)`).
