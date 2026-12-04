// Salt Horizon — pure validation and migration rules for player save data.

#pragma once

#include "CoreMinimal.h"
#include "Save/SHSaveGame.h"

namespace FSHSaveRules
{
	inline float ClampFinite(float Value, float DefaultValue = 100.f)
	{
		return FMath::IsFinite(Value) ? FMath::Clamp(Value, 0.f, 100.f) : DefaultValue;
	}

	inline FString SanitizeSlotName(const FString& SlotName)
	{
		const FString Trimmed = SlotName.TrimStartAndEnd();
		FString SafeName;
		SafeName.Reserve(32);

		for (const TCHAR Character : Trimmed)
		{
			if (SafeName.Len() >= 32)
			{
				break;
			}

			const bool bAsciiLetter = (Character >= TEXT('A') && Character <= TEXT('Z'))
				|| (Character >= TEXT('a') && Character <= TEXT('z'));
			const bool bAsciiDigit = Character >= TEXT('0') && Character <= TEXT('9');
			if (bAsciiLetter || bAsciiDigit || Character == TEXT('_') || Character == TEXT('-'))
			{
				SafeName.AppendChar(Character);
			}
		}

		return SafeName.IsEmpty() ? TEXT("world1") : SafeName;
	}

	inline int32 FindPlayerIndex(const TArray<FSHSavedPlayerRecord>& Players, const FString& PlayerName)
	{
		FString NormalizedName = PlayerName;
		NormalizedName.TrimStartAndEndInline();
		if (NormalizedName.IsEmpty())
		{
			return INDEX_NONE;
		}

		for (int32 Index = 0; Index < Players.Num(); ++Index)
		{
			FString SavedName = Players[Index].PlayerName;
			SavedName.TrimStartAndEndInline();
			if (SavedName.Equals(NormalizedName, ESearchCase::IgnoreCase))
			{
				return Index;
			}
		}
		return INDEX_NONE;
	}

	inline FSHSavedPlayerRecord NormalizeRecord(FSHSavedPlayerRecord Record, int32 SlotCount = 36, int32 HotbarSize = 9)
	{
		Record.PlayerName.TrimStartAndEndInline();
		Record.Vitals.Health = ClampFinite(Record.Vitals.Health);
		Record.Vitals.Food = ClampFinite(Record.Vitals.Food);
		Record.Vitals.Water = ClampFinite(Record.Vitals.Water);
		Record.Vitals.Oxygen = ClampFinite(Record.Vitals.Oxygen);
		Record.Vitals.Energy = ClampFinite(Record.Vitals.Energy);
		Record.Vitals.PoisonSeconds = FMath::IsFinite(Record.Vitals.PoisonSeconds)
			? FMath::Max(Record.Vitals.PoisonSeconds, 0.f)
			: 0.f;

		Record.InventorySlots.SetNum(FMath::Max(SlotCount, 0));
		for (FSHItemStack& Stack : Record.InventorySlots)
		{
			if (Stack.IsEmpty())
			{
				Stack.Reset();
			}
		}

		const int32 SafeHotbarSize = FMath::Clamp(HotbarSize, 1, FMath::Max(SlotCount, 1));
		Record.SelectedSlot = FMath::Clamp(Record.SelectedSlot, 0, SafeHotbarSize - 1);
		return Record;
	}
}
