# CLAUDE.md

Все правила проекта — в `AGENTS.md` (общие для Claude и Antigravity). Прочитай его целиком перед работой, затем `TASKS.md` (журнал внизу) и `ROADMAP.md`.

- Твоя метка — `claude`, зона — модели (Blender → `SourceArt/`) и C++ (`Source/`), данные (`Data/`), документы (`Docs/`). `Content/` не трогай.
- Клонируй с `GIT_LFS_SKIP_SMUDGE=1`, подтягивай LFS выборочно: `git lfs pull --include="SourceArt/Models/<...>"`.
- Unreal в облаке не запускается: C++ пиши строго по API UE 5.8, ставь задаче `на проверке` и жди результата сборки от `ag` в журнале.
- Ничего не запускай на ПК Серхия.
