# Контракт меню инвентаря и паузы (`WBP_Inventory`, `WBP_PauseMenu`, T28) для C++ (`cx`)

Оба виджета свёрстаны в едином стиле «тёмное дерево и парусина» (`Content/SaltHorizon/UI/Textures/*`) и проверены в PIE (`shots/t28_inventory_preview.png`, `shots/t28_pause_preview.png`). Все виджеты ниже имеют `bIsVariable = true` под `UPROPERTY(meta = (BindWidget))`.

## 1. `/Game/SaltHorizon/UI/WBP_Inventory` (клавиша Tab / I)

| Имя виджета | Тип UMG | Назначение |
|---|---|---|
| `Grid_Slots` | `UUniformGridPanel` | Сетка 4×9 (36 слотов, верхняя строка 0..8 — хотбар) |
| `Btn_InvSlot_0` … `Btn_InvSlot_35` | `UButton` | Клик — выбрать слот / перенести предмет (`USHInventoryComponent::ServerMoveSlot`) |
| `Txt_InvName_0` … `Txt_InvName_35` | `UTextBlock` | Короткое название предмета |
| `Txt_InvCount_0` … `Txt_InvCount_35` | `UTextBlock` | Количество (пусто, если `<= 1`) |
| `Panel_ItemInfo` | `UBorder` | Карточка выбранного предмета |
| `Txt_SelItemTitle` | `UTextBlock` | Полное русское название выбранного предмета |
| `Txt_SelItemDesc` | `UTextBlock` | Описание и эффекты (сытость/вода/урон/прочность) |
| `Btn_ItemUse` | `UButton` | Использовать / съесть выбранный слот |
| `Btn_ItemSplit` | `UButton` | Разделить стак (`ServerSplitSlot`) |
| `Btn_ItemDrop` | `UButton` | Выбросить (`ServerDropSlot`) |
| `Btn_Cat_All`, `Btn_Cat_Tools`, `Btn_Cat_Surv`, `Btn_Cat_Build` | `UButton` | Фильтр категорий рецептов |
| `Scroll_Recipes` | `UScrollBox` | Прокрутка списка рецептов (`DT_Recipes`) |
| `VBox_Recipes` | `UVerticalBox` | Контейнер строк рецептов (очистить и заполнить динамически из `DT_Recipes` / `USHCraftingComponent`) |
| `Txt_CraftStatus` | `UTextBlock` | Статус выбранного рецепта / нехватка ресурсов |
| `Btn_Craft` | `UButton` | Запустить крафт выбранного рецепта |

## 2. `/Game/SaltHorizon/UI/WBP_PauseMenu` (клавиша Esc)

| Имя виджета | Тип UMG | Назначение |
|---|---|---|
| `Btn_Resume` | `UButton` | Закрыть паузу, вернуть `FInputModeGameOnly` |
| `Btn_Save` | `UButton` | Сохранить мир (сервер/хост, U4) |
| `Btn_Gfx_Low`, `Btn_Gfx_Med`, `Btn_Gfx_High`, `Btn_Gfx_Epic` | `UButton` | Уровни масштабируемости `UGameUserSettings::SetOverallScalabilityLevel(0..3)` + `ApplySettings` |
| `Slider_Volume` | `USlider` | Громкость `0..1` |
| `Txt_Volume` | `UTextBlock` | Текст вида `85%` |
| `Slider_FOV` | `USlider` | Поле зрения `0..1` → `70°..110°` |
| `Txt_FOV` | `UTextBlock` | Текст вида `90°` |
| `Btn_MainMenu` | `UButton` | Возврат в главное меню |
| `Btn_Quit` | `UButton` | `UKismetSystemLibrary::QuitGame` |
