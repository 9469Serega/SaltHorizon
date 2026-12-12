> **2026-12-12:** игра одиночная. Сохранение — `ASaltHorizonPlayerController::SaveGame/LoadGame` (слот `SaltHorizon_World`), автосохранение каждые 5 минут, «Продолжить» в главном меню открывает остров с опцией `SHLoad`. Сетевые оговорки ниже — история.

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
| Сохранения | Save/SHSaveGame.h, Save/SHPlayerSaveSubsystem.h | Версионированное серверное сохранение игроков и мира: витальные показатели, инвентарь, исследования, плоты, одиночные постройки и предметы в мире |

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

## T16: предмет в руке, инструменты, рыба

| Класс | Файл | Что делает |
|---|---|---|
| `USHItemVisuals` | `Items/SHItemVisuals.h` | Data Asset `DA_ItemVisuals`: меш предмета + `HandOffset` от сокета руки. Один на пикапы и руки |
| `ASHCharacter` | +`HeldItemFP`, `HeldItemTP`, `ServerUseTool`, `BP_OnToolSwing` | Предмет в руке виден: себе — от первого лица (сокет `HandGrip_R` рук), другим — на теле. ЛКМ с инструментом: нож + кокос в сумке = открыть кокос (`coconut_open`), иначе удар вперёд на `ReachCm` с уроном `Damage` (нож 2,2 м/12, копьё 3,2 м/35) |
| `ASHFishActor` | `Fauna/SHFishActor.h` | Рыба: бродит в радиусе 6 м от места, держится на глубине 0,6–4 м, удирает от игрока ближе 2,5 м, от удара умирает и оставляет `raw_fish` (всплывает) |
| `ASHFishSchoolSpawner` | `Fauna/SHFishSchoolSpawner.h` | Серверный таймер поддерживает заданную популяцию рыб в радиусе школы и глубине; актёры реплицируют движение, спавн ограничен порцией на проверку |
| `USHInventoryComponent` | +`OnHeldItemChanged` | Предмет в руке сменился — на всех машинах |

Настройка (Antigravity):
1. `DA_ItemVisuals` (класс `SHItemVisuals`): `knife` → `SM_Knife_Stone_A`, `spear` → `SM_Spear_A`, `coconut` → `SM_Coconut_A`, `raw_fish` → `SM_Fish_Snapper_A` (масштаб 0,7), `stick`/`rock` — свои или Fallback. Подобрать `HandOffset` в PIE (модели: хват у начала координат, остриё по +X; сокеты `Grip` в `asset.json`).
2. В BP персонажа `Item Visuals = DA_ItemVisuals`; в `BP_Pickup` тоже `Visuals`.
3. `BP_Fish_Snapper/Parrot/Mackerel` от `SHFishActor` с мешами из T11 и WPO-покачиванием; настройку стаи см. в T46. `Pickup Class = BP_Pickup`.
4. `On Tool Swing` — анимация удара рук, звук, всплеск при попадании в воду.
5. В `StartingItems` для проверки: `knife`, `spear`, `coconut ×3`. Тест T16: `SaltHorizon.Fauna.FishSteer`.

## T46: серверная популяция рифовых рыб

1. Создай `BP_FishSchoolSpawner` от `ASHFishSchoolSpawner`, назначь `Fish Classes = BP_Fish_Snapper`, `BP_Fish_Parrot`, `BP_Fish_Mackerel`; замени им текущих отдельно расставленных рыб у рифа, чтобы популяция осталась заданного размера.
2. Оставь `Desired Population = 18`, `School Radius = 1500 см`, глубины `60–400 см`, `Population Check Interval = 2 с`, `Spawn Budget Per Check = 3`; актёр заполняет стаю на сервере порциями и пополняет её после добычи.
3. Рыбы наследуют `Pickup Class` и `Drop Item` из BP-класса; проверь добычу ножом/копьём в listen server, репликацию положения и возврат популяции без повторного загрузочного всплеска.
4. Автотест чистых ограничений и положения — `SaltHorizon.Fauna.FishSpawnerRules`.

## T23: крафт, очередь и исследования

| Класс / файл | Назначение |
|---|---|
| `USHCraftingComponent` (`Inventory/SHCraftingComponent.h`) | Серверная очередь до 5 заказов; на каждый — партия до 10. Проверяет рецепт, инструменты, материалы, исследование и станцию. Отмена возвращает ингредиенты; результат при полном инвентаре появляется как подбор. Очередь и открытые исследования реплицируются владельцу. |
| `FSHRecipeRow::CraftTimeSeconds` (`Items/SHItemTypes.h`) | Время одного экземпляра рецепта из `Data/Recipes.json`; компонент выполняет очередь таймером без Tick. |
| `FSHResearchRow` | `NeedsItems` задаёт предметы для исследования; каждый элемент расходуется по одной штуке у стола исследований. Исследование открывает рецепты и постройки, у которых заполнено поле `Research`. |

Настройка (Antigravity):
1. Импортируй или Reimport `Data/Recipes.json` в `DT_Recipes` со структурой `FSHRecipeRow` и `Data/Research.json` в `DT_Research` со структурой `FSHResearchRow`. Для строк рецептов появилось поле `CraftTimeSeconds`.
2. Добавь `USHCraftingComponent` к `BP_FirstPersonCharacter`, назначь `Recipe Table = DT_Recipes`, `Research Table = DT_Research`, `Research Station = research_table`. Инвентарь персонажа должен использовать `DT_Items`.
3. В `WBP_Inventory` показывай строки `GetRecipeNames` / `GetResearchNames`, получай строки через `GetRecipeData` / `GetResearchData`; кнопки вызывают `QueueCraft(Recipe, BatchCount)`, `CancelCraft(Index)` и `UnlockResearch(Research)`. Для статуса используй `OnCraftQueueChanged`, `GetCraftQueue`, `GetRemainingCraftTime` и `OnResearchChanged`.
4. Для рецептов со станцией наведи на соответствующую постройку плота (`campfire`, `clay_pot`, `smelter`); сервер требует точное попадание в пределах `StationRangeCm`. Исследование требует так же навести на `research_table`.
5. Тест: `SaltHorizon.Crafting.Rules` плюс 10 тестов T21 (11 на этой ветке; 13 после объединения T22). Собрать на UE 5.8 и проверить очередь/отмену, выход при заполненном инвентаре, станционные рецепты и открытие рецепта и постройки после исследования в listen server.

## T21: мусор на воде, крюк, плот, режим стройки

| Класс | Файл | Что делает |
|---|---|---|
| `ASHDebrisActor` | `World/SHDebrisActor.h` | Плавающий мусор (`DT_Debris`: barrel, bottle, crate, plank, leaves, scrap…). Дрейфует по течению и качается на воде (сервер). `E — выловить` или крюком: лут из `Loot` (Min..Max) в инвентарь, лишнее — пикапом. `BP_OnCollected` — звук/всплеск |
| `ASHDebrisSpawner` | `World/SHDebrisSpawner.h` | Один на уровень. Держит ~`PerPlayer`=24 штук мусора вокруг каждого игрока: спавнит в кольце 40–90 м выше по течению (до 3/с), убирает дальше 120 м. Тип по весам `Weight` |
| `ASHHookActor` | `Interaction/SHHookActor.h` | Крюк на верёвке. Летит по дуге → всплеск (`BP_OnSplash`) → плавает. Пока держишь ЛКМ — подтягивается (4,5 м/с), цепляет мусор в радиусе 0,9 м, у игрока весь улов уходит в инвентарь. Дальше 26 м сматывается сам. `GetRopeStart()` — для троса (Cable Component) в BP |
| `ASHRaft` | `Building/SHRaft.h` | Плот = сетка деталей `DT_BuildPieces`. Клетка 2 м, этаж 3 м. Floor (фундаменты, полы, крыши), Edge (стены, перила, двери — на стороне клетки), Object (на полу, до 4 в клетке). Список деталей реплицируется, меши строятся на каждой машине. Плывёт по течению (`Drift`), якорь (`anchor`) останавливает. Сломали все полы — плот исчезает |
| `USHBuildComponent` | `Building/SHBuildComponent.h` | Режим стройки у игрока: призрак детали (зелёный/красный), стоимость из инвентаря, разборка возвращает половину |
| `ASHCharacter` | +`Build`, `HookClass`, `ServerThrowHook`, `ServerSetReel`, `GetHookCharge` | Крюк: предмет `hook` в руке, держать ЛКМ — замах (до 1,2 с, 5–17 м/с), отпустить — бросок; крюк в воде — держать ЛКМ = сматывать. Сменил предмет — крюк сматывается сам |

Правила сетки (проверены тестом `SaltHorizon.Building.RaftRules`): на воде (этаж 0) — только детали с флагом `hull` (`foundation`, `plank_hull`, `hull_bow`, `hull_stern`), каждая рядом (не по диагонали) с другой; первая — новый плот перед игроком. Полы выше — рядом с полом того же этажа или на стене под ними. Стена — у клетки с полом с любой стороны ребра, на ребре одна. T22 учитывает флаги `raft_only`, `free`, `stairs`, `door`; `boat` и исследования пока не влияют на размещение.

**Пивоты мешей деталей (для T20 и DA):** Floor — центр верхней грани настила (палуба на Z=0, бревна ниже), 200×200 см; Edge — низ по центру, деталь вытянута по +X (длина 200 см), лицевая сторона −Y; Object — центр основания. Если меша нет — рисуется серый куб по `SizeCm`/`OffsetZCm` из таблицы, играть можно сразу.

Настройка (Antigravity):
1. Импорт `DT_BuildPieces` и `DT_Debris` (если ещё не) из `Data/*.json`.
2. `DA_BuildVisuals` (класс `SHItemVisuals`): `foundation`, `floor`, `wall`, `railing`, `roof`, `anchor`… → меши T20 (пока можно пусто — будут кубы). `DA_DebrisVisuals`: barrel/bottle/crate/plank/leaves/scrap.
3. `BP_Raft` от `SHRaft`: `Piece Table = DT_BuildPieces`, `Visuals = DA_BuildVisuals`.
4. `BP_Debris` от `SHDebrisActor`: `Debris Table`, `Visuals`. На уровне — `SHDebrisSpawner` с `Debris Class = BP_Debris`, `Debris Table`, `Visuals`.
5. `BP_Hook` от `SHHookActor`: меш крюка (T20), Cable Component от руки до крюка (конец — `GetRopeStart`), `On Splash` — всплеск+звук. В BP персонажа `Hook Class = BP_Hook`.
6. `M_BuildGhost`: полупрозрачный, unlit, скаляр `Valid` (1 — зелёный, 0 — красный). В BP персонажа компонент `Build`: `Piece Table`, `Visuals`, `Raft Class = BP_Raft`, `Ghost Material`.
7. Ввод: `IA_Build` (B), `IA_Rotate` (R) в IMC и в BP персонажа (`Build Action`, `Rotate Action`). У `IA_Use` нужен Completed (обычный Pressed/Down без триггера Tap).
8. HUD: полоска замаха `Get Hook Charge`, подсказка режима стройки по `On Build Mode Changed` (название детали + стоимость из таблицы).
9. `StartingItems` для проверки: `hook`, `wood ×20`, `rope ×10`, `plastic ×10`. Тесты: + `DebrisPick`, `RaftRules` (всего 10).
10. Персонаж на плаву: у мешей плота коллизия `BlockAll`, игрок стоит на них (CharacterMovement базируется на движущемся компоненте). Если трясёт — включить на `BP_Raft` `Replicate Movement` (уже включено в C++) и проверить сетевое сглаживание.

## T22: флаги построек, прочность и качка плота

| Класс | Файл | Что делает |
|---|---|---|
| `ASHBuildable` | `Building/SHBuildable.h` | Реплицируемая одиночная постройка для строк `DT_BuildPieces` с флагом `free`. Ставится на землю или дно; здоровье берётся из `MaxHealth`, урон наносят инструменты с `Damage`. |
| `ASHRaft` | `Building/SHRaft.h` | Хранит здоровье и состояние двери у каждой детали в реплицируемом списке. Деталь удаляется при нулевом здоровье. Флаг `stairs` связывает нижний пол с верхним полом в соседней клетке; направление выбирается поворотом. Флаг `door` открывает и закрывает проход клавишей E. |
| `USHBuoyancyComponent` | `World/SHBuoyancyComponent.h` | Для плота применяет кинематическую качку: четыре точки по краям корпуса определяют подъём, крен и тангаж. Физические поплавки также используют волновую поверхность. |

Настройка (Antigravity):
1. Создай `BP_Buildable` от `SHBuildable`.
2. В компоненте `Build` у `BP_FirstPersonCharacter` назначь `Free Buildable Class = BP_Buildable`. `Piece Table` и `Visuals` оставь теми же, что у `BP_Raft`.
3. В `BP_Raft` сохрани `Piece Table = DT_BuildPieces` и `Visuals = DA_BuildVisuals`. У компонента `Buoyancy` проверь `Follow Surface Kinematically = true`, `Max Tilt Degrees = 12`, `Kinematic Follow Speed = 4.5`; `Deck Above Water` задаёт высоту палубы над средним уровнем волн.
4. Игроком с молотком выбери `free`-деталь и наведи на землю/дно. На плоту такие детали используют обычные правила сетки; предметы с `raft_only` на суше недоступны.
5. На нижней палубе построй пол в соседней клетке на следующем уровне, затем поставь лестницу между полами; `R` меняет направление.
6. Наведись на деталь с флагом `door` и нажми E: проход открывается/закрывается. `OnRaftChanged` и `OnBuildableChanged` доступны BP для визуальной анимации.
7. Инструменты с `Damage > 0` повреждают выбранную деталь на сервере. Проверь, что при нуле здоровья деталь исчезает и её состояние видят подключённые игроки.
8. Тесты: `SaltHorizon.Building.RaftRules`, `SaltHorizon.Building.BuildFlagsAndHealth`, `SaltHorizon.World.BuoyancyWaveTilt` (плюс прежние 10 T21). Antigravity: собрать ветку, запустить `Automation RunTests SaltHorizon`, проверить дверь, лестницу и свободную постройку в listen server на двух окнах.
## Сохранения персонажей (T32)

1. Используй `BP_FirstPersonPlayerController` с родителем `ASaltHorizonPlayerController` (настройка уже описана в разделе T25); новые BP создавать не нужно.
2. Кнопку «Сохранить» из `WBP_PauseMenu` привяжи к `SaveGame` с именем слота (например, `world1`). Сервер сохраняет всех подключённых игроков по `PlayerState.GetPlayerName()`.
3. После появления pawn на клиенте вызови `LoadGame` с тем же слотом. RPC один раз для текущего мира восстанавливает плот, одиночные постройки и предметы в мире, затем витальные показатели, ячейки инвентаря и выбранный слот; неизвестные предметы из назначенного `DT_Items` пропускаются, количество стаков ограничивается `MaxStack`.
4. Передай имя слота без расширения. Правила удаляют небезопасные символы, ограничивают длину 32 знаками и используют world1, если имя пустое.
5. Новые Input Action не нужны. Проверь одиночный режим и listen server; автотест чистых правил — `SaltHorizon.Save.PlayerRules`.

## Сохранение исследований (T45)

1. На `BP_FirstPersonCharacter` оставь `USHCraftingComponent` и назначь ему `Research Table = DT_Research` (T23); новые BP и Input Action не нужны.
2. `SaveGame` хранит открытые имена строк исследований вместе с записью игрока; `LoadGame` фильтрует имена, отсутствующие в `DT_Research`, удаляет повторы и восстанавливает список на сервере с репликацией владельцу.
3. Проверь исследование в одиночном режиме и в listen server: изучи новую строку за столом, перезапусти уровень, убедись, что клиент видит исследование открытым и соответствующие рецепты доступны. Автотест чистых правил — `SaltHorizon.Crafting.Rules`.

## Сохранение плота (T36)

1. `BP_Raft` должен иметь `Piece Table = DT_BuildPieces` и `Visuals = DA_BuildVisuals`; класс плота из Build компонента у `BP_FirstPersonCharacter` должен быть этим же `BP_Raft`.
2. «Сохранить» из `WBP_PauseMenu` продолжает вызывать `SaveGame`: теперь он пишет игрока и сетку всех плотов в тот же слот.
3. `LoadGame` при первом запросе в новом мире восстанавливает плоты до состояния игрока; повторные запросы клиентов не создают копии.
4. Проверь после перезапуска уровня положение и класс `BP_Raft`, детали сетки, прочность и открытые двери; тест чистых правил — `SaltHorizon.Save.RaftRules`.

## Сохранение одиночных построек (T39)

1. Оставь `BP_Buildable` назначенным в `Free Buildable Class` у компонента `Build` на `BP_FirstPersonCharacter`; тот же компонент должен использовать `DT_BuildPieces` и `DA_BuildVisuals`.
2. `SaveGame` сохраняет размещённые `ASHBuildable` вместе с игроком и плотом в тот же слот; сохраняются BP-класс, позиция, строка постройки, прочность и состояние двери.
3. После появления pawn `LoadGame` проверяет строки по `DT_BuildPieces` и восстанавливает постройки один раз для текущего мира. При несовпадении данных существующие постройки сохраняются.
4. Проверь крабовую ловушку, грядку, коптильню и вертел после перезапуска уровня в одиночном режиме и listen server; автотест правил — `SaltHorizon.Save.BuildableRules`.

## Сохранение предметов в мире (T43)

1. Используй существующий `BP_Pickup` с родителем `ASHPickupActor`; в `BP_FirstPersonCharacter → Inventory` назначь `Item Table = DT_Items` и `Pickup Class = BP_Pickup`. Новые BP-классы и Input Actions не нужны.
2. `SaveGame` записывает каждый авторитетный `ASHPickupActor` с известной строкой `DT_Items`: BP-класс, предмет, количество не выше `MaxStack` и transform.
3. `LoadGame` восстанавливает предметы один раз на мир; повреждённые записи не заменяют уже размещённые пикапы. Старые сохранения без данных о пикапах оставляют расстановку уровня как есть.
4. Проверь выброшенный стак и несколько размещённых предметов: после перезапуска уровня сверить классы, предметы, количество и позиции; повторный запрос загрузки не должен создавать дубликаты. Автотест чистых правил — `SaltHorizon.Save.PickupRules`.

## HUD: WBP_HUD (T25)

1. В BP_FirstPersonPlayerController установи родительский C++ класс ASaltHorizonPlayerController, если это ещё не сделано.
2. В WBP_HUD установи родителя USHHUDWidget и проверь имена и типы элементов по Docs/UI_HUD_CONTRACT.md; BindWidgetOptional использует эти точные имена.
3. В Class Defaults BP_FirstPersonPlayerController назначь HUDWidgetClass = WBP_HUD. Контроллер создаёт HUD только для локального игрока и переназначает его при смене pawn.
4. Назначения Input Action для HUD не нужны: виджет читает делегаты USHSurvivalComponent, USHInventoryComponent, USHInteractionComponent и USHBuildComponent; заряд крюка и обратный отсчёт обновляются лёгким таймером 10 Гц.
5. В PIE проверь полоски, 9 слотов, подсказку взаимодействия, заряд крюка, режим стройки, смерть/возрождение и работу у клиента в listen server.

## T47: серверная охота барракуды

1. Создай BP_Barracuda на базе ASHBarracudaActor; назначь меш барракуды и материалы из принятой ветки Claude, когда модель появится. Установи Pickup Class = BP_Pickup, Drop Item = raw_meat.
2. Поставь 1–3 барракуды у внешнего рифа в L_IslandSlice. Начальные параметры: обнаружение 18 м, атака 1,8 м, урон 18, перезарядка 2,5 с, поиск игроков 0,35 с, глубины 0,8–8 м. Новых Input Actions не нужно.
3. На listen server проверь: цель выбирается только среди живых плавающих игроков; на суше атаки нет; урон и смерть применяются сервером; после перезарядки возможна следующая атака; копьё/нож могут убить барракуду, появляется один raw_meat, событие On Bite проигрывается на клиентах.
4. Тест чистых правил: SaltHorizon.Fauna.BarracudaRules. Причина смерти отображается локализуемым текстом «Барракуда».

## T56: плавание, которое работает (Claude, 2026-12-05)

Что изменилось в C++:
- **Вода из Water-плагина.** `USHWaterSubsystem` сам находит `WaterBodyOcean` в уровне. `GetWaterSurfaceZ` — средний (ровный) уровень моря = Z актёра океана; `GetWaveSurfaceZ` — видимая поверхность с Gerstner-волнами (`GetWaterSurfaceInfoAtLocation`). Плот, мусор (`USHBuoyancyComponent`) и игрок качаются в такт с водой на экране. `SHOceanLevel` нужен только в уровнях без океана плагина (если океан есть — Z `SHOceanLevel` игнорируется). В `Build.cs` добавлен модуль `Water`.
- **Вход/выход по глубине дна.** Плаваем, когда дно под игроком глубже `SwimEnterWaterDepth = 135` см (или ¾ тела в воде при падении, или дна нет в пределах 8 м). Встаём, когда есть пол и глубина < `SwimExitWaterDepth = 115` см.
- **Вброд.** На мелководье (35–120 см воды над ступнями) ходьба и бег замедляются до ×0,55 (`WadeStartDepth`, `WadeFullDepth`, `WadeMinSpeedScale`).
- **На плаву глаза на 12 см над гребнем** (`EyesAboveWater`), игрок покачивается на волнах. Space — вверх, `IA_Dive` — вниз, вперёд — куда смотришь (как было).
- **Залезть на плот/камень:** Space у поверхности лицом к уступу не выше `ClimbMaxHeight = 130` см над водой в пределах `ClimbReach = 70` см — прыжок на него (предсказывается на клиенте, сервер повторяет).
- **События** (`BlueprintAssignable` на `CharacterMovement`): `OnSwimmingChanged(bool)`, `OnHeadUnderwaterChanged(bool)`, `OnSwimStroke` (каждые 160 см заплыва). Срабатывают на сервере и всех клиентах.
- **Отладка:** консоль `sh.Debug.Swim 1` — строка на экране: режим, есть ли море и откуда (`WaterBodyOcean`/`SHOceanLevel`), уровень моря, волна, погружение ступней, глубина дна, голова под водой, скорость.
- Тест `SaltHorizon.Player.SwimRules` (правила в `Player/SHSwimRules.h`).
- Удалены свойства `SwimEnterDepth`, `SwimExitDepth`, `FloatDepth` (если в `BP_FirstPersonCharacter` их переопределяли — значения просто пропадут).

Что сделать `ag`:
1. Собрать ветку `claude/T56-swimming`, прогнать `Automation RunTests SaltHorizon` (должно быть 20/20).
2. До T53 (океан ещё `WaterBodyCustom`) плавание идёт от `SHOceanLevel` — проверить в PIE на `L_IslandSlice`: зайти с пляжа в лагуну → вброд замедляешься → на ~1,35 м поплыл → C/Ctrl ныряешь → Space всплываешь → к берегу: встал и пошёл. С `sh.Debug.Swim 1` прислать скриншот строки, если что-то не так.
3. Проверить, что в `IMC_Default` есть `IA_Dive` (C и Left Ctrl) и `IA_Jump` (Space), а в `BP_FirstPersonCharacter` заполнено поле `DiveAction`.
4. Вода не должна блокировать Pawn: если игрок стоит на воде, у `Ocean_Tropical` → `CustomMeshComponent` поставить Collision = `NoCollision` (а с T53 — коллизия `WaterBodyCollision` только Overlap).
5. В `BP_FirstPersonCharacter` привязать `OnSwimStroke` → `SC_Swim_Stroke`, `OnHeadUnderwaterChanged` → подводный звук `SA_Underwater`/фильтр, а анимацию `A_FP_Swim` включать по `IsSwimmingInWater` (T51).
6. После T53: актёр `WaterBodyOcean` должен стоять на Z = уровень моря (0), `SHOceanLevel` можно удалить. В мультиплеере проверить, что волны у клиента и сервера совпадают (нет дёрганья игрока на плаву); если дёргается — написать в журнал, сделаю плавание по ровному уровню.
