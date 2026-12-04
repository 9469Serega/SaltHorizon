// Salt Horizon — server-authoritative persistence for connected player characters.

#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "SHPlayerSaveSubsystem.generated.h"

class APlayerController;

UCLASS(BlueprintType)
class SALTHORIZON_API USHPlayerSaveSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	/** Server: save vitals, inventory and selected hotbar slot for every connected player. */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Salt Horizon|Save")
	bool SavePlayers(APlayerController* AuthorityController, const FString& SlotName);

	/** Server: restore one player's saved state by PlayerState name after possession. */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Salt Horizon|Save")
	bool LoadPlayer(APlayerController* AuthorityController, const FString& SlotName);
};
