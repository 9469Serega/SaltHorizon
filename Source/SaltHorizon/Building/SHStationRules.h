// Salt Horizon — R3: what the working stations produce, and how fast. Pure rules, unit-tested.
//   rain_catcher  collects rain water (drink it, or fill cups and canisters)
//   fish_trap     catches fish when it stands in water
//   crab_trap     catches crabs on the water line
//   salt_pan      dries sea salt in the sun
// The signal fire burns for a game day once lit with wood (warmth, light, the finale's beacon).

#pragma once

#include "CoreMinimal.h"

struct FSHStationRule
{
	FName Output;          // item given (rain_catcher: NAME_None, water is drunk or poured)
	int32 MaxStored = 0;
	float SecondsPerUnit = 60.f;
};

namespace SHStationRules
{
	inline const FName RainCatcher(TEXT("rain_catcher"));
	inline const FName FishTrap(TEXT("fish_trap"));
	inline const FName CrabTrap(TEXT("crab_trap"));
	inline const FName SaltPan(TEXT("salt_pan"));
	inline const FName SignalFire(TEXT("signal_fire"));
	inline const FName Campfire(TEXT("campfire"));

	inline constexpr float SignalFireSeconds = 1200.f; // one game day
	inline constexpr int32 SignalFireWood = 3;
	inline constexpr float RainWaterPerUnit = 15.f;    // thirst restored by one unit of rain water

	inline bool Find(FName Piece, FSHStationRule& Out)
	{
		if (Piece == RainCatcher) { Out = { NAME_None, 4, 40.f }; return true; }
		if (Piece == FishTrap) { Out = { FName(TEXT("raw_fish")), 3, 240.f }; return true; }
		if (Piece == CrabTrap) { Out = { FName(TEXT("crab_meat")), 2, 300.f }; return true; }
		if (Piece == SaltPan) { Out = { FName(TEXT("salt")), 4, 180.f }; return true; }
		return false;
	}

	/** Advances the station by Seconds at Rate (0 = stopped: no rain, no water, no sun). Returns the new stock. */
	inline int32 Produce(const FSHStationRule& Rule, int32 Stored, float& Progress, float Seconds, float Rate)
	{
		if (Rule.MaxStored <= 0 || Rule.SecondsPerUnit <= 0.f || Stored >= Rule.MaxStored)
		{
			Progress = 0.f;
			return FMath::Clamp(Stored, 0, FMath::Max(0, Rule.MaxStored));
		}
		Progress += FMath::Max(0.f, Seconds) * FMath::Clamp(Rate, 0.f, 2.f);
		while (Progress >= Rule.SecondsPerUnit && Stored < Rule.MaxStored)
		{
			Progress -= Rule.SecondsPerUnit;
			++Stored;
		}
		if (Stored >= Rule.MaxStored)
		{
			Progress = 0.f;
		}
		return Stored;
	}

	/** Production rate from the surroundings. */
	inline float RateFor(FName Piece, float Rain, float Daylight, float WaterDepthCm)
	{
		if (Piece == RainCatcher) { return Rain > 0.05f ? Rain * 1.5f : 0.f; }
		if (Piece == FishTrap) { return WaterDepthCm > 40.f ? 1.f : 0.f; }
		if (Piece == CrabTrap) { return (WaterDepthCm > -60.f && WaterDepthCm < 80.f) ? 1.f : 0.f; }
		if (Piece == SaltPan) { return (Daylight > 0.35f && Rain < 0.1f) ? Daylight : 0.f; }
		return 0.f;
	}
}
