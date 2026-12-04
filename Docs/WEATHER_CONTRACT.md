# Контракт погоды и тропического шторма (`MPC_Weather`, `BP_StormFX`, T31)

Документ для серверной репликации погоды в C++ (`cx`, этап U6) и подключения эффектов дождя/молний/звуков.

## 1. Параметры `MPC_Weather` (`/Game/SaltHorizon/Sky/MPC_Weather`)

| Скалярный параметр | По умолчанию | Назначение |
|---|---|---|
| `RainIntensity` | `0.0` | Интенсивность дождя `0..1` (управляет прозрачностью `M_RainSheet`) |
| `WindStrength` | `0.2` | Сила ветра `0..1` (0.2 ясно → 0.45 пасмурно → 0.7 дождь → 1.0 шторм) |
| `Wetness` | `0.0` | Влажность поверхностей `0..1` (песок, камни, палуба плота) |
| `LightningFlash` | `0.0` | Короткий импульс вспышки молнии `0..1` (затухание ~0.18 с) |

## 2. Пресеты (`tools/ue/set_weather.py`: `clear`, `overcast`, `rain`, `storm`)

| Пресет | `SunLight` | `SkyLight` | `FogDensity` | `RainIntensity` | `WindStrength` |
|---|---|---|---|---|---|
| `clear` | `10.5` (`#FFF4E0`) | `1.00` | `0.0014` | `0.00` | `0.20` |
| `overcast` | `3.4` (`#CED8E6`) | `0.72` | `0.0042` | `0.00` | `0.45` |
| `rain` | `1.8` (`#ACBED4`) | `0.52` | `0.0075` | `0.65` | `0.70` |
| `storm` | `0.65` (`#7E94B6`) | `0.32` | `0.0115` | `1.00` | `1.00` |

## 3. Материалы и префаб

- `/Game/SaltHorizon/Materials/Weather/M_RainSheet` (`Translucent`, `Unlit`, Two-Sided, угловое затухание без швов; параметры `RainColor`, `RainIntensity`).
- `/Game/SaltHorizon/Materials/Weather/M_LightningBolt` (`Additive`, `Unlit`, Two-Sided; параметр `FlashAlpha` — показывать на `0.12–0.22 с` на расстоянии 250–450 м над морем, затем через задержку `Dist / 340` с проигрывать `SC_Thunder`).
- `/Game/SaltHorizon/Blueprints/BP_StormFX` — 2 концентрических кольца из 12 дождевых завес (`NoCollision`, `CastShadow = false`, следовать за локальной камерой на клиенте; на выделенном сервере не спавнить!) + `RainAudio` (`SC_Rain_Loop`) и `StormWindAudio` (`SC_Storm_Wind_Loop`).

## 4. Звуки погоды (`/Game/SaltHorizon/Audio/Weather/`)

- `SC_Rain_Loop` (`SFX_Rain_Loop`, 48 кГц, 6.0 с, бесшовный цикл) — тропический ливень и капли по пальмам.
- `SC_Storm_Wind_Loop` (`SFX_Storm_Wind_Loop`, 48 кГц, 7.0 с, бесшовный цикл) — порывистый штормовой ветер.
- `SC_Thunder` (`SFX_Thunder_01` близкий разряд + `SFX_Thunder_02` дальний раскат, случайный выбор и питч `0.85..1.12`).
