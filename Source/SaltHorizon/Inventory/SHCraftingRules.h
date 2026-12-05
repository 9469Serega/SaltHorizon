// Salt Horizon — pure validation and cost helpers for crafting and research.

#pragma once

#include "CoreMinimal.h"

namespace SHCraftingRules
{
	constexpr int32 MaxBatchCount = 10;
	constexpr int32 MaxUnlockedResearchCount = 128;

	inline bool IsUnsetName(FName Name)
	{
		static const FName TextNone(TEXT("None"));
		return Name.IsNone() || Name == TextNone;
	}

	inline bool ScaleCost(const TMap<FName, int32>& BaseCost, int32 BatchCount, TMap<FName, int32>& OutCost)
	{
		OutCost.Reset();
		if (BatchCount < 1 || BatchCount > MaxBatchCount)
		{
			return false;
		}

		for (const TPair<FName, int32>& Ingredient : BaseCost)
		{
			if (IsUnsetName(Ingredient.Key) || Ingredient.Value <= 0 || Ingredient.Value > MAX_int32 / BatchCount)
			{
				OutCost.Reset();
				return false;
			}
			OutCost.Add(Ingredient.Key, Ingredient.Value * BatchCount);
		}
		return true;
	}

	inline TMap<FName, int32> ResearchCost(const TArray<FName>& NeedsItems)
	{
		TMap<FName, int32> Cost;
		for (const FName Item : NeedsItems)
		{
			if (!IsUnsetName(Item))
			{
				Cost.FindOrAdd(Item) += 1;
			}
		}
		return Cost;
	}

	inline bool IsSafeResearchCount(int32 Count)
	{
		return Count >= 0 && Count <= MaxUnlockedResearchCount;
	}

	inline TArray<FName> NormalizeResearchNames(const TArray<FName>& SavedNames, const TArray<FName>& KnownNames)
	{
		TArray<FName> SafeNames;
		if (!IsSafeResearchCount(SavedNames.Num()))
		{
			return SafeNames;
		}

		SafeNames.Reserve(SavedNames.Num());
		for (const FName SavedName : SavedNames)
		{
			if (IsUnsetName(SavedName) || !KnownNames.Contains(SavedName) || SafeNames.Contains(SavedName))
			{
				continue;
			}
			SafeNames.Add(SavedName);
		}
		return SafeNames;
	}

	inline float CraftDuration(float SecondsPerBatch, int32 BatchCount)
	{
		if (!FMath::IsFinite(SecondsPerBatch) || SecondsPerBatch < 0.f || BatchCount < 1 || BatchCount > MaxBatchCount)
		{
			return 0.f;
		}
		const float Duration = SecondsPerBatch * BatchCount;
		return FMath::IsFinite(Duration) ? FMath::Max(0.05f, Duration) : 0.f;
	}
}
