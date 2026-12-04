# Модели: Blender (Claude) → Unreal (Antigravity)

## Что делает Claude

Скрипты `tools/blender/` (Python + `bpy`, без интерфейса Blender) строят модели процедурно, запекают текстуры и экспортируют в `SourceArt/`.

**Структура папки ассета** `SourceArt/Models/<Категория>/<Имя>/`:

| Файл | Что это |
|---|---|
| `SM_<Имя>.fbx` | статичный меш (LOD0 высокой детализации; для Nanite LOD не нужны) |
| `SK_<Имя>.fbx` | скелетный меш (животные, руки игрока, персонаж) + `A_<Имя>_<Действие>.fbx` анимации |
| `T_<Имя>_BC.png` | Base Color (sRGB), альфа — маска прозрачности для листвы |
| `T_<Имя>_N.png` | нормали, **DirectX** (Y−) |
| `T_<Имя>_ORM.png` | R — AO, G — Roughness, B — Metallic (линейная) |
| `T_<Имя>_E.png` | свечение (если есть) |
| `preview.png` | рендер-превью с трёх сторон |
| `asset.json` | метаданные (см. ниже) |

**Категории**: `Nature` (пальмы, кусты, камни), `Sea` (рыбы, акулы, кораллы), `Animals`, `Building` (детали плота и построек), `Stations`, `Items` (инструменты, еда, ресурсы), `Debris` (мусор на воде), `Characters` (игрок, руки), `Props`.

**Правила экспорта**: единицы — сантиметры, Forward X, Up Z, точка опоры — низ по центру (у деталей стройки — угол ячейки сетки), применённые трансформации, сглаживание по рёбрам (Smoothing: Face), тангенты из Blender. Коллизия — `UCX_SM_<Имя>_NN` (выпуклые). Сетка стройки: 200 см.

**Текстуры**: 2048² по умолчанию, 1024² для мелочи, 4096² только для крупных героев с согласия Серхия. Запекание из процедурных материалов Blender (износ, грязь, соль, мох, сколы). Тайловые материалы (песок, камень, дерево, кора) — `SourceArt/Textures/<Имя>/` для мастер-материалов.

**asset.json** (пример):
```json
{ "name": "PalmCoconut_A", "type": "static", "size_cm": [420, 380, 980],
  "nanite": true, "foliage": true, "wind": "trunk+fronds",
  "collision": "UCX", "sockets": [], "material": "M_Foliage",
  "notes": "Листья двусторонние, альфа в BC." }
```

## Что делает Antigravity

1. Импорт в `Content/SaltHorizon/<Категория>/<Имя>/` (Interchange FBX): Import Uniform Scale 1.0, Normal Import Method — Import Normals and Tangents, Generate Missing Collision — выкл, если есть UCX. Nanite — по `asset.json`.
2. Текстуры: `_BC` sRGB, `_N` Normalmap, `_ORM` и маски — Masks (без sRGB).
3. Материал — **инстанс** от мастер-материала (`M_Prop`, `M_Foliage`, `M_Creature`, `M_Water_Prop`...); новые мастер-материалы делает Antigravity.
4. Проверка в тестовом уровне `L_AssetTest`: свет днём и закатом, сравнение размера с персонажем, скриншот в `shots/`. Замечания — в журнал `TASKS.md`.
5. Повторный экспорт с тем же именем → Reimport, ссылки в уровнях сохраняются.
