// Salt Horizon — versioned save records for persistent player state.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/SaveGame.h"
#include "Inventory/SHInventoryComponent.h"
#include "Survival/SHSurvivalComponent.h"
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
};

UCLASS(BlueprintType)
class SALTHORIZON_API USHSaveGame : public USaveGame
{
	GENERATED_BODY()

public:
	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	int32 SaveVersion = 1;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Save")
	TArray<FSHSavedPlayerRecord> Players;
};
