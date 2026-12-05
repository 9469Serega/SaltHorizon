// Salt Horizon — server timer that keeps a bounded school of reef fish near a level marker.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "TimerManager.h"
#include "SHFishSchoolSpawner.generated.h"

class ASHFishActor;

UCLASS(Blueprintable)
class SALTHORIZON_API ASHFishSchoolSpawner : public AActor
{
	GENERATED_BODY()

public:
	ASHFishSchoolSpawner();

	/** Blueprint fish classes used for this reef school. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fish School")
	TArray<TSubclassOf<ASHFishActor>> FishClasses;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fish School", meta = (ClampMin = "0", ClampMax = "64"))
	int32 DesiredPopulation = 18;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fish School", meta = (ClampMin = "100", ClampMax = "20000"))
	float SchoolRadiusCm = 1500.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fish School", meta = (ClampMin = "0", ClampMax = "5000"))
	float MinDepthCm = 60.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fish School", meta = (ClampMin = "1", ClampMax = "5000"))
	float MaxDepthCm = 400.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fish School", meta = (ClampMin = "0.25", ClampMax = "60"))
	float PopulationCheckIntervalSeconds = 2.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fish School", meta = (ClampMin = "1", ClampMax = "8"))
	int32 SpawnBudgetPerCheck = 3;

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

private:
	void MaintainPopulation();
	void DestroyOwnedFish();

	TArray<TSubclassOf<ASHFishActor>> ValidFishClasses;
	FTimerHandle PopulationCheckTimer;
};
