# Карта звуков «Солёного горизонта» (`/Game/SaltHorizon/Audio/`)

Все звуки сгенерированы процедурно (48 кГц, 16-бит моно, без DC-смещения, плавные огибающие) скриптами `tools/ue/gen_u1_audio.py` и `tools/ue/gen_u2_audio.py`.

## Фоновая атмосфера (уже расставлена на `L_IslandSlice`, T14)

| Ассет | Тип | Затухание | Назначение |
|---|---|---|---|
| `/Game/SaltHorizon/Audio/SFX_Ocean_Surf_Loop` | `SoundWave` (loop) | `SA_OceanSurf` (16–140 м) | Прибой океана по берегам и в лагуне (6 3D-точек) |
| `/Game/SaltHorizon/Audio/SFX_Island_Wind_Loop` | `SoundWave` (loop) | `SA_IslandWind` (14–120 м) | Тропический ветер в кронах пальм (3 3D-точки) |
| `/Game/SaltHorizon/Audio/SFX_Raft_Creak_Loop` | `SoundWave` (loop) | `SA_RaftCreak` (2,2–14 м) | Мягкий скрип брёвен плота и плеск волн о корпус |

## Игровые действия (готовые `SoundCue` с рандомизацией высоты и громкости)

| Ассет | Варианты | Куда подключать (`cx` / BP) |
|---|---|---|
| `/Game/SaltHorizon/Audio/SC_Step_Sand` | 3 (`SFX_Step_Sand_01..03`) | Шаги игрока по песку/земле |
| `/Game/SaltHorizon/Audio/SC_Step_Water` | 3 (`SFX_Step_Water_01..03`) | Шаги по мелководью / гребок в воде |
| `/Game/SaltHorizon/Audio/SC_Water_Splash` | 3 (`SFX_Water_Splash_01..03`) | `ASHHookActor::BP_OnSplash`, падение предмета/игрока в воду |
| `/Game/SaltHorizon/Audio/SC_Hook_Throw` | 1 (`SFX_Hook_Throw`) | Бросок крюка `ASHCharacter::ServerThrowHook` |
| `/Game/SaltHorizon/Audio/SC_Debris_Pickup` | 1 (`SFX_Debris_Pickup`) | `ASHDebrisActor::BP_OnCollected` |
| `/Game/SaltHorizon/Audio/SC_Raft_Build` | 2 (`SFX_Raft_Build_01..02`) | Установка детали плота `ASHRaft::AddPiece` |
| `/Game/SaltHorizon/Audio/SC_Raft_Break` | 1 (`SFX_Raft_Break`) | Разборка/разрушение детали плота `ASHRaft::RemovePieceAt` |
| `/Game/SaltHorizon/Audio/SC_Tool_Swing` | 2 (`SFX_Tool_Swing_01..02`) | Взмах ножом/копьём `ASHCharacter::BP_OnToolSwing` |
| `/Game/SaltHorizon/Audio/SC_Coconut_Crack` | 1 (`SFX_Coconut_Crack`) | Раскол кокоса ножом |
| `/Game/SaltHorizon/Audio/SC_Fish_Catch` | 1 (`SFX_Fish_Catch`) | Поимка рыбы `ASHFishActor::BP_OnCaught` |
| `/Game/SaltHorizon/Audio/SFX_Item_Consume` | 1 (`SoundWave`) | Еда/питьё `USHInventoryComponent::OnItemUsed` |

## Станции выживания (U3, T30 — `tools/ue/gen_t30_audio.py`)

| Ассет | Тип | Затухание | Назначение |
|---|---|---|---|
| `/Game/SaltHorizon/Audio/U3/SC_Campfire_Loop` (`SFX_Campfire_Loop`) | `SoundCue` (loop, 6 с) | `SA_Campfire` (1,4–13,5 м) | Треск дров и гул костра (`BP_CampfireFX`) |
| `/Game/SaltHorizon/Audio/U3/SC_Cook_Sizzle_Loop` (`SFX_Cook_Sizzle_Loop`) | `SoundCue` (loop, 4 с) | `SA_Campfire` (1,4–13,5 м) | Шкворчание готовящейся рыбы/мяса на костре и вертеле |

## Погода и тропический шторм (U6, T31 — `tools/ue/gen_t31_weather_audio.py`)

| Ассет | Тип | Назначение |
|---|---|---|
| `/Game/SaltHorizon/Audio/Weather/SC_Rain_Loop` (`SFX_Rain_Loop`) | `SoundCue` (loop, 6 с) | Тропический ливень (`BP_StormFX.RainAudio`) |
| `/Game/SaltHorizon/Audio/Weather/SC_Storm_Wind_Loop` (`SFX_Storm_Wind_Loop`) | `SoundCue` (loop, 7 с) | Штормовой ветер в кронах (`BP_StormFX.StormWindAudio`) |
| `/Game/SaltHorizon/Audio/Weather/SC_Thunder` (`SFX_Thunder_01..02`) | `SoundCue` (2 варианта, random pitch) | Близкий треск и дальние раскаты грома после вспышки молнии |

## Подводный мир и хищники U5 (T50)

| Ассет | Тип | Применение |
|---|---|---|
| `/Game/SaltHorizon/Audio/Underwater/SC_Underwater_Ambience` (`SFX_Underwater_Ambience_Loop`) | `SoundCue` (loop, `SA_Underwater`) | Глухой подводный гул, пузырьки и треск рифовых креветок (размещён на внешнем свале `L_IslandSlice`) |
| `/Game/SaltHorizon/Audio/Underwater/SC_Barracuda_Bite` (`SFX_Barracuda_Bite`) | `SoundCue` | Рывок в воде и щелчок челюстей барракуды на событии `On Bite` (`ASHBarracudaActor`) |
| `/Game/SaltHorizon/Audio/Underwater/SC_Swim_Stroke` (`SFX_Swim_Stroke_01..03`) | `SoundCue` (3 варианта, random pitch) | Гребки брассом при плавании и нырянии (`A_FP_Swim`) |
