#pragma once

#include "CoreMinimal.h"

namespace SHBuildRules
{
	inline float ApplyDamage(float CurrentHealth, float Damage)
	{
		return FMath::Max(0.f, CurrentHealth - FMath::Max(0.f, Damage));
	}

	inline float InitialHealth(float MaxHealth)
	{
		return FMath::Max(1.f, MaxHealth);
	}

	inline bool CanPlaceFreeWorld(bool bFree, bool bRaftOnly, bool bValidSurface)
	{
		return bFree && !bRaftOnly && bValidSurface;
	}
}