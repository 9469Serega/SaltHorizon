// Salt Horizon — tiny pooled particle effect on an instanced mesh: bubbles, blood clouds, wake rings.
// No Niagara assets needed. Instances live in world space; per-instance custom data 0 = fade (1 -> 0),
// which the M_FX_* materials multiply into their opacity. Pure visuals, runs on every machine.

#pragma once

#include "CoreMinimal.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "SHFXPuffs.generated.h"

UCLASS(ClassGroup = (SaltHorizon), meta = (BlueprintSpawnableComponent))
class SALTHORIZON_API USHFXPuffs : public UInstancedStaticMeshComponent
{
	GENERATED_BODY()

public:
	USHFXPuffs();

	/** Pool size (oldest puff is reused when full). */
	UPROPERTY(EditAnywhere, Category = "FX")
	int32 PoolSize = 32;

	/** Upward acceleration (cm/s²): bubbles rise, blood barely, wake rings stay. */
	UPROPERTY(EditAnywhere, Category = "FX")
	float Buoyancy = 0.f;

	/** Velocity damping per second. */
	UPROPERTY(EditAnywhere, Category = "FX")
	float Drag = 1.5f;

	/** Sideways wobble amplitude (cm/s) for bubbles. */
	UPROPERTY(EditAnywhere, Category = "FX")
	float Wobble = 0.f;

	/** Rings lie flat (scale X/Y only grows; Z stays thin). */
	UPROPERTY(EditAnywhere, Category = "FX")
	bool bFlat = false;

	/** Puffs above this world Z are killed (bubbles reaching the surface). Ignored if very large. */
	float KillAboveZ = 1.e9f;

	/** Emit Count puffs around Location (Spread cm), each with a random velocity of length Speed. */
	void Emit(const FVector& Location, int32 Count, float Spread, float Speed, const FVector& BaseVelocity,
		const FVector2D& StartSize, float GrowTo, float Life);

	int32 NumAlive() const;

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

protected:
	virtual void BeginPlay() override;

private:
	struct FPuff
	{
		FVector Location = FVector::ZeroVector;
		FVector Velocity = FVector::ZeroVector;
		float Size = 0.f;
		float GrowTo = 1.f;
		float Age = 0.f;
		float Life = 0.f;
		float Seed = 0.f;
	};
	void EnsurePool();
	TArray<FPuff> Puffs;
	int32 Next = 0;
};
