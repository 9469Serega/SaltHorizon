# Контракт виджета HUD (`/Game/SaltHorizon/UI/WBP_HUD`) для C++ (`USHHUDWidget`, T25)

Виджет `WBP_HUD` (родитель `UUserWidget`) полностью свёрстан в стиле «тёмное дерево и парусина» (`Content/SaltHorizon/UI/Textures/*`) и проверен в PIE (`shots/t15_hud_preview.png`). Все виджеты ниже имеют `bIsVariable = true` и готовы для привязки `UPROPERTY(meta = (BindWidget))` (или `BindWidgetOptional`) в базовом C++-классе `USHHUDWidget : public UUserWidget`.

После добавления `USHHUDWidget` в `Source/SaltHorizon/UI/SHHUDWidget.h/.cpp` (Codex, T25) Antigravity сделает `Reparent` `WBP_HUD → USHHUDWidget` и назначит `HUDWidgetClass = WBP_HUD` в `BP_FirstPersonPlayerController`.

## Имена виджетов (`BindWidget`)

### 1. Полоски выживания (`USHSurvivalComponent::OnVitalsChanged`, `GetVitals`)

| Имя виджета | Тип UMG | Назначение |
|---|---|---|
| `Bar_Health` | `UProgressBar` | Здоровье `Vitals.Health / 100.f` |
| `Txt_Health` | `UTextBlock` | Целое число `0..100` |
| `Bar_Food` | `UProgressBar` | Сытость `Vitals.Food / 100.f` |
| `Txt_Food` | `UTextBlock` | Целое число `0..100` |
| `Bar_Water` | `UProgressBar` | Вода `Vitals.Water / 100.f` |
| `Txt_Water` | `UTextBlock` | Целое число `0..100` |
| `Bar_Energy` | `UProgressBar` | Бодрость `Vitals.Energy / 100.f` |
| `Txt_Energy` | `UTextBlock` | Целое число `0..100` |
| `Box_Oxygen` | `UHorizontalBox` | Показать (`SelfHitTestInvisible`), только если `Oxygen < 99.5f` или голова под водой; иначе `Collapsed` |
| `Bar_Oxygen` | `UProgressBar` | Воздух `Vitals.Oxygen / 100.f` |
| `Txt_Oxygen` | `UTextBlock` | Целое число `0..100` |
| `Box_Poison` | `UHorizontalBox` | Показать при `Vitals.PoisonSeconds > 0.f`, иначе `Collapsed` |
| `Txt_Poison` | `UTextBlock` | Текст вида `Отравление (XX с) — выпей травяной чай` |

### 2. Хотбар (`USHInventoryComponent::OnInventoryChanged`, `OnSelectedSlotChanged`)

| Имя виджета | Тип UMG | Назначение |
|---|---|---|
| `Txt_HeldItem` | `UTextBlock` | Полное русское название выбранного предмета (`FSHItemRow::Name`) или пусто |
| `Box_Hotbar` | `UHorizontalBox` | Контейнер 9 слотов |
| `Border_Slot_0` … `Border_Slot_8` | `UBorder` | Подсветка активного слота: текстура `T_UI_SlotSelected` vs `T_UI_SlotBg` (или `SetBrushColor` золотой/обычный) |
| `Txt_SlotName_0` … `Txt_SlotName_8` | `UTextBlock` | Короткое название предмета из `DT_Items` (или пусто) |
| `Txt_SlotCount_0` … `Txt_SlotCount_8` | `UTextBlock` | Количество (если `Count > 1`, иначе пусто) |

### 3. Прицел, подсказка «E — …» и замах крюка (`USHInteractionComponent::OnFocusChanged`, `ASHCharacter::GetHookCharge`)

| Имя виджета | Тип UMG | Назначение |
|---|---|---|
| `Img_Crosshair` | `UImage` | Прицел в центре (можно слегка подсвечивать при фокусе на интерактивном объекте) |
| `Box_Prompt` | `UBorder` | Показать при непустом `Prompt`, иначе `Collapsed` |
| `Txt_Prompt` | `UTextBlock` | Текст подсказки `Prompt` (например «E — Подобрать кокос») |
| `Box_HookCharge` | `USizeBox` | Показать при `GetHookCharge() > 0.01f`, иначе `Collapsed` |
| `Bar_HookCharge` | `UProgressBar` | Заряд броска крюка `0..1` |

### 4. Режим стройки (`USHBuildComponent::OnBuildModeChanged`)

| Имя виджета | Тип UMG | Назначение |
|---|---|---|
| `Box_BuildMode` | `UBorder` | Показать при `bBuildMode == true`, иначе `Collapsed` |
| `Txt_BuildPiece` | `UTextBlock` | Название детали + стоимость из `DT_BuildPieces` и подсказка клавиш (`Колесо`, `R`, `ЛКМ`, `G`) |

### 5. Экран смерти (`USHSurvivalComponent::OnDied`, `OnRevived`)

| Имя виджета | Тип UMG | Назначение |
|---|---|---|
| `Overlay_Death` | `UBorder` | Показать на `OnDied`, скрыть (`Collapsed`) на `OnRevived` |
| `Txt_DeathCause` | `UTextBlock` | Русская причина смерти (`Starvation` → голод, `Thirst` → обезвоживание, `Drowned` → утопление, `Poison` → отравление) |
| `Txt_RespawnHint` | `UTextBlock` | Обратный отсчёт до возрождения (`Возрождение на берегу через N сек...`) |
