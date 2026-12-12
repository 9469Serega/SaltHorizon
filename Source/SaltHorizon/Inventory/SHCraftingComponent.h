// Salt Horizon — server-authoritative crafting queue and player research.

#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "Items/SHItemTypes.h"
#include "TimerManager.h"
#include "SHCraftingComponent.generated.h"

class UDataTable;

USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHCraftQueueEntry
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "Crafting")
	FName Recipe;

	UPROPERTY(BlueprintReadOnly, Category = "Crafting")
	FName Output;

	UPROPERTY(BlueprintReadOnly, Category = "Crafting")
	int32 BatchCount = 1;

	UPROPERTY(BlueprintReadOnly, Category = "Crafting")
	int32 OutputCount = 1;

	UPROPERTY(BlueprintReadOnly, Category = "Crafting")
	FName ReturnsItem;

	UPROPERTY(BlueprintReadOnly, Category = "Crafting")
	TMap<FName, int32> RefundCost;

	UPROPERTY(BlueprintReadOnly, Category = "Crafting")
	float SecondsPerBatch = 0.f;

	/** Server world time when the active queue entry finishes; zero while waiting. */
	UPROPERTY(BlueprintReadOnly, Category = "Crafting")
	double FinishServerTime = 0.0;
};

DECLARE_DYNAMIC_MULTICAST_DELEGATE(FSHOnCraftQueueChanged);
DECLARE_DYNAMIC_MULTICAST_DELEGATE(FSHOnResearchChanged);

UCLASS(ClassGroup = (SaltHorizon), meta = (BlueprintSpawnableComponent))
class SALTHORIZON_API USHCraftingComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	USHCraftingComponent();

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crafting")
	TObjectPtr<UDataTable> RecipeTable;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Research")
	TObjectPtr<UDataTable> ResearchTable;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crafting", meta = (ClampMin = "1"))
	int32 MaxQueueEntries = 5;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crafting", meta = (ClampMin = "1"))
	float StationRangeCm = 350.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Research")
	FName ResearchStation = FName(TEXT("research_table"));

	UPROPERTY(BlueprintAssignable, Category = "Crafting")
	FSHOnCraftQueueChanged OnCraftQueueChanged;

	UPROPERTY(BlueprintAssignable, Category = "Research")
	FSHOnResearchChanged OnResearchChanged;

	UFUNCTION(BlueprintPure, Category = "Crafting")
	TArray<FSHCraftQueueEntry> GetCraftQueue() const { return Queue; }

	UFUNCTION(BlueprintPure, Category = "Crafting")
	TArray<FName> GetRecipeNames() const;

	UFUNCTION(BlueprintPure, Category = "Crafting")
	float GetRemainingCraftTime(int32 QueueIndex) const;

	UFUNCTION(BlueprintCallable, Category = "Crafting")
	bool GetRecipeData(FName Recipe, FSHRecipeRow& OutRow) const;

	/** Queues a recipe request; the server checks tools, materials, research, station, and capacity. */
	UFUNCTION(BlueprintCallable, Category = "Crafting")
	bool QueueCraft(FName Recipe, int32 BatchCount = 1);

	UFUNCTION(BlueprintCallable, Category = "Crafting")
	bool CancelCraft(int32 QueueIndex);

	/** R1: what it costs to repair Item: half of the recipe that makes it (rounded up). False if nothing makes it. */
	bool GetRepairCost(FName Item, TMap<FName, int32>& OutCost) const;

	/** R1: repair a worn or broken tool in the owner's inventory slot, paying GetRepairCost. */
	UFUNCTION(BlueprintCallable, Category = "Crafting")
	bool RepairSlot(int32 SlotIndex);

	/** R1, pure: half of a recipe cost, rounded up, at least 1 of each. */
	static TMap<FName, int32> HalfCost(const TMap<FName, int32>& Cost);

	UFUNCTION(BlueprintPure, Category = "Research")
	TArray<FName> GetResearchNames() const;

	UFUNCTION(BlueprintPure, Category = "Research")
	bool IsResearchUnlocked(FName Research) const;

	/** Returns the research state for the owning player's save record. */
	TArray<FName> GetUnlockedResearch() const { return UnlockedResearch; }

	/** Server: restore validated research names from a player save record. */
	bool RestoreUnlockedResearchFromSave(const TArray<FName>& SavedResearch);

	UFUNCTION(BlueprintCallable, Category = "Research")
	bool GetResearchData(FName Research, FSHResearchRow& OutRow) const;

	/** Studies the required items at ResearchStation. */
	UFUNCTION(BlueprintCallable, Category = "Research")
	bool UnlockResearch(FName Research);

	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

protected:
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	UFUNCTION(Server, Reliable)
	void ServerQueueCraft(FName Recipe, int32 BatchCount);

	UFUNCTION(Server, Reliable)
	void ServerCancelCraft(int32 QueueIndex);

	UFUNCTION(Server, Reliable)
	void ServerUnlockResearch(FName Research);

	UFUNCTION()
	void OnRep_Queue();

	UFUNCTION()
	void OnRep_UnlockedResearch();

private:
	const FSHRecipeRow* FindRecipe(FName Recipe) const;
	const FSHResearchRow* FindResearch(FName Research) const;
	bool IsAtStation(FName Station) const;
	void StartNextCraft();
	void FinishCurrentCraft();
	void RefundItems(const TMap<FName, int32>& Cost);
	void NotifyQueueChanged();
	void NotifyResearchChanged();
	void ForceOwnerNetUpdate() const;

	UPROPERTY(ReplicatedUsing = OnRep_Queue, VisibleInstanceOnly, Category = "Crafting")
	TArray<FSHCraftQueueEntry> Queue;

	UPROPERTY(ReplicatedUsing = OnRep_UnlockedResearch, VisibleInstanceOnly, Category = "Research")
	TArray<FName> UnlockedResearch;

	FTimerHandle CraftTimer;
};
