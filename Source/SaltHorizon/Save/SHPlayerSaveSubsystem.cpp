// Salt Horizon — server-authoritative player save and load.

#include "Save/SHPlayerSaveSubsystem.h"

#include "GameFramework/PlayerController.h"
#include "GameFramework/PlayerState.h"
#include "Inventory/SHInventoryComponent.h"
#include "Items/SHItemTypes.h"
#include "Kismet/GameplayStatics.h"
#include "Player/SHCharacter.h"
#include "Save/SHSaveGame.h"
#include "Save/SHSaveRules.h"
#include "Survival/SHSurvivalComponent.h"

namespace
{
	constexpr int32 CurrentSaveVersion = 1;

	bool IsAuthorityController(const APlayerController* PlayerController)
	{
		return PlayerController && PlayerController->HasAuthority();
	}

	bool CapturePlayerRecord(APlayerController* PlayerController, FSHSavedPlayerRecord& OutRecord)
	{
		if (!IsAuthorityController(PlayerController))
		{
			return false;
		}

		APlayerState* PlayerState = PlayerController->GetPlayerState<APlayerState>();
		ASHCharacter* Character = Cast<ASHCharacter>(PlayerController->GetPawn());
		if (!PlayerState || !Character)
		{
			return false;
		}

		USHSurvivalComponent* SurvivalComponent = Character->GetSurvival();
		USHInventoryComponent* InventoryComponent = Character->GetInventory();
		if (!SurvivalComponent || !InventoryComponent)
		{
			return false;
		}

		OutRecord.PlayerName = PlayerState->GetPlayerName();
		OutRecord.Vitals = SurvivalComponent->GetVitals();
		OutRecord.InventorySlots = InventoryComponent->GetSlots();
		OutRecord.SelectedSlot = InventoryComponent->GetSelectedSlot();
		OutRecord = FSHSaveRules::NormalizeRecord(OutRecord, InventoryComponent->SlotCount, InventoryComponent->HotbarSize);
		return !OutRecord.PlayerName.IsEmpty();
	}

	USHSaveGame* LoadOrCreateSave(const FString& SafeSlotName)
	{
		if (UGameplayStatics::DoesSaveGameExist(SafeSlotName, 0))
		{
			USHSaveGame* ExistingSave = Cast<USHSaveGame>(UGameplayStatics::LoadGameFromSlot(SafeSlotName, 0));
			if (!ExistingSave || ExistingSave->SaveVersion > CurrentSaveVersion)
			{
				return nullptr;
			}
			return ExistingSave;
		}

		return Cast<USHSaveGame>(UGameplayStatics::CreateSaveGameObject(USHSaveGame::StaticClass()));
	}
}

bool USHPlayerSaveSubsystem::SavePlayers(APlayerController* AuthorityController, const FString& SlotName)
{
	if (!IsAuthorityController(AuthorityController))
	{
		return false;
	}

	const FString SafeSlotName = FSHSaveRules::SanitizeSlotName(SlotName);
	USHSaveGame* SaveData = LoadOrCreateSave(SafeSlotName);
	if (!SaveData)
	{
		return false;
	}

	TArray<AActor*> PlayerActors;
	UGameplayStatics::GetAllActorsOfClass(AuthorityController, APlayerController::StaticClass(), PlayerActors);

	int32 CapturedPlayers = 0;
	for (AActor* PlayerActor : PlayerActors)
	{
		APlayerController* PlayerController = Cast<APlayerController>(PlayerActor);
		FSHSavedPlayerRecord Record;
		if (!CapturePlayerRecord(PlayerController, Record))
		{
			continue;
		}

		const int32 ExistingIndex = FSHSaveRules::FindPlayerIndex(SaveData->Players, Record.PlayerName);
		if (ExistingIndex == INDEX_NONE)
		{
			SaveData->Players.Add(Record);
		}
		else
		{
			SaveData->Players[ExistingIndex] = Record;
		}
		++CapturedPlayers;
	}

	if (CapturedPlayers == 0)
	{
		return false;
	}

	SaveData->SaveVersion = CurrentSaveVersion;
	return UGameplayStatics::SaveGameToSlot(SaveData, SafeSlotName, 0);
}

bool USHPlayerSaveSubsystem::LoadPlayer(APlayerController* AuthorityController, const FString& SlotName)
{
	if (!IsAuthorityController(AuthorityController))
	{
		return false;
	}

	FSHSavedPlayerRecord CurrentRecord;
	if (!CapturePlayerRecord(AuthorityController, CurrentRecord))
	{
		return false;
	}

	const FString SafeSlotName = FSHSaveRules::SanitizeSlotName(SlotName);
	if (!UGameplayStatics::DoesSaveGameExist(SafeSlotName, 0))
	{
		return false;
	}

	USHSaveGame* SaveData = Cast<USHSaveGame>(UGameplayStatics::LoadGameFromSlot(SafeSlotName, 0));
	if (!SaveData || SaveData->SaveVersion > CurrentSaveVersion)
	{
		return false;
	}

	const int32 SavedIndex = FSHSaveRules::FindPlayerIndex(SaveData->Players, CurrentRecord.PlayerName);
	if (!SaveData->Players.IsValidIndex(SavedIndex))
	{
		return false;
	}

	ASHCharacter* Character = Cast<ASHCharacter>(AuthorityController->GetPawn());
	USHSurvivalComponent* SurvivalComponent = Character ? Character->GetSurvival() : nullptr;
	USHInventoryComponent* InventoryComponent = Character ? Character->GetInventory() : nullptr;
	if (!SurvivalComponent || !InventoryComponent)
	{
		return false;
	}

	FSHSavedPlayerRecord Record = FSHSaveRules::NormalizeRecord(
		SaveData->Players[SavedIndex], InventoryComponent->SlotCount, InventoryComponent->HotbarSize);

	if (InventoryComponent->ItemTable)
	{
		for (FSHItemStack& Stack : Record.InventorySlots)
		{
			FSHItemRow ItemRow;
			if (!Stack.IsEmpty() && !InventoryComponent->GetItemData(Stack.Item, ItemRow))
			{
				Stack.Reset();
			}
			else if (!Stack.IsEmpty())
			{
				Stack.Count = FMath::Min(Stack.Count, InventoryComponent->GetMaxStack(Stack.Item));
			}
		}
	}

	SurvivalComponent->SetVitals(Record.Vitals);
	InventoryComponent->SetSlots(Record.InventorySlots);
	InventoryComponent->SelectHotbarSlot(Record.SelectedSlot);

	if (SaveData->SaveVersion < CurrentSaveVersion)
	{
		SaveData->Players[SavedIndex] = Record;
		SaveData->SaveVersion = CurrentSaveVersion;
		UGameplayStatics::SaveGameToSlot(SaveData, SafeSlotName, 0);
	}
	return true;
}
