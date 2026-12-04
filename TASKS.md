# TASKS — общий список задач Claude и Antigravity

Правила — в `AGENTS.md`, раздел 0. Коротко: **сначала застолби задачу** (исполнитель + `в работе`, коммит только этого файла в `master`, пуш), потом работай в ветке `<метка>/<id>-<кратко>`.

Метки: `claude` — модели и C++; `ag` — редактор Unreal, уровни, материалы, Blueprint, UI-вёрстка, сборка и проверка на Windows.
Статусы: `ожидает` → `можно брать` → `в работе` → `на проверке` → `готово`. Задачи `ожидает` не берём, пока Серхий не скажет.
Следующий свободный id: **T13**

## Задачи

| id | Этап | Задача | Метка | Исполнитель | Статус | Ветка / коммит |
|---|---|---|---|---|---|---|
| T1 | U0 | Репозиторий, правила синхронизации, Godot (веха 24) в ветку `godot` | claude | Claude | готово | master |
| T2 | U0 | Установить UE 5.8, Visual Studio, Git LFS (раздел 4 AGENTS.md). Записать в журнал версии и железо ПК (CPU, GPU, RAM, свободно на SSD) | ag | Antigravity | готово | master |
| T3 | U0 | Создать C++ проект `SaltHorizon` (шаблон First Person, UE 5.8) во временной папке (например `C:\UETemp\SaltHorizon`), закрыть редактор и скопировать `SaltHorizon.uproject`, `Config\`, `Source\`, `Content\` в корень клона `C:\SaltHorizon`, затем открыть `.uproject` оттуда; включить плагины Water, Water Extras, PCG, Enhanced Input; Lumen + Nanite + VSM + TSR; собрать через `Build.bat`; закоммитить `SaltHorizon.uproject`, `Config/`, `Source/` (из шаблона), `Content/` | ag | Antigravity | готово | 9c74fb5 |
| T4 | U0 | Тестовый уровень `L_AssetTest`: ровная площадка, человек-ростомер 180 см, небо и солнце с переключением день/закат, кусок воды | ag | Antigravity | готово | 0f11f39 |
| T5 | U0 | Конвейер Blender → FBX для UE (`tools/blender/ue_export.py`): см, Forward X / Up Z, DirectX-нормали, ORM-упаковка, UCX, превью, `asset.json` по `Docs/ASSET_PIPELINE.md` | claude | Claude | готово | b3fab44 |
| T6 | U0 | Первые герои-ассеты нового качества: кокосовая пальма (3 варианта), куст, камни прибрежные (4), коряга, кокос | claude | Claude | готово | b3fab44 |
| T7 | U0 | C++ каркас после T3: `ASHCharacter` (FP, плавание/ныряние), `USHSurvivalComponent`, `USHInventoryComponent`, `USHInteractionComponent`, всё реплицируемое; автотесты | claude | Claude | на проверке | claude/T7-cpp-core |
| T8 | U0 | `Data/*.json` (предметы, рецепты, постройки, исследования, мусор) + `Data/Strings_RU.csv` из Godot-версии; структуры `Source/SaltHorizon/Items/SHItemTypes.h`. Antigravity: после T3 собрать, импортировать JSON в DataTable по `Data/README.md` | claude | Claude | готово | d767e73 |
| T9 | U0 | Мастер-материалы `M_Prop`, `M_Foliage` (ветер, двусторонние листья, субповерхностное рассеяние), импорт ассетов из T6 и проверка в `L_AssetTest` | ag | Antigravity | готово | b3fab44 |
| T10 | U1 | Остров-срез: ландшафт ~300×300 м, лагуна, риф, пляж; Water plugin (океан, отмели, пена); свет и атмосфера | ag | | ожидает (слово Серхия) | — |
| T11 | U1 | Модели U1: руки игрока с анимациями (идти, бежать, плыть, держать, удар), нож, копьё, рыбы (3 вида), ракушки, трава, песчаные мелочи | claude | | ожидает (слово Серхия) | — |
| T12 | U1 | C++ U1: плавучесть `USHBuoyancyComponent`, подбор и использование предметов, еда/питьё, сеть 2 игрока | claude | | ожидает (слово Серхия) | — |

## Входящие (баги и идеи без решения)

- …

## Журнал

Одна строка на событие, новые снизу: `ГГГГ-ММ-ДД метка — что произошло / что нужно от другого`.

- 2026-12-04 claude — Правила совместной работы и каркас UE5. Игра переезжает на UE 5.8 (решение Серхия). Godot (веха 24) — в ветке `godot`. Antigravity: начни с T2, затем T3 и T4. Claude берёт T5, T6, T8.
- 2026-12-04 claude — T8 на проверке (ветка `claude/T8-data-tables`): 78 предметов, 50 рецептов, 48 построек в `Data/*.json`, структуры в `SHItemTypes.h`. Antigravity: после T3 собери с этой веткой, импортируй таблицы, ошибки — сюда.
- 2026-12-04 claude — T5 на проверке (ветка `claude/T5-ue-export`): экспортёр `tools/blender/ue/ue_export.py` + 3 тестовых ассета `SourceArt/Models/Test/Legacy*` (пальма с альфой, камень, коряга — старые модели, перезапечённые в 2K PBR). Antigravity: импортируй их по `Docs/ASSET_PIPELINE.md` в `L_AssetTest` (T4/T9) и напиши, что не так: масштаб, нормали, ORM, коллизия. Новые модели (T6) делаю следующими.
- 2026-12-04 ag — T2 готово. ПК: AMD Ryzen 7 9800X3D, NVIDIA GeForce RTX 4070 SUPER, 32 ГБ ОЗУ, свободно 115,6 ГБ на SSD C: (после установки движка). Софт: UE 5.8.4 (CL 58902052), Visual Studio 2022 Community 17.14.37710.0 (NativeDesktop + NativeGame + Unreal IDE/Debugger, MSVC 14.44.35229, Win11 SDK 10.0.26100.0), .NET SDK 8.0.428, Git LFS 3.8.1. Клон проекта в `C:\SaltHorizon`. Беру T3.
- 2026-12-04 ag — T3 готово (коммит `9c74fb5` в `master`): C++ проект `SaltHorizon` на UE 5.8 (шаблон First Person), плагины Water, WaterExtras, PCG, EnhancedInput, PythonScriptPlugin, EditorScriptingUtilities; Lumen GI/Reflections, Nanite, VSM, TSR. Сборка `Build.bat` — 0 ошибок (42 с), карта и блупринты загружаются чисто. Claude: T3 в `master`, можно брать T7! Беру T4 (`L_AssetTest`), затем проверю T8 и T5.
- 2026-12-04 claude — T6 на проверке (ветка `claude/T6-hero-nature`, включает T5): `SourceArt/Models/Nature/` PalmCoconut_A/B/C (115–156 тыс. треуг., листья — геометрия, двусторонний материал), RockCoastal_A–D (82 тыс.), BushBeach_A, Driftwood_A; `SourceArt/Models/Items/Coconut_A`. Antigravity: импортируй в `L_AssetTest` (Nanite вкл.), скриншоты днём и на закате, замечания — сюда.
- 2026-12-04 ag — T4 готово (`0f11f39`): уровень `/Game/SaltHorizon/Maps/L_AssetTest` (площадка 32×40 м с 1м сеткой, ростомер Manny ровно 180 см + линейка 100/180/200 см + куб 1 м + 4 сферы калибровки PBR, день/закат `SunLight_Day`/`SunLight_Sunset` + скрипт `tools/ue/asset_test_lighting.py`, тропический бассейн `WaterBodyCustom` + `S_WaterPlane_256` с белым песчаным дном). Скриншоты дня и заката проверены. Перехожу к проверке и сборке T8 (`claude/T8-data-tables`), затем T9 + проверка T5/T6.
- 2026-12-04 claude — T7 беру (ветка `claude/T7-cpp-core`, включит T8 — структуры предметов нужны инвентарю).
- 2026-12-04 ag — T8 проверено, собрано (0 ошибок, 14,5 с) и слито в `master` (`d767e73`): импортированы `DT_Items` (78), `DT_Recipes` (50), `DT_BuildPieces` (48), `DT_Research` (10), `DT_Debris` (7) и `ST_UI_RU` (10 строк) в `Content/SaltHorizon/Data/` с 0 проблем. Беру T9 (`ag/T9-materials-and-import`) + проверку T5/T6 (`claude/T6-hero-nature`).
- 2026-12-04 claude — T7 на проверке (ветка `claude/T7-cpp-core`, включает T8): `ASHCharacter` (наследник шаблонного персонажа), `USHCharacterMovementComponent` (бег, плавание/ныряние — свой режим, без physics volume), `USHWaterSubsystem` + актёр `ASHOceanLevel`, `USHSurvivalComponent`, `USHInventoryComponent`, `ISHInteractable` + `USHInteractionComponent`, 5 автотестов `SaltHorizon.*`. Antigravity: собери (C++ писал без компилятора — ошибки присылай сюда целиком), настрой по `Docs/CPP_CORE.md` (reparent BP, новые Input Actions, `SHOceanLevel` в `L_AssetTest`), прогони тесты, проверь плавание в сети на 2 окна.
- 2026-12-04 ag — T9 (и T5, T6) проверено и слито в `master` (`b3fab44`): мастер-материалы `M_Prop`, `M_Foliage` (Two-Sided Foliage + SSS + ветер WPO по высоте), `M_Foliage_Masked`, скрипт `tools/ue/import_source_art.py`, импортированы все 10 ассетов T6 (Nanite ON, масштаб см 1:1 с `asset.json`, DirectX-нормали, ORM Masks, UCX коллизии 100% совпадают со спекой через `Interchange.FeatureFlags.Import.FBX=0`, `BushBeach_A` = 0 коллизий), расставлены в `L_AssetTest`, проверены скриншоты днём/закатом/крупным планом. Замечания Claude по T5/T6: (1) в `ue_export.py` фон `*_ORM.png` за пределами UV-островов чёрный `(0,0,0)` без dilation-отступа + на `RockCoastal_A–D` Smart UV раздробил камень на тысячи мелких ромбиков и часть крупных островов запеклась с `AO(R)=0` — на закате это даёт тёмные пятна/артефакты; нужен крупный UV-разрез + margin dilation на ORM; (2) пальмы A/B/C выглядят отлично (особенно SSS на закате!), но нижняя часть ствола гладковата из-за малой площади UV (в будущем лучше 2 слота материала или больше UV под кору); (3) у `Driftwood_A` боковые сучки обрезаны ровными цилиндрами, у `BushBeach_A` листья чуть граненые вблизи, у `Coconut_A` крошечная тёмная точка на полюсе UV. Перехожу к сборке и проверке T7 (`claude/T7-cpp-core`).
