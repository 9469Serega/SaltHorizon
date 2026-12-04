# Референс рук и скелета шаблона UE 5.8 (T17)

Экспортировано из Unreal Engine 5.8 (`BP_FirstPersonCharacter` → `FirstPersonMesh` и `Mesh`) для задачи **T18** (свои загорелые руки игрока с браслетом/повязкой на том же скелете).

## Файлы

- `SKM_Manny_Simple.fbx` — скелетный меш `/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple` со скелетом `/Game/Characters/Mannequins/Meshes/SK_Mannequin`.
- `Anim_Idle.fbx` — `/Game/Characters/Mannequins/Anims/Unarmed/MM_Idle`.
- `Anim_Walk_Fwd.fbx` — `/Game/Characters/Mannequins/Anims/Unarmed/Walk/MF_Unarmed_Walk_Fwd`.
- `Anim_Fall_Loop.fbx` — `/Game/Characters/Mannequins/Anims/Unarmed/Jump/MM_Fall_Loop` (референс для плавания).
- `Anim_Attack_01.fbx` — `/Game/Characters/Mannequins/Anims/Unarmed/Attack/MM_Attack_01` (референс для удара ножом/копьём).
- `skeleton_info.json` — точные пути ассетов, кости рук/торса и параметры сокетов.

## Ключевые сокеты (из `skeleton_info.json`)

- **`HandGrip_R`** (основной хват предметов `ASHCharacter::FirstPersonHandSocket`): кость `hand_r`, `loc = (-7.012, 2.049, 0.0)` см, `rot(P,Y,R) = (0, 90, 0)`.
- **`HandGrip_L`**: кость `hand_l`, `loc = (7.521, -2.529, 0.0)` см, `rot(P,Y,R) = (0, 90, 180)`.

При импорте новых рук в UE5 укажем существующий скелет `/Game/Characters/Mannequins/Meshes/SK_Mannequin`, поэтому все анимации `ABP_FP_Copy` и сокет `HandGrip_R` заработают сразу без ретаргетинга.
