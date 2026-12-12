// Salt Horizon — R5: the way home. Pure rules, unit-tested.
//   Three trials of the ocean: ride out a storm of the storm season, raise the generator from the sunken
//   «Альбатрос», get past the old shark «Капитан» to the weather station on the flat atoll.
//   Then repair the radio beacon (generator + scrap) and choose: call for help, or stay.

#pragma once

#include "CoreMinimal.h"

namespace SHStoryRules
{
	inline constexpr int32 RadioScrap = 4;
	inline constexpr float StationRadius = 4000.f; // cm around the radio: "reached the station"

	enum class ERadioCheck : uint8
	{
		Ready,
		NeedStorm,
		NeedGenerator,
		NeedScrap,
		AlreadyRepaired
	};

	inline ERadioCheck CheckRadio(bool bRepaired, bool bStormTrial, bool bHasGenerator, int32 Scrap)
	{
		if (bRepaired)
		{
			return ERadioCheck::AlreadyRepaired;
		}
		if (!bHasGenerator)
		{
			return ERadioCheck::NeedGenerator;
		}
		if (Scrap < RadioScrap)
		{
			return ERadioCheck::NeedScrap;
		}
		if (!bStormTrial)
		{
			return ERadioCheck::NeedStorm;
		}
		return ERadioCheck::Ready;
	}

	/** The storm trial: a storm of the storm season blew itself out while the survivor was alive. */
	inline bool StormRiddenOut(bool bSawStorm, float StormNow, bool bSeasonDay, bool bAlive)
	{
		return bSawStorm && StormNow < 0.2f && bSeasonDay && bAlive;
	}

	struct FTideEvent
	{
		double Hours = 0.0; // absolute world hours
		bool bHigh = false;
	};

	/** The next Count high and low waters after Hours (highs at 03:00 and 15:00, lows at 09:00 and 21:00). */
	inline TArray<FTideEvent> TideTable(double Hours, int32 Count)
	{
		TArray<FTideEvent> Out;
		const double Base = FMath::FloorToDouble(Hours / 6.0) * 6.0; // events every 6 h at 3, 9, 15, 21
		for (int32 Step = 0; Out.Num() < Count && Step < Count + 4; ++Step)
		{
			const double At = Base + 3.0 + 6.0 * Step;
			if (At <= Hours)
			{
				continue;
			}
			const int32 HourOfDay = FMath::RoundToInt(FMath::Fmod(At, 24.0));
			Out.Add({ At, HourOfDay == 3 || HourOfDay == 15 });
		}
		return Out;
	}
}
