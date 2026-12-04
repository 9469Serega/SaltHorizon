// Salt Horizon — how items look: mesh per item and how it sits in the hand.
// One data asset (DA_ItemVisuals) shared by pickups in the world and the item in hand.

#pragma once

#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "SHItemVisuals.generated.h"

class UStaticMesh;

USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHItemVisual
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Item")
	TSoftObjectPtr<UStaticMesh> Mesh;

	/** Offset from the hand socket (HandGrip_R). Models come with the grip near the origin, X forward. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Item")
	FTransform HandOffset;

	/** Hide in hand (raw materials, small things). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Item")
	bool bHideInHand = false;
};

UCLASS(BlueprintType)
class SALTHORIZON_API USHItemVisuals : public UPrimaryDataAsset
{
	GENERATED_BODY()

public:
	/** Keyed by item row name in DT_Items (coconut, knife, spear, raw_fish...). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Item")
	TMap<FName, FSHItemVisual> Items;

	/** Shown for items without a mesh (a small bundle). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Item")
	TSoftObjectPtr<UStaticMesh> FallbackMesh;

	const FSHItemVisual* Find(FName Item) const { return Items.Find(Item); }

	/** Mesh for an item (loaded now), or the fallback. */
	UFUNCTION(BlueprintCallable, Category = "Item")
	UStaticMesh* LoadMesh(FName Item) const;
};
