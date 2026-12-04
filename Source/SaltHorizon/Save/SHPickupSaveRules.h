// Salt Horizon — pure validation rules for saved world pickups.

#pragma once

#include "CoreMinimal.h"

namespace FSHPickupSaveRules
{
	inline constexpr int32 MaxSavedPickups = 4096;
	inline constexpr int32 MaxCountPerPickup = 10000;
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

	inline bool NormalizeCount(int32 SavedCount, int32 MaxStack, int32& OutCount)
	{
		if (SavedCount <= 0)
		{
			OutCount = 0;
			return false;
		}

		const int32 SafeMaxStack = FMath::Clamp(MaxStack, 1, MaxCountPerPickup);
		OutCount = FMath::Clamp(SavedCount, 1, SafeMaxStack);
		return true;
	}

	inline bool IsSafeCount(int32 Count)
	{
		return Count > 0 && Count <= MaxCountPerPickup;
	}

	inline bool IsSafePickupTotal(int32 PickupCount)
	{
		return PickupCount >= 0 && PickupCount <= MaxSavedPickups;
	}
}
