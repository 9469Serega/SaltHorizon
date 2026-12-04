// Salt Horizon — floating debris (planks, barrels, crates, bottles, leaves, scrap).
// Drifts with the current on the sea surface; E (or the hook) collects its loot.
// Server-driven, movement replicates. Type = row in DT_Debris.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Interaction/SHInteractable.h"
#include "Items/SHItemTypes.h"
#include "SHDebrisActor.generated.h"

class UStaticMeshComponent;
class UDataTable;
class USHItemVisuals;
struct FSHItemStack;

UCLASS(Blueprintable)
class SALTHORIZON_API ASHDebrisActor : public AActor, public ISHInteractable
{
	GENERATED_BODY()

public:
	ASHDebrisActor();

	/** Row in DT_Debris (plank, barrel, crate, bottle, leaves, scrap, driftlog). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, ReplicatedUsing = OnRep_DebrisType, Category = "Debris")
	FName DebrisType;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	TObjectPtr<UDataTable> DebrisTable;

	/** Meshes by ModelName of the debris row (same asset type as item visuals). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	TObjectPtr<USHItemVisuals> Visuals;

	/** Drift, cm/s (set by the spawner: the sea current). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Debris")
	FVector Drift = FVector(40.f, 15.f, 0.f);

	/** How deep it sits: 0 = centre on the surface. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Debris")
	float FloatOffset = -4.f;

	UFUNCTION(BlueprintCallable, Category = "Debris")
	void SetDebrisType(FName InType);

	/** Server: give the loot to Collector's inventory (overflow lands as pickups) and disappear. */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Debris")
	void Collect(AActor* Collector);

	/** Server: held by a hook (stops drifting). */
	void SetHooked(bool bInHooked) { bHooked = bInHooked; }
	bool IsHooked() const { return bHooked; }

	/** Pure: roll a loot table with a random stream (unit-tested). */
	static TArray<FSHItemStack> RollLoot(const TArray<FSHLootEntry>& Loot, FRandomStream& Rng);

	// ISHInteractable
	virtual FText GetInteractionPrompt_Implementation(AActor* Interactor) const override;
	virtual bool CanInteract_Implementation(AActor* Interactor) const override;
	virtual void Interact_Implementation(AActor* Interactor) override;

	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

protected:
	virtual void BeginPlay() override;
	virtual void OnConstruction(const FTransform& Transform) override;

	UFUNCTION()
	void OnRep_DebrisType();

	void UpdateMesh();

	UFUNCTION(BlueprintImplementableEvent, Category = "Debris", meta = (DisplayName = "On Collected"))
	void BP_OnCollected(AActor* Collector);

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<UStaticMeshComponent> Mesh;

	float Phase = 0.f;
	bool bHooked = false;
	bool bCollected = false;
};
