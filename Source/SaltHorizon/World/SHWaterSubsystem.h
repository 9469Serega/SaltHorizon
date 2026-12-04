// Salt Horizon — where the sea surface is.
// U0: a flat sea at the height of the ASHOceanLevel actor placed in the level.
// Later (T12, buoyancy) the query can follow the waves of the Water plugin ocean.

#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "GameFramework/Actor.h"
#include "SHWaterSubsystem.generated.h"

UCLASS()
class SALTHORIZON_API USHWaterSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	/** Height of the water surface (cm) above the given point; NoWaterZ when the level has no sea. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Water")
	float GetWaterSurfaceZ(const FVector& Location) const;

	/** Procedural wave height for floating bodies; gameplay swim level stays flat. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Water")
	float GetWaveSurfaceZ(const FVector& Location) const;

	static float EvaluateWaveOffset(const FVector& Location, float TimeSeconds);

	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Water")
	bool HasSea() const { return bHasSea; }

	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|Water")
	void SetSeaLevel(float InSeaLevelZ);

	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|Water")
	void ClearSeaLevel();

	/** Returned when there is no water at all: far below any level geometry. */
	static constexpr float NoWaterZ = -1.0e7f;

private:
	float SeaLevelZ = 0.f;
	bool bHasSea = false;
};

/**
 * Place one in a level to give it a sea: the actor's Z is the sea surface.
 * Characters swim and dive below it. Exists on server and clients (level actor).
 */
UCLASS(Blueprintable)
class SALTHORIZON_API ASHOceanLevel : public AActor
{
	GENERATED_BODY()

public:
	ASHOceanLevel();

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
};
