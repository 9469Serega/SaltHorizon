// Salt Horizon — versioned save records for persistent player and world state.

#pragma once

#include "CoreMinimal.h"
#include "Building/SHRaft.h"
#include "GameFramework/SaveGame.h"
#include "Inventory/SHInventoryComponent.h"
#include "Survival/SHSurvivalComponent.h"
#include "UObject/SoftObjectPath.h"
#include "World/SHStorySubsystem.h"
#include "SHSaveGame.generated.h"

USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHSavedPlayerRecord
{
	GENERATED_BODY()

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FString PlayerName;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FSHVitals Vitals;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	TArray<FSHItemStack> InventorySlots;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	int32 SelectedSlot = 0;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	bool bHasResearchData = false;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	TArray<FName> UnlockedResearch;

	/** Single player (R0): where the player stood and looked. Old saves have no transform: spawn point is used. */
	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	bool bHasTransform = false;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FVector Location = FVector::ZeroVector;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FRotator ViewRotation = FRotator::ZeroRotator;

	/** R2: bottle notes read so far. */
	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	int32 NotesRead = 0;
};

USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHSavedRaftRecord
{
	GENERATED_BODY()

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FSoftClassPath RaftClass;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FTransform Transform = FTransform::Identity;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FVector Drift = FVector(20.f, 8.f, 0.f);

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	float DeckAboveWater = 18.f;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	TArray<FSHRaftPiece> Pieces;
};

USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHSavedBuildableRecord
{
	GENERATED_BODY()

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FSoftClassPath BuildableClass;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FName Piece;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FTransform Transform = FTransform::Identity;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	float Health = 100.f;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	bool bDoorOpen = false;

	/** R3: what a working station holds, its progress, and how long a signal fire still burns. */
	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	int32 Stored = 0;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	float StationProgress = 0.f;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	float LitSeconds = 0.f;
};

USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHSavedPickupRecord
{
	GENERATED_BODY()

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FSoftClassPath PickupClass;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FName Item;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	int32 Count = 1;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	FTransform Transform = FTransform::Identity;

	/** R1: food freshness and tool wear of the dropped stack. */
	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	float Freshness = 1.f;

	UPROPERTY(SaveGame, EditAnywhere, BlueprintReadWrite, Category = "Save")
	float Durability = 1.f;
};

UCLASS(BlueprintType)
class SALTHORIZON_API USHSaveGame : public USaveGame
{
	GENERATED_BODY()

public:
	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	int32 SaveVersion = 4;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	TArray<FSHSavedPlayerRecord> Players;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	bool bHasRaftData = false;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	TArray<FSHSavedRaftRecord> Rafts;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	bool bHasBuildableData = false;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	TArray<FSHSavedBuildableRecord> Buildables;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	bool bHasPickupData = false;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	TArray<FSHSavedPickupRecord> Pickups;

	/** R2: world clock and weather. */
	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	bool bHasWorldData = false;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	double WorldHours = 9.5;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	int32 WeatherSeed = 1;

	/** R5: the trials, the radio beacon, the ending, opened camps. */
	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	FSHStoryProgress Story;
};
