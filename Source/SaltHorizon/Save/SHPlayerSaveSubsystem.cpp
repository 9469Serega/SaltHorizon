// Salt Horizon — server-authoritative player save and load.

#include "Save/SHPlayerSaveSubsystem.h"

#include "Building/SHBuildComponent.h"
#include "Building/SHBuildable.h"
#include "World/SHStorySubsystem.h"
#include "Building/SHRaft.h"
#include "Engine/DataTable.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/PlayerState.h"
#include "Interaction/SHPickupActor.h"
#include "Inventory/SHCraftingComponent.h"
#include "Inventory/SHCraftingRules.h"
#include "Inventory/SHInventoryComponent.h"
#include "Items/SHItemTypes.h"
#include "Kismet/GameplayStatics.h"
#include "Player/SHCharacter.h"
#include "Save/SHSaveGame.h"
#include "Save/SHBuildableSaveRules.h"
#include "Save/SHPickupSaveRules.h"
#include "Save/SHSaveRules.h"
#include "Save/SHRaftSaveRules.h"
#include "Survival/SHSurvivalComponent.h"
#include "UObject/SoftObjectPath.h"
#include "World/SHWeatherSubsystem.h"

namespace
{
	constexpr int32 CurrentSaveVersion = 4;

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
		OutRecord.bHasTransform = true;
		OutRecord.Location = Character->GetActorLocation();
		OutRecord.ViewRotation = PlayerController->GetControlRotation();
		OutRecord.NotesRead = Character->NotesRead;
		if (USHCraftingComponent* CraftingComponent = Character->FindComponentByClass<USHCraftingComponent>())
		{
			OutRecord.bHasResearchData = CraftingComponent->ResearchTable != nullptr;
			if (OutRecord.bHasResearchData)
			{
				OutRecord.UnlockedResearch = SHCraftingRules::NormalizeResearchNames(
					CraftingComponent->GetUnlockedResearch(), CraftingComponent->GetResearchNames());
			}
		}
		OutRecord = FSHSaveRules::NormalizeRecord(OutRecord, InventoryComponent->SlotCount, InventoryComponent->HotbarSize);
		return !OutRecord.PlayerName.IsEmpty();
	}

	bool CaptureRaftRecord(ASHRaft* Raft, FSHSavedRaftRecord& OutRecord)
	{
		if (!Raft || !Raft->HasAuthority())
		{
			return false;
		}

		const TArray<FSHRaftPiece> Pieces = Raft->GetPieces();
		const FTransform Transform = Raft->GetActorTransform();
		const FSoftClassPath RaftClassPath(Raft->GetClass());
		if (Pieces.IsEmpty() || Pieces.Num() > FSHRaftSaveRules::MaxRaftPieces
			|| !RaftClassPath.IsValid() || !FSHRaftSaveRules::IsSafeTransform(Transform))
		{
			return false;
		}

		OutRecord.RaftClass = RaftClassPath;
		OutRecord.Transform = Transform;
		OutRecord.Drift = FSHRaftSaveRules::NormalizeDrift(Raft->Drift);
		OutRecord.DeckAboveWater = FSHRaftSaveRules::NormalizeDeckAboveWater(Raft->DeckAboveWater);
		OutRecord.Pieces = Pieces;
		return true;
	}

	bool CaptureBuildableRecord(ASHBuildable* Buildable, const USHBuildComponent* BuildComponent, FSHSavedBuildableRecord& OutRecord)
	{
		if (!Buildable || !Buildable->HasAuthority() || !BuildComponent || !BuildComponent->PieceTable)
		{
			return false;
		}

		const FName Piece = Buildable->GetPieceName();
		const FTransform Transform = Buildable->GetActorTransform();
		const FSoftClassPath BuildableClassPath(Buildable->GetClass());
		const FSHBuildPieceRow* Row = BuildComponent->PieceTable->FindRow<FSHBuildPieceRow>(Piece, TEXT("SHBuildableSave"), false);
		const FName FreeFlag(TEXT("free"));
		float SafeHealth = 0.f;
		if (Piece.IsNone() || !BuildableClassPath.IsValid() || !FSHBuildableSaveRules::IsSafeTransform(Transform)
			|| !Row || !Row->Flags.Contains(FreeFlag)
			|| !FSHBuildableSaveRules::NormalizeHealth(Buildable->GetHealth(), Row->MaxHealth, SafeHealth))
		{
			return false;
		}

		OutRecord.BuildableClass = BuildableClassPath;
		OutRecord.Piece = Piece;
		OutRecord.Transform = Transform;
		OutRecord.Health = SafeHealth;
		OutRecord.bDoorOpen = FSHBuildableSaveRules::NormalizeDoorState(
			Buildable->IsDoorOpen(), Row->Flags.Contains(FName(TEXT("door"))));
		OutRecord.Stored = Buildable->GetStored();
		OutRecord.StationProgress = Buildable->GetStationProgress();
		OutRecord.LitSeconds = Buildable->GetLitSeconds();
		return true;
	}

	bool CapturePickupRecord(ASHPickupActor* Pickup, const USHInventoryComponent* Inventory, FSHSavedPickupRecord& OutRecord)
	{
		if (!Pickup || !Pickup->HasAuthority() || !Inventory || !Inventory->ItemTable || Pickup->Item.IsNone())
		{
			return false;
		}

		const FTransform Transform = Pickup->GetActorTransform();
		const FSoftClassPath PickupClassPath(Pickup->GetClass());
		if (!PickupClassPath.IsValid() || !FSHPickupSaveRules::IsSafeTransform(Transform)
			|| !Inventory->FindItemRow(Pickup->Item))
		{
			return false;
		}

		int32 SafeCount = 0;
		if (!FSHPickupSaveRules::NormalizeCount(Pickup->Count, Inventory->GetMaxStack(Pickup->Item), SafeCount)
			|| !FSHPickupSaveRules::IsSafeCount(SafeCount))
		{
			return false;
		}

		OutRecord.PickupClass = PickupClassPath;
		OutRecord.Item = Pickup->Item;
		OutRecord.Count = SafeCount;
		OutRecord.Transform = Transform;
		OutRecord.Freshness = Pickup->Freshness;
		OutRecord.Durability = Pickup->Durability;
		return true;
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
			const FSHSavedPlayerRecord& ExistingRecord = SaveData->Players[ExistingIndex];
			if (!Record.bHasResearchData && ExistingRecord.bHasResearchData)
			{
				Record.bHasResearchData = true;
				Record.UnlockedResearch = ExistingRecord.UnlockedResearch;
			}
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
	USHCraftingComponent* CraftingComponent = Character ? Character->FindComponentByClass<USHCraftingComponent>() : nullptr;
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
	if (Record.bHasTransform && !Record.Location.ContainsNaN() && Record.Location.Size() < 2.0e6)
	{
		Character->TeleportTo(Record.Location, FRotator(0.f, Record.ViewRotation.Yaw, 0.f), false, true);
		AuthorityController->SetControlRotation(FRotator(FMath::ClampAngle(Record.ViewRotation.Pitch, -80.f, 80.f), Record.ViewRotation.Yaw, 0.f));
	}
	InventoryComponent->SetSlots(Record.InventorySlots);
	InventoryComponent->SelectHotbarSlot(Record.SelectedSlot);
	Character->NotesRead = FMath::Clamp(Record.NotesRead, 0, 10000);
	if (Record.bHasResearchData && CraftingComponent)
	{
		if (!SHCraftingRules::IsSafeResearchCount(Record.UnlockedResearch.Num()))
		{
			Record.bHasResearchData = false;
			Record.UnlockedResearch.Reset();
		}
		else if (CraftingComponent->RestoreUnlockedResearchFromSave(Record.UnlockedResearch))
		{
			Record.UnlockedResearch = CraftingComponent->GetUnlockedResearch();
		}
	}

	if (SaveData->SaveVersion < CurrentSaveVersion)
	{
		SaveData->Players[SavedIndex] = Record;
		SaveData->SaveVersion = CurrentSaveVersion;
		UGameplayStatics::SaveGameToSlot(SaveData, SafeSlotName, 0);
	}
	return true;
}

bool USHPlayerSaveSubsystem::SaveRafts(APlayerController* AuthorityController, const FString& SlotName)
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

	TArray<AActor*> RaftActors;
	UGameplayStatics::GetAllActorsOfClass(AuthorityController, ASHRaft::StaticClass(), RaftActors);

	TArray<FSHSavedRaftRecord> SavedRafts;
	SavedRafts.Reserve(FMath::Min(RaftActors.Num(), 16));
	for (AActor* RaftActor : RaftActors)
	{
		ASHRaft* Raft = Cast<ASHRaft>(RaftActor);
		if (!Raft || Raft->GetPieces().IsEmpty())
		{
			continue;
		}
		if (SavedRafts.Num() >= FSHRaftSaveRules::MaxSavedRafts)
		{
			return false;
		}

		FSHSavedRaftRecord Record;
		if (!CaptureRaftRecord(Raft, Record))
		{
			return false;
		}
		SavedRafts.Add(MoveTemp(Record));
	}

	SaveData->Rafts = MoveTemp(SavedRafts);
	SaveData->bHasRaftData = true;
	SaveData->SaveVersion = CurrentSaveVersion;
	return UGameplayStatics::SaveGameToSlot(SaveData, SafeSlotName, 0);
}

bool USHPlayerSaveSubsystem::LoadRafts(APlayerController* AuthorityController, const FString& SlotName)
{
	if (!IsAuthorityController(AuthorityController))
	{
		return false;
	}

	UWorld* World = AuthorityController->GetWorld();
	if (!World)
	{
		return false;
	}
	if (LoadedRaftsWorld.Get() == World)
	{
		return true;
	}

	const FString SafeSlotName = FSHSaveRules::SanitizeSlotName(SlotName);
	if (!UGameplayStatics::DoesSaveGameExist(SafeSlotName, 0))
	{
		LoadedRaftsWorld = World;
		return false;
	}

	USHSaveGame* SaveData = Cast<USHSaveGame>(UGameplayStatics::LoadGameFromSlot(SafeSlotName, 0));
	if (!SaveData || SaveData->SaveVersion > CurrentSaveVersion)
	{
		return false;
	}
	if (!SaveData->bHasRaftData)
	{
		LoadedRaftsWorld = World;
		return false;
	}
	if (SaveData->Rafts.Num() > FSHRaftSaveRules::MaxSavedRafts)
	{
		return false;
	}

	TArray<AActor*> ExistingActors;
	UGameplayStatics::GetAllActorsOfClass(AuthorityController, ASHRaft::StaticClass(), ExistingActors);
	if (SaveData->Rafts.IsEmpty())
	{
		for (AActor* ExistingActor : ExistingActors)
		{
			if (ASHRaft* ExistingRaft = Cast<ASHRaft>(ExistingActor))
			{
				ExistingRaft->Destroy();
			}
		}
		LoadedRaftsWorld = World;
		return true;
	}

	TArray<ASHRaft*> SpawnedRafts;
	SpawnedRafts.Reserve(SaveData->Rafts.Num());
	bool bRestoreComplete = true;
	for (const FSHSavedRaftRecord& Record : SaveData->Rafts)
	{
		if (!Record.RaftClass.IsValid() || !FSHRaftSaveRules::IsSafeTransform(Record.Transform)
			|| Record.Pieces.IsEmpty() || Record.Pieces.Num() > FSHRaftSaveRules::MaxRaftPieces)
		{
			bRestoreComplete = false;
			break;
		}

		UClass* RaftClass = Record.RaftClass.TryLoadClass<ASHRaft>();
		if (!RaftClass || !RaftClass->IsChildOf(ASHRaft::StaticClass()) || RaftClass->HasAnyClassFlags(CLASS_Abstract))
		{
			bRestoreComplete = false;
			break;
		}

		FActorSpawnParameters SpawnParameters;
		SpawnParameters.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		ASHRaft* NewRaft = World->SpawnActor<ASHRaft>(RaftClass, Record.Transform, SpawnParameters);
		if (!NewRaft)
		{
			bRestoreComplete = false;
			break;
		}

		if (!NewRaft->RestoreSavedState(Record.Pieces, Record.Drift, Record.DeckAboveWater))
		{
			NewRaft->Destroy();
			bRestoreComplete = false;
			break;
		}
		SpawnedRafts.Add(NewRaft);
	}

	if (!bRestoreComplete || SpawnedRafts.Num() != SaveData->Rafts.Num())
	{
		for (ASHRaft* SpawnedRaft : SpawnedRafts)
		{
			if (IsValid(SpawnedRaft))
			{
				SpawnedRaft->Destroy();
			}
		}
		return false;
	}

	for (AActor* ExistingActor : ExistingActors)
	{
		ASHRaft* ExistingRaft = Cast<ASHRaft>(ExistingActor);
		if (ExistingRaft && !SpawnedRafts.Contains(ExistingRaft))
		{
			ExistingRaft->Destroy();
		}
	}

	LoadedRaftsWorld = World;
	return true;
}

bool USHPlayerSaveSubsystem::SaveBuildables(APlayerController* AuthorityController, const FString& SlotName)
{
	if (!IsAuthorityController(AuthorityController))
	{
		return false;
	}

	ASHCharacter* Character = Cast<ASHCharacter>(AuthorityController->GetPawn());
	USHBuildComponent* BuildComponent = Character ? Character->GetBuild() : nullptr;
	if (!BuildComponent || !BuildComponent->PieceTable)
	{
		return false;
	}

	const FString SafeSlotName = FSHSaveRules::SanitizeSlotName(SlotName);
	USHSaveGame* SaveData = LoadOrCreateSave(SafeSlotName);
	if (!SaveData)
	{
		return false;
	}

	TArray<AActor*> BuildableActors;
	UGameplayStatics::GetAllActorsOfClass(AuthorityController, ASHBuildable::StaticClass(), BuildableActors);
	TArray<FSHSavedBuildableRecord> SavedBuildables;
	SavedBuildables.Reserve(FMath::Min(BuildableActors.Num(), 32));
	for (AActor* BuildableActor : BuildableActors)
	{
		ASHBuildable* Buildable = Cast<ASHBuildable>(BuildableActor);
		if (!Buildable || Buildable->GetPieceName().IsNone())
		{
			continue;
		}
		if (SavedBuildables.Num() >= FSHBuildableSaveRules::MaxSavedBuildables)
		{
			return false;
		}

		FSHSavedBuildableRecord Record;
		if (!CaptureBuildableRecord(Buildable, BuildComponent, Record))
		{
			return false;
		}
		SavedBuildables.Add(MoveTemp(Record));
	}

	SaveData->Buildables = MoveTemp(SavedBuildables);
	SaveData->bHasBuildableData = true;
	SaveData->SaveVersion = CurrentSaveVersion;
	return UGameplayStatics::SaveGameToSlot(SaveData, SafeSlotName, 0);
}

bool USHPlayerSaveSubsystem::LoadBuildables(APlayerController* AuthorityController, const FString& SlotName)
{
	if (!IsAuthorityController(AuthorityController))
	{
		return false;
	}

	UWorld* World = AuthorityController->GetWorld();
	if (!World)
	{
		return false;
	}
	if (LoadedBuildablesWorld.Get() == World)
	{
		return true;
	}

	const FString SafeSlotName = FSHSaveRules::SanitizeSlotName(SlotName);
	if (!UGameplayStatics::DoesSaveGameExist(SafeSlotName, 0))
	{
		LoadedBuildablesWorld = World;
		return false;
	}

	USHSaveGame* SaveData = Cast<USHSaveGame>(UGameplayStatics::LoadGameFromSlot(SafeSlotName, 0));
	if (!SaveData || SaveData->SaveVersion > CurrentSaveVersion)
	{
		return false;
	}
	if (!SaveData->bHasBuildableData)
	{
		LoadedBuildablesWorld = World;
		return false;
	}
	if (!FSHBuildableSaveRules::IsSafeCount(SaveData->Buildables.Num()))
	{
		return false;
	}

	TArray<AActor*> ExistingActors;
	UGameplayStatics::GetAllActorsOfClass(AuthorityController, ASHBuildable::StaticClass(), ExistingActors);
	if (SaveData->Buildables.IsEmpty())
	{
		for (AActor* ExistingActor : ExistingActors)
		{
			if (ASHBuildable* ExistingBuildable = Cast<ASHBuildable>(ExistingActor))
			{
				ExistingBuildable->Destroy();
			}
		}
		LoadedBuildablesWorld = World;
		return true;
	}

	ASHCharacter* Character = Cast<ASHCharacter>(AuthorityController->GetPawn());
	USHBuildComponent* BuildComponent = Character ? Character->GetBuild() : nullptr;
	if (!BuildComponent || !BuildComponent->PieceTable)
	{
		return false;
	}

	TArray<ASHBuildable*> SpawnedBuildables;
	SpawnedBuildables.Reserve(SaveData->Buildables.Num());
	bool bRestoreComplete = true;
	for (const FSHSavedBuildableRecord& Record : SaveData->Buildables)
	{
		if (!Record.BuildableClass.IsValid() || Record.Piece.IsNone()
			|| !FSHBuildableSaveRules::IsSafeTransform(Record.Transform))
		{
			bRestoreComplete = false;
			break;
		}

		const FSHBuildPieceRow* Row = BuildComponent->PieceTable->FindRow<FSHBuildPieceRow>(Record.Piece, TEXT("SHBuildableSave"), false);
		const FName FreeFlag(TEXT("free"));
		float SafeHealth = 0.f;
		if (!Row || !Row->Flags.Contains(FreeFlag)
			|| !FSHBuildableSaveRules::NormalizeHealth(Record.Health, Row->MaxHealth, SafeHealth))
		{
			bRestoreComplete = false;
			break;
		}

		UClass* BuildableClass = Record.BuildableClass.TryLoadClass<ASHBuildable>();
		if (!BuildableClass || !BuildableClass->IsChildOf(ASHBuildable::StaticClass())
			|| BuildableClass->HasAnyClassFlags(CLASS_Abstract))
		{
			bRestoreComplete = false;
			break;
		}

		ASHBuildable* NewBuildable = World->SpawnActorDeferred<ASHBuildable>(
			BuildableClass, Record.Transform, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
		if (!NewBuildable)
		{
			bRestoreComplete = false;
			break;
		}

		if (!NewBuildable->RestoreSavedState(Record.Piece, SafeHealth, Record.bDoorOpen,
			BuildComponent->PieceTable, BuildComponent->Visuals))
		{
			NewBuildable->Destroy();
			bRestoreComplete = false;
			break;
		}
		NewBuildable->FinishSpawning(Record.Transform);
		NewBuildable->SetStationState(Record.Stored, Record.StationProgress, Record.LitSeconds);
		SpawnedBuildables.Add(NewBuildable);
	}

	if (!bRestoreComplete || SpawnedBuildables.Num() != SaveData->Buildables.Num())
	{
		for (ASHBuildable* SpawnedBuildable : SpawnedBuildables)
		{
			if (IsValid(SpawnedBuildable))
			{
				SpawnedBuildable->Destroy();
			}
		}
		return false;
	}

	for (AActor* ExistingActor : ExistingActors)
	{
		if (ASHBuildable* ExistingBuildable = Cast<ASHBuildable>(ExistingActor))
		{
			ExistingBuildable->Destroy();
		}
	}

	LoadedBuildablesWorld = World;
	return true;
}

bool USHPlayerSaveSubsystem::SaveWorld(APlayerController* AuthorityController, const FString& SlotName)
{
	UWorld* World = AuthorityController ? AuthorityController->GetWorld() : nullptr;
	const USHWeatherSubsystem* Weather = World ? World->GetSubsystem<USHWeatherSubsystem>() : nullptr;
	if (!IsAuthorityController(AuthorityController) || !Weather)
	{
		return false;
	}
	const FString SafeSlotName = FSHSaveRules::SanitizeSlotName(SlotName);
	USHSaveGame* SaveData = LoadOrCreateSave(SafeSlotName);
	if (!SaveData)
	{
		return false;
	}
	SaveData->bHasWorldData = true;
	SaveData->WorldHours = Weather->GetWorldHours();
	SaveData->WeatherSeed = Weather->GetWeatherSeed();
	if (const USHStorySubsystem* Story = World->GetSubsystem<USHStorySubsystem>())
	{
		SaveData->Story = Story->GetProgress();
	}
	SaveData->SaveVersion = CurrentSaveVersion;
	return UGameplayStatics::SaveGameToSlot(SaveData, SafeSlotName, 0);
}

bool USHPlayerSaveSubsystem::LoadWorld(APlayerController* AuthorityController, const FString& SlotName)
{
	UWorld* World = AuthorityController ? AuthorityController->GetWorld() : nullptr;
	USHWeatherSubsystem* Weather = World ? World->GetSubsystem<USHWeatherSubsystem>() : nullptr;
	const FString SafeSlotName = FSHSaveRules::SanitizeSlotName(SlotName);
	if (!IsAuthorityController(AuthorityController) || !Weather || !UGameplayStatics::DoesSaveGameExist(SafeSlotName, 0))
	{
		return false;
	}
	const USHSaveGame* SaveData = Cast<USHSaveGame>(UGameplayStatics::LoadGameFromSlot(SafeSlotName, 0));
	if (!SaveData || !SaveData->bHasWorldData || !FMath::IsFinite(SaveData->WorldHours))
	{
		return false;
	}
	Weather->SetWeatherSeed(SaveData->WeatherSeed);
	Weather->SetWorldHours(FMath::Clamp(SaveData->WorldHours, 0.0, 24.0 * 10000.0));
	if (USHStorySubsystem* Story = World->GetSubsystem<USHStorySubsystem>())
	{
		Story->SetProgress(SaveData->Story);
	}
	return true;
}

bool USHPlayerSaveSubsystem::SavePickups(APlayerController* AuthorityController, const FString& SlotName)
{
	if (!IsAuthorityController(AuthorityController))
	{
		return false;
	}

	ASHCharacter* Character = Cast<ASHCharacter>(AuthorityController->GetPawn());
	USHInventoryComponent* Inventory = Character ? Character->GetInventory() : nullptr;
	if (!Inventory || !Inventory->ItemTable)
	{
		return false;
	}

	const FString SafeSlotName = FSHSaveRules::SanitizeSlotName(SlotName);
	USHSaveGame* SaveData = LoadOrCreateSave(SafeSlotName);
	if (!SaveData)
	{
		return false;
	}

	TArray<AActor*> PickupActors;
	UGameplayStatics::GetAllActorsOfClass(AuthorityController, ASHPickupActor::StaticClass(), PickupActors);

	TArray<FSHSavedPickupRecord> SavedPickups;
	SavedPickups.Reserve(FMath::Min(PickupActors.Num(), 64));
	for (AActor* PickupActor : PickupActors)
	{
		ASHPickupActor* Pickup = Cast<ASHPickupActor>(PickupActor);
		if (!Pickup || Pickup->Item.IsNone())
		{
			continue;
		}
		if (!FSHPickupSaveRules::IsSafePickupTotal(SavedPickups.Num() + 1))
		{
			return false;
		}

		FSHSavedPickupRecord Record;
		if (!CapturePickupRecord(Pickup, Inventory, Record))
		{
			return false;
		}
		SavedPickups.Add(MoveTemp(Record));
	}

	SaveData->Pickups = MoveTemp(SavedPickups);
	SaveData->bHasPickupData = true;
	SaveData->SaveVersion = CurrentSaveVersion;
	return UGameplayStatics::SaveGameToSlot(SaveData, SafeSlotName, 0);
}

bool USHPlayerSaveSubsystem::LoadPickups(APlayerController* AuthorityController, const FString& SlotName)
{
	if (!IsAuthorityController(AuthorityController))
	{
		return false;
	}

	UWorld* World = AuthorityController->GetWorld();
	if (!World)
	{
		return false;
	}
	if (LoadedPickupsWorld.Get() == World)
	{
		return true;
	}

	const FString SafeSlotName = FSHSaveRules::SanitizeSlotName(SlotName);
	if (!UGameplayStatics::DoesSaveGameExist(SafeSlotName, 0))
	{
		LoadedPickupsWorld = World;
		return false;
	}

	USHSaveGame* SaveData = Cast<USHSaveGame>(UGameplayStatics::LoadGameFromSlot(SafeSlotName, 0));
	if (!SaveData || SaveData->SaveVersion > CurrentSaveVersion)
	{
		return false;
	}
	if (!SaveData->bHasPickupData)
	{
		LoadedPickupsWorld = World;
		return false;
	}
	if (!FSHPickupSaveRules::IsSafePickupTotal(SaveData->Pickups.Num()))
	{
		return false;
	}

	TArray<AActor*> ExistingActors;
	UGameplayStatics::GetAllActorsOfClass(AuthorityController, ASHPickupActor::StaticClass(), ExistingActors);
	if (SaveData->Pickups.IsEmpty())
	{
		for (AActor* ExistingActor : ExistingActors)
		{
			if (ASHPickupActor* ExistingPickup = Cast<ASHPickupActor>(ExistingActor))
			{
				ExistingPickup->Destroy();
			}
		}
		LoadedPickupsWorld = World;
		return true;
	}

	ASHCharacter* Character = Cast<ASHCharacter>(AuthorityController->GetPawn());
	USHInventoryComponent* Inventory = Character ? Character->GetInventory() : nullptr;
	if (!Inventory || !Inventory->ItemTable)
	{
		return false;
	}

	TArray<ASHPickupActor*> SpawnedPickups;
	SpawnedPickups.Reserve(SaveData->Pickups.Num());
	bool bRestoreComplete = true;
	for (const FSHSavedPickupRecord& Record : SaveData->Pickups)
	{
		if (!Record.PickupClass.IsValid() || Record.Item.IsNone() || !Inventory->FindItemRow(Record.Item)
			|| !FSHPickupSaveRules::IsSafeTransform(Record.Transform))
		{
			bRestoreComplete = false;
			break;
		}

		int32 SafeCount = 0;
		if (!FSHPickupSaveRules::NormalizeCount(Record.Count, Inventory->GetMaxStack(Record.Item), SafeCount)
			|| !FSHPickupSaveRules::IsSafeCount(SafeCount))
		{
			bRestoreComplete = false;
			break;
		}

		UClass* PickupClass = Record.PickupClass.TryLoadClass<ASHPickupActor>();
		if (!PickupClass || !PickupClass->IsChildOf(ASHPickupActor::StaticClass())
			|| PickupClass->HasAnyClassFlags(CLASS_Abstract))
		{
			bRestoreComplete = false;
			break;
		}

		ASHPickupActor* NewPickup = World->SpawnActorDeferred<ASHPickupActor>(
			PickupClass, Record.Transform, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
		if (!NewPickup)
		{
			bRestoreComplete = false;
			break;
		}

		NewPickup->SetItem(Record.Item, SafeCount);
		NewPickup->Freshness = FMath::IsFinite(Record.Freshness) ? FMath::Clamp(Record.Freshness, 0.f, 1.f) : 1.f;
		NewPickup->Durability = FMath::IsFinite(Record.Durability) ? FMath::Clamp(Record.Durability, 0.f, 1.f) : 1.f;
		NewPickup->FinishSpawning(Record.Transform);
		if (!IsValid(NewPickup))
		{
			bRestoreComplete = false;
			break;
		}
		SpawnedPickups.Add(NewPickup);
	}

	if (!bRestoreComplete || SpawnedPickups.Num() != SaveData->Pickups.Num())
	{
		for (ASHPickupActor* SpawnedPickup : SpawnedPickups)
		{
			if (IsValid(SpawnedPickup))
			{
				SpawnedPickup->Destroy();
			}
		}
		return false;
	}

	for (AActor* ExistingActor : ExistingActors)
	{
		if (ASHPickupActor* ExistingPickup = Cast<ASHPickupActor>(ExistingActor))
		{
			ExistingPickup->Destroy();
		}
	}

	LoadedPickupsWorld = World;
	return true;
}
