// Salt Horizon — where the sea surface is.
// The sea is the Water plugin ocean (AWaterBody of type Ocean) when the level has one:
// its actor Z is the mean sea level and its Gerstner waves give the visible surface.
// ASHOceanLevel is the fallback for levels without the plugin ocean (tests, old maps).

#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "GameFramework/Actor.h"
#include "SHWaterSubsystem.generated.h"

class UWaterBodyComponent;

UCLASS()
class SALTHORIZON_API USHWaterSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	/** Mean (flat) sea level (cm) at the given point; NoWaterZ when the level has no sea. Stable: use for rules and placement. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Water")
	float GetWaterSurfaceZ(const FVector& Location) const;

	/** Visible water surface including waves (cm): the Water plugin ocean when present, else a procedural swell. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Water")
	float GetWaveSurfaceZ(const FVector& Location) const;

	/** Procedural swell used only when there is no Water plugin ocean. */
	static float EvaluateWaveOffset(const FVector& Location, float TimeSeconds);

	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Water")
	bool HasSea() const;

	/** True when the sea comes from a Water plugin ocean body (waves are real). */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Water")
	bool HasPluginOcean() const;

	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|Water")
	void SetSeaLevel(float InSeaLevelZ);

	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|Water")
	void ClearSeaLevel();

	/** Returned when there is no water at all: far below any level geometry. */
	static constexpr float NoWaterZ = -1.0e7f;

private:
	/** Finds (and caches) the plugin ocean body; re-searches at most once a second while none is found. */
	UWaterBodyComponent* FindOcean() const;

	float SeaLevelZ = 0.f;
	bool bHasSea = false;

	mutable TWeakObjectPtr<UWaterBodyComponent> CachedOcean;
	mutable double NextOceanSearchTime = -1.0;
};

/**
 * Place one in a level to give it a flat sea when the level has no Water plugin ocean:
 * the actor's Z is the sea surface. With a WaterBodyOcean in the level it is not needed
 * (if present, its Z is ignored in favour of the ocean's own height).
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
