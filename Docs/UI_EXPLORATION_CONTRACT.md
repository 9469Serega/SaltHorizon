# Контракт окон исследования и прогресса (`WBP_Map`, `WBP_Journal`, `WBP_Skills`, T33)

Документ для привязки C++ (`cx`, этап U6) к готовым UMG-виджетам `/Game/SaltHorizon/UI/WBP_Map`, `WBP_Journal` и `WBP_Skills` в едином стиле «тёмное дерево, парусина и морской пергамент».

## 1. `/Game/SaltHorizon/UI/WBP_Map` (клавиша `M`)

| Имя `BindWidget` | Класс UMG | Назначение |
|---|---|---|
| `Img_MapParchment` | `UImage` | Выветренный пергамент архипелага с сеткой и розой ветров |
| `Canvas_MapMarkers` | `UCanvasPanel` | Слой меток островов (C++ очищает образцы и размещает открытые острова по нормализованным координатам `Anchors = (nx, ny)`) |
| `Img_PlayerPin` | `UImage` | Стрелка позиции игрока (`SetRenderTransformAngle(YawDeg)` и `SetAnchors`) |
| `Txt_MapCoords` | `UTextBlock` | Текущие координаты и название ближайшего биома |
| `Txt_MapLegend` | `UTextBlock` | Нижняя строка-подсказка (подзорная труба, курс) |
| `Btn_MapClose` | `UButton` | Кнопка закрытия карты |

## 2. `/Game/SaltHorizon/UI/WBP_Journal` (клавиша `J`)

| Имя `BindWidget` | Класс UMG | Назначение |
|---|---|---|
| `Txt_NotesCounter` | `UTextBlock` | Счётчик «Записки: X / 16 • Трофеи: Y / 3» |
| `Txt_CurrentQuestTitle` | `UTextBlock` | Заголовок текущей сюжетной цели |
| `Txt_CurrentQuestDesc` | `UTextBlock` | Подробное описание цели |
| `VBox_Trophies` | `UVerticalBox` | Блок трофеев (`Txt_Trophy_0..2`: Солёный крокодил, Каменный групер, Гигантский осьминог) |
| `Scroll_NotesList` | `UScrollBox` | Прокручиваемый список из 16 записок экспедиции «Альбатрос» |
| `Txt_NoteTitle` | `UTextBlock` | Заголовок выбранной записки (тёмные чернила на листе `T_UI_JournalPage`) |
| `Txt_NoteAuthor` | `UTextBlock` | Автор записки (Вера Ланская / капитан Орлов / механик Гусев) |
| `Txt_NoteBody` | `UTextBlock` | Текст записки с автопереносом |
| `Btn_JournalClose` | `UButton` | Кнопка закрытия журнала |

## 3. `/Game/SaltHorizon/UI/WBP_Skills` (клавиша `K`)

Семь навыков в фиксированном порядке `0..6`: `0` Выносливость, `1` Плавание, `2` Охота, `3` Рыбалка, `4` Собирательство, `5` Ремесло, `6` Кулинария.

| Имя `BindWidget` | Класс UMG | Назначение |
|---|---|---|
| `Txt_SkillLvl_0..6` | `UTextBlock` | Текущий уровень навыка («Ур. N») |
| `Bar_Skill_0..6` | `UProgressBar` | Прогресс опыта до следующего уровня (`0..1`) |
| `Txt_SkillBonus_0..6` | `UTextBlock` | Активный бонус текущего уровня |
| `Btn_SkillsClose` | `UButton` | Кнопка закрытия окна навыков |
