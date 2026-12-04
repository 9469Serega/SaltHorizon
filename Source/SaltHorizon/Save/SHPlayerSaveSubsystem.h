// Salt Horizon — server-authoritative persistence for connected player characters.

#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "SHPlayerSaveSubsystem.generated.h"

class APlayerController;
class UWorld;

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

	/** Server: save every raft actor and its validated build grid into the same slot as player records. */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Salt Horizon|Save")
	bool SaveRafts(APlayerController* AuthorityController, const FString& SlotName);

	/** Server: restore saved raft actors once for the current world. */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Salt Horizon|Save")
	bool LoadRafts(APlayerController* AuthorityController, const FString& SlotName);

	/** Server: save free-standing buildables and their validated piece state to the world slot. */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Salt Horizon|Save")
	bool SaveBuildables(APlayerController* AuthorityController, const FString& SlotName);

	/** Server: restore saved free-standing buildables once for the current world. */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Salt Horizon|Save")
	bool LoadBuildables(APlayerController* AuthorityController, const FString& SlotName);

private:
	TWeakObjectPtr<UWorld> LoadedRaftsWorld;
	TWeakObjectPtr<UWorld> LoadedBuildablesWorld;
};
