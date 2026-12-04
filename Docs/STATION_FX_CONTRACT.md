# Эффекты станций выживания (`BP_CampfireFX`, T30)

Документ для подключения эффектов и звуков костра/коптильни/плавильни в C++ (`cx`, этап U3) и Blueprints.

## 1. Готовый префаб `/Game/SaltHorizon/Blueprints/BP_CampfireFX`

- Корневой компонент `CampfireRoot` (`USceneComponent`, масштаб `1, 1, 1`) — можно спавнить отдельно как временный костёр или прикреплять через `UChildActorComponent` к станции (`ASHStationActor` — костёр, вертел, коптильня, плавильня).
- Содержит:
  - `Stone_0..9` (`SM_RockCoastal_D`) — кольцо из 10 прибрежных камней радиусом ~44 см, слегка утопленных в грунт (`Z = -4.5 см`);
  - `Log_0..5` (`SM_Driftwood_A`) — 6 поленьев, сложенных к центру;
  - `EmberBed` (`SM_RockCoastal_C` + `M_CampfireEmbers`) — бугристая матовая куча тлеющих углей с «дышащими» трещинами;
  - `Flame_0..3` (`M_CampfireFlame`, `NoCollision`, `CastShadow = false`) — 4 скрещённых анимированных плоскости пламени;
  - `Smoke_0..1` (`M_CampfireSmoke`, `NoCollision`, `CastShadow = false`) — 2 плоскости мягкого дыма с угловым затуханием (без шва под любым ракурсом);
  - `FireLight` (`UPointLightComponent`, `480 lm`, `Color(255, 98, 24)`, `AttenuationRadius = 950 см`, `SourceRadius = 24 см`, тени вкл.) — откалиброван под ночную автоэкспозицию UE5 и Lumen GI;
  - `FireAudio` (`UAudioComponent`) — зацикленный 3D-треск костра `SC_Campfire_Loop`.
- **Выключение/затухание огня**: скрыть `Flame_0..3`, `Smoke_0..1`, снизить интенсивность `FireLight` до `0` (или `40 lm` для тлеющих углей), поставить `EmberGlow = 0` на MID `M_CampfireEmbers` и вызвать `FireAudio->Stop()`.

## 2. Материалы `/Game/SaltHorizon/Materials/FX/`

| Ассет | Blend / Shading | Параметры MID |
|---|---|---|
| `M_CampfireFlame` | `Additive` / `Unlit` / Two-Sided | `FlameOuterColor`, `FlameCoreColor`, `EmissiveIntensity` (`2.4`) |
| `M_CampfireEmbers` | `Opaque` / `DefaultLit` (матовый, `Specular=0.04`) | `EmberGlow` (`9.5`) |
| `M_CampfireSmoke` | `Translucent` / `DefaultLit` / Two-Sided | `SmokeColor`, `SmokeOpacity` (`0.16`) |

## 3. Звуки U3 `/Game/SaltHorizon/Audio/U3/`

| Ассет | Тип | Назначение |
|---|---|---|
| `SFX_Campfire_Loop` / `SC_Campfire_Loop` | 48 кГц, 6.0 с, бесшовный цикл | Треск поленьев и мягкий гул пламени (аттенюация `SA_Campfire`, 1.4–13.5 м) |
| `SFX_Cook_Sizzle_Loop` / `SC_Cook_Sizzle_Loop` | 48 кГц, 4.0 с, бесшовный цикл | Шкворчание рыбы/мяса на костре или вертеле (включать, пока в станции готовится еда) |
| `SA_Campfire` | `SoundAttenuation` | Логарифмическое 3D-затухание огня и готовки |
