// Salt Horizon — R4: how a shark notices a swimmer and how long it circles before it bites. Pure rules, unit-tested.
//   Blood in the water (a bleeding swimmer) and splashing carry far; a storm stirs sharks up.
//   A shark circles a new target first (about 9 s, 3 s if it smells blood) — time to get out of the water.
//   A shark that was struck bites at once; a badly hurt one flees.

#pragma once

#include "CoreMinimal.h"

namespace SHSharkRules
{
	inline constexpr float BloodSenseScale = 1.8f;
	inline constexpr float SplashSenseScale = 1.25f;
	inline constexpr float SplashSpeed = 250.f;      // cm/s at the surface counts as splashing
	inline constexpr float CircleRadius = 550.f;
	inline constexpr float CircleAheadDegrees = 50.f;

	inline float SenseRadius(float Base, bool bBleeding, float Storm, bool bSplashing)
	{
		float Radius = FMath::Max(0.f, Base);
		if (bBleeding)
		{
			Radius *= BloodSenseScale;
		}
		if (bSplashing)
		{
			Radius *= SplashSenseScale;
		}
		return Radius * (1.f + 0.3f * FMath::Clamp(Storm, 0.f, 1.f));
	}

	inline float CircleSeconds(bool bBleeding, bool bProvoked)
	{
		return bProvoked ? 0.f : (bBleeding ? 3.f : 9.f);
	}

	/** The next point on a circle around Target, CircleAheadDegrees ahead of where the shark is now. Sign: +1 / -1. */
	inline FVector OrbitPoint(const FVector& Shark, const FVector& Target, float Radius, float Sign)
	{
		FVector Offset = Shark - Target;
		Offset.Z = 0.f;
		if (Offset.IsNearlyZero())
		{
			Offset = FVector(1.f, 0.f, 0.f);
		}
		Offset = Offset.GetSafeNormal() * Radius;
		Offset = Offset.RotateAngleAxis(CircleAheadDegrees * (Sign < 0.f ? -1.f : 1.f), FVector::UpVector);
		return FVector(Target.X + Offset.X, Target.Y + Offset.Y, Target.Z - 60.f);
	}

	/** A hit this hard, or a shark this low on health, makes it flee instead of fighting. */
	inline bool ShouldFlee(float Damage, float HealthAfter, float MaxHealth)
	{
		return HealthAfter > 0.f && (Damage >= 60.f || HealthAfter < 0.35f * FMath::Max(1.f, MaxHealth));
	}
}
