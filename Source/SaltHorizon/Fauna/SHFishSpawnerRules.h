// Salt Horizon — pure limits and placement rules for reef fish schools.

#pragma once

#include "CoreMinimal.h"

namespace FSHFishSpawnerRules
{
	inline constexpr int32 MaxPopulation = 64;
	inline constexpr int32 MaxSpawnPerCheck = 8;
	inline constexpr float MinSchoolRadiusCm = 100.f;
	inline constexpr float MaxSchoolRadiusCm = 20000.f;
	inline constexpr float MaxFishDepthCm = 5000.f;
	inline constexpr float MinCheckIntervalSeconds = 0.25f;
	inline constexpr float MaxCheckIntervalSeconds = 60.f;

	inline bool IsSafeSettings(int32 DesiredPopulation, int32 SpawnBudget, float SchoolRadiusCm,
		float MinDepthCm, float MaxDepthCm, float CheckIntervalSeconds)
	{
		return DesiredPopulation >= 0 && DesiredPopulation <= MaxPopulation
			&& SpawnBudget >= 1 && SpawnBudget <= MaxSpawnPerCheck
			&& FMath::IsFinite(SchoolRadiusCm) && SchoolRadiusCm >= MinSchoolRadiusCm && SchoolRadiusCm <= MaxSchoolRadiusCm
			&& FMath::IsFinite(MinDepthCm) && MinDepthCm >= 0.f
			&& FMath::IsFinite(MaxDepthCm) && MaxDepthCm > MinDepthCm && MaxDepthCm <= MaxFishDepthCm
			&& FMath::IsFinite(CheckIntervalSeconds)
			&& CheckIntervalSeconds >= MinCheckIntervalSeconds && CheckIntervalSeconds <= MaxCheckIntervalSeconds;
	}

	inline int32 GetSpawnCount(int32 CurrentPopulation, int32 DesiredPopulation, int32 SpawnBudget)
	{
		const int32 SafeCurrentPopulation = FMath::Clamp(CurrentPopulation, 0, MaxPopulation);
		const int32 SafeDesiredPopulation = FMath::Clamp(DesiredPopulation, 0, MaxPopulation);
		const int32 MissingFish = FMath::Max(SafeDesiredPopulation - SafeCurrentPopulation, 0);
		const int32 SafeBudget = FMath::Clamp(SpawnBudget, 0, MaxSpawnPerCheck);
		return FMath::Min(MissingFish, SafeBudget);
	}

	inline FVector MakeSpawnLocation(const FVector& Center, const FVector2D& Offset, float SurfaceZ, float DepthCm)
	{
		return FVector(Center.X + Offset.X, Center.Y + Offset.Y, SurfaceZ - DepthCm);
	}
}
