// Salt Horizon — an item lying in the world: E picks it up into the inventory.
// Spawned by dropping from the inventory or placed in levels (coconuts under palms, sticks...).
// Floats on the sea when simulating physics.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Interaction/SHInteractable.h"
#include "SHPickupActor.generated.h"

class UStaticMeshComponent;
class UStaticMesh;
class USHBuoyancyComponent;
class USHItemVisuals;

UCLASS(Blueprintable)
class SALTHORIZON_API ASHPickupActor : public AActor, public ISHInteractable
{
	GENERATED_BODY()

public:
	ASHPickupActor();

	/** Item row name in DT_Items, e.g. coconut. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, ReplicatedUsing = OnRep_Item, Category = "Pickup")
	FName Item;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Replicated, Category = "Pickup", meta = (ClampMin = "1"))
	int32 Count = 1;

	/** R1: state of what lies here (dropped worn tool, aging fish). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Pickup")
	float Freshness = 1.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Pickup")
	float Durability = 1.f;

	/** Shared item meshes (DA_ItemVisuals). Used first; MeshByItem below is the older per-BP map. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Pickup")
	TObjectPtr<USHItemVisuals> Visuals;

	/** Mesh per item; set in the Blueprint (BP_Pickup). Missing items use FallbackMesh. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Pickup")
	TMap<FName, TSoftObjectPtr<UStaticMesh>> MeshByItem;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Pickup")
	TSoftObjectPtr<UStaticMesh> FallbackMesh;

	/** Set what this pickup is (before or after spawning, on the server).*/
	UFUNCTION(BlueprintCallable, Category = "Pickup")
	void SetItem(FName InItem, int32 InCount);

	// ISHInteractable
	virtual FText GetInteractionPrompt_Implementation(AActor* Interactor) const override;
	virtual bool CanInteract_Implementation(AActor* Interactor) const override;
	virtual void Interact_Implementation(AActor* Interactor) override;

	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

protected:
	virtual void OnConstruction(const FTransform& Transform) override;
	virtual void BeginPlay() override;

	UFUNCTION()
	void OnRep_Item();

	void UpdateMesh();

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<UStaticMeshComponent> Mesh;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHBuoyancyComponent> Buoyancy;
};
