# Контракт анимаций рук от первого лица (`SK_FPArms` / T18 / T51)

Документ для C++ (`ASHCharacter`) и Blueprint (`BP_FirstPersonCharacter`, `ABP_FirstPerson`): какие ассеты рук созданы в UE 5.8 и как их проигрывать из C++ без хардкода.

## 1. Ассеты в Content

| Назначение | Путь в UE | Параметры |
|---|---|---|
| Скелетный меш рук FP | `/Game/SaltHorizon/Characters/FPArms/SK_FPArms` | Скелет `/Game/Characters/Mannequins/Meshes/SK_Mannequin`, назначен в `BP_FirstPersonCharacter.FirstPersonMesh` |
| Материал кожи рук | `/Game/SaltHorizon/Characters/FPArms/M_Skin_FPArms` | Subsurface Profile, смягчённые AO/Roughness |
| Анимация удара инструментом | `/Game/SaltHorizon/Characters/FPArms/A_FP_Strike` | `0.80 с` |
| Монтаж удара | `/Game/SaltHorizon/Characters/FPArms/AM_FP_Strike` | `0.80 с`, `BlendIn = 0.08`, `BlendOut = 0.14`, слот `DefaultGroup.DefaultSlot` |
| Анимация гребка плавания | `/Game/SaltHorizon/Characters/FPArms/A_FP_Swim` | `1.60 с` |
| Монтаж плавания | `/Game/SaltHorizon/Characters/FPArms/AM_FP_Swim` | `1.60 с`, `BlendIn = 0.18`, `BlendOut = 0.20`, слот `DefaultGroup.DefaultSlot` |
| Звук гребка (T50) | `/Game/SaltHorizon/Audio/SC_Swim_Stroke` | 3 вариации `SFX_Swim_Stroke_01..03` |
| Звук под водой (T50) | `/Game/SaltHorizon/Audio/SC_Underwater_Ambience` | Луп, включать по `OnHeadUnderwaterChanged(true)` |
| Звук взмаха (T27) | `/Game/SaltHorizon/Audio/SC_Tool_Swing` | Проигрывать одновременно с `AM_FP_Strike` |

## 2. Сокеты предмета в руке

- `HandGrip_R` (правая рука — нож, копьё, кокос, крюк, предмет в `DA_ItemVisuals`).
- `HandGrip_L` (левая рука — резерв под факел/компас/карту).
- Оба сокета унаследованы от `SK_Mannequin` и проверены на `SK_FPArms`.

## 3. Контракт подключения в C++ (`ASHCharacter`)

Рекомендуемые `UPROPERTY(EditDefaultsOnly, Category = "Salt Horizon|Animation")` на `ASHCharacter` (назначаются в `BP_FirstPersonCharacter` без жёстких путей в C++):

```cpp
UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Salt Horizon|Animation")
TObjectPtr<UAnimMontage> StrikeMontage = nullptr; // -> AM_FP_Strike

UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Salt Horizon|Animation")
TObjectPtr<UAnimMontage> SwimStrokeMontage = nullptr; // -> AM_FP_Swim

UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Salt Horizon|Audio")
TObjectPtr<USoundBase> SwimStrokeSound = nullptr; // -> SC_Swim_Stroke

UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Salt Horizon|Audio")
TObjectPtr<USoundBase> UnderwaterAmbienceSound = nullptr; // -> SC_Underwater_Ambience
```

### Привязка событий (из T56 `USHCharacterMovementComponent`)

1. **Удар инструментом (`ServerUseSelected` / локальный вызов удара)**:
   - На `GetFirstPersonMesh()->GetAnimInstance()->Montage_Play(StrikeMontage, 1.0f)` (реплицировать визуал через `NetMulticast` или `OnRep` при необходимости).
   - Проиграть `SC_Tool_Swing`.
2. **Гребок в воде (`SHMovement->OnSwimStroke`)**:
   - Если `StrikeMontage` сейчас не играет — запустить `Montage_Play(SwimStrokeMontage, 1.0f)` на `FirstPersonMesh` (если уже не играет).
   - Проиграть 2D-звук `SC_Swim_Stroke` для локального игрока.
3. **Вход/выход головы под воду (`SHMovement->OnHeadUnderwaterChanged(bool bUnderwater)`)**:
   - При `bUnderwater == true`: запустить/раскрыть громкость лупа `SC_Underwater_Ambience` и применить приглушение (Low-Pass / SoundMix).
   - При `bUnderwater == false`: плавно заглушить `SC_Underwater_Ambience`.
4. **Выход из воды (`SHMovement->OnSwimmingChanged(false)`)**:
   - Остановить `SwimStrokeMontage` с `BlendOut = 0.20f`, если он активен.

## 4. Слот AnimInstance

- Оба монтажа используют стандартный слот `DefaultGroup.DefaultSlot`, который уже встроен в граф `ABP_FirstPerson` шаблона First Person UE 5.8 (`Slot 'DefaultSlot'` перед выходом позы). Никаких дополнительных слотов создавать не требуется.

## 5. T67: `USHFPArmsAnimInstance` вместо `ABP_FP_Copy`

С T67 руки работают от нативного класса `USHFPArmsAnimInstance` (`Source/SaltHorizon/Player/SHFPArmsAnimInstance.*`),
граф AnimBP не нужен: `FirstPersonMesh → Animation Mode = Use Animation Blueprint, Anim Class = SHFPArmsAnimInstance`.

- Клипы `A_FP_*` грузятся по имени из `ClipFolder` (`/Game/SaltHorizon/Characters/FPArms`), если не назначены явно.
- Сам читает с персонажа: скорость (покой → ходьба → бег), падение (толчок → полёт → приземление по скорости
  падения), плавание (`IsSwimmingInWater`, голова под водой → `A_FP_SwimUnder`, частота гребков от скорости),
  нырок с поверхности и вылезание из воды на плот.
- `ASHCharacter` зовёт: `PlayStrike(Item)` (в `MulticastToolSwing`), `SetHeldItem(Item)` (смена предмета),
  `PlayEat` / `PlayDrink` (использование еды/воды), `PlayPickUp` (подбор). Одиночные анимации больше не
  подменяют AnimBP (`PlayFPOneShot` / `UpdateFPArmsMode` уходят в инстанс, если он стоит).
- Инструменты по имени предмета: `*spear*` → копьё, `*axe*`/`*hammer*` → топор, `*knife*` → нож; точные id —
  в `ToolOverrides`.
- **Камера.** Клипы сделаны для глаза `AuthoredEye = (0, 3.5, 168.5)` см в пространстве меша. Каждый кадр
  ключицы сдвигаются так, что этот глаз попадает в реальную камеру, и поворачиваются вокруг него на pitch
  взгляда (`PitchAxis = (1,0,0)`, `PitchFollow = 1`). Если при взгляде вверх руки уходят вниз — `PitchFollow = -1`.
- Тест: `SaltHorizon.Player.FPArmsTools`.
