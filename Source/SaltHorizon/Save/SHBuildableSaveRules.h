// Salt Horizon — pure validation rules for saved free-standing buildables.

#pragma once

#include "CoreMinimal.h"

namespace FSHBuildableSaveRules
{
	inline constexpr int32 MaxSavedBuildables = 4096;
	inline constexpr float MaxWorldCoordinateCm = 10000000.f;

	inline bool IsSafeTransform(const FTransform& Transform)
	{
		const FVector Location = Transform.GetLocation();
		const FVector Scale = Transform.GetScale3D();
		const FQuat Rotation = Transform.GetRotation();
		const auto IsFiniteVector = [](const FVector& Value)
		{
			return FMath::IsFinite(Value.X) && FMath::IsFinite(Value.Y) && FMath::IsFinite(Value.Z);
		};
		const float RotationSizeSquared = Rotation.SizeSquared();
		if (!IsFiniteVector(Location) || !IsFiniteVector(Scale)
			|| !FMath::IsFinite(Rotation.X) || !FMath::IsFinite(Rotation.Y)
			|| !FMath::IsFinite(Rotation.Z) || !FMath::IsFinite(Rotation.W)
			|| !FMath::IsFinite(RotationSizeSquared))
		{
			return false;
		}

		return FMath::Abs(Location.X) <= MaxWorldCoordinateCm
			&& FMath::Abs(Location.Y) <= MaxWorldCoordinateCm
			&& FMath::Abs(Location.Z) <= MaxWorldCoordinateCm
			&& FMath::IsNearlyEqual(RotationSizeSquared, 1.f, 0.01f)
			&& FMath::Abs(Scale.X) >= 0.1f && FMath::Abs(Scale.X) <= 10.f
			&& FMath::Abs(Scale.Y) >= 0.1f && FMath::Abs(Scale.Y) <= 10.f
			&& FMath::Abs(Scale.Z) >= 0.1f && FMath::Abs(Scale.Z) <= 10.f;
	}

	inline bool NormalizeHealth(float SavedHealth, float MaxHealth, float& OutHealth)
	{
		const float SafeMaxHealth = FMath::IsFinite(MaxHealth) ? FMath::Max(MaxHealth, 1.f) : 100.f;
		if (!FMath::IsFinite(SavedHealth) || SavedHealth <= 0.f)
		{
			OutHealth = 0.f;
			return false;
		}

		OutHealth = FMath::Clamp(SavedHealth, 0.f, SafeMaxHealth);
		return OutHealth > 0.f;
	}

	inline bool NormalizeDoorState(bool bSavedDoorOpen, bool bSupportsDoor)
	{
		return bSavedDoorOpen && bSupportsDoor;
	}

	inline bool IsSafeCount(int32 Count)
	{
		return Count >= 0 && Count <= MaxSavedBuildables;
	}
}
