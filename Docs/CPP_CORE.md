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

## T12: подбор, еда, плавучесть, возрождение

| Класс | Файл | Что делает |
|---|---|---|
| `ASHPickupActor` | `Interaction/SHPickupActor.h` | Предмет в мире: `Item` (строка `DT_Items`) + `Count`. E — в инвентарь (не влезло — остаток лежит). Физика, плавает. Меш берётся из `MeshByItem` по имени предмета |
| `USHBuoyancyComponent` | `World/SHBuoyancyComponent.h` | Плавучесть физических актёров по понтонам-сферам; в воде сильнее демпфирование. Для кокосов, коряг, позже плота |
| `USHInventoryComponent` | +`ServerUseSelected`, `ServerDropSlot`, `SpawnPickup`, `OnItemUsed` | ЛКМ — съесть/выпить/применить предмет в руке (Food/Drink/Heal), пустая тара (`cup`) возвращается. G — выбросить 1 штуку |
| `USHSurvivalComponent` | +`PoisonSeconds`, `OnRevived` | Отравление (сырое/испорченное по `PoisonChance`, 0,9 урона/с 20 с), травяной чай лечит |
| `ASHCharacter` | +`UseAction`, `DropAction`, `Respawn` | Через 6 с после смерти — у `PlayerStart`, 60 здоровья |

Настройка (Antigravity):
1. `BP_Pickup` от `SHPickupActor`: заполнить `Mesh By Item` (`coconut` → `SM_Coconut_A`, позже нож, копьё, рыба), `Fallback Mesh` — любой маленький меш. В BP персонажа `Inventory → Pickup Class = BP_Pickup`.
2. `IA_Use` (ЛКМ), `IA_Drop` (G) → в BP персонажа `Use Action`, `Drop Action`.
3. Расставить на острове `BP_Pickup` с `coconut` под пальмами, `stick` и `rock` на пляже; кинуть пару кокосов в воду — должны плавать.
4. В UI (T15): `OnItemUsed` — анимация/звук еды; `OnRevived` — убрать экран смерти.
5. Тесты: + `SaltHorizon.Survival.Consume`, `SaltHorizon.World.BuoyancyFraction` (всего 7).

## Что дальше

Инструменты и удары (нож, копьё), открывание кокоса ножом, рыбалка и рыбы (U1/T11 модели), плавучесть по волнам Water plugin (заменить `USHWaterSubsystem::GetWaterSurfaceZ`), возрождение у кровати/плота.
