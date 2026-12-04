// Salt Horizon — keeps the sea around every player stocked with drifting debris.
// Place one per level (server only does the work). Weights from DT_Debris.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "SHDebrisSpawner.generated.h"

class UDataTable;
class USHItemVisuals;
class ASHDebrisActor;

UCLASS(Blueprintable)
class SALTHORIZON_API ASHDebrisSpawner : public AActor
{
	GENERATED_BODY()

public:
	ASHDebrisSpawner();

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	TObjectPtr<UDataTable> DebrisTable;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	TObjectPtr<USHItemVisuals> Visuals;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	TSubclassOf<ASHDebrisActor> DebrisClass;

	/** Pieces kept around each player. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	int32 PerPlayer = 24;

	/** Spawn ring around a player, cm (out of sight, mostly upstream). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	float SpawnMinRadius = 4000.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	float SpawnMaxRadius = 9000.f;

	/** Removed when farther than this from every player. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	float DespawnRadius = 12000.f;

	/** Sea current, cm/s. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	FVector Current = FVector(45.f, 18.f, 0.f);

	/** No debris closer than this to an island (actors tagged "Island" use their bounds). Simple: min distance to this spawner's location. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	float IslandClearRadius = 0.f;

	/** Pure: index of a weight list for Roll in [0,1) (unit-tested). -1 if all weights are 0. */
	static int32 PickWeighted(const TArray<int32>& Weights, float Roll);

	virtual void Tick(float DeltaSeconds) override;

protected:
	virtual void BeginPlay() override;

	void Maintain();
	FName PickType() const;

	TArray<FName> Types;
	TArray<int32> Weights;
	TArray<TWeakObjectPtr<ASHDebrisActor>> Spawned;
	float NextCheck = 0.f;
};
