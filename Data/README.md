# Data

Таблицы игры. Пишет Claude, Antigravity импортирует их в DataTable в `Content/SaltHorizon/Data/`.

| Файл | DataTable | Структура строки (C++) |
|---|---|---|
| `Items.json` | `DT_Items` | `FSHItemRow` |
| `Recipes.json` | `DT_Recipes` | `FSHRecipeRow` |
| `BuildPieces.json` | `DT_BuildPieces` | `FSHBuildPieceRow` |
| `Research.json` | `DT_Research` | `FSHResearchRow` |
| `Debris.json` | `DT_Debris` | `FSHDebrisRow` |
| `Strings_RU.csv` | String Table `ST_UI_RU` | — (ключ → текст) |

Структуры — `Source/SaltHorizon/Items/SHItemTypes.h`.

**Импорт (Antigravity):** перетащить `.json` в Content Browser → Import As: DataTable → выбрать структуру из таблицы. Поле `Name` становится именем строки. После правки файла Claude — правой кнопкой на DataTable → Reimport. В DataTable руками ничего не правим: всё меняется в JSON, иначе правки пропадут при реимпорте.

**Модели и иконки по имени**: меш предмета — `/Game/SaltHorizon/Items/<ModelName>/SM_<ModelName>`, иконка — `T_Icon_<id>`. Пока модели нет, используется `IconTint`.

**Откуда данные**: перенесены из Godot-версии (ветка `godot`, `scripts/items.gd`, веха 24) скриптом `tools/data/godot_items_to_ue.py`: 78 предметов, 50 рецептов, 48 построек, 10 исследований, 7 видов мусора. Дальше правим JSON напрямую.
