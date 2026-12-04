// Salt Horizon — makes a physics-simulated actor float on the sea (coconuts, driftwood,
// dropped items; later rafts). Pontoons are spheres in the owner's local space; each one
// pushes up in proportion to how deep it is. Runs on the server; movement replicates.

#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "SHBuoyancyComponent.generated.h"

class UPrimitiveComponent;

USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHPontoon
{
	GENERATED_BODY()

	/** Local offset from the simulated component, cm. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Buoyancy")
	FVector Offset = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Buoyancy", meta = (ClampMin = "1"))
	float Radius = 15.f;
};

UCLASS(ClassGroup = (SaltHorizon), meta = (BlueprintSpawnableComponent))
class SALTHORIZON_API USHBuoyancyComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	USHBuoyancyComponent();

	/** Empty: one pontoon at the centre with a radius from the bounds. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Buoyancy")
	TArray<FSHPontoon> Pontoons;

	/** 1 = neutral when fully under; >1 floats. Coconut ~2.5, driftwood ~2, raft ~3. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Buoyancy", meta = (ClampMin = "0"))
	float Buoyancy = 2.f;

	/** Damping while in water (the sea is thick compared to air). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Buoyancy")
	float WaterLinearDamping = 2.5f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Buoyancy")
	float WaterAngularDamping = 2.f;

	/** Move a kinematic owner across sampled waves instead of applying physics forces. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Buoyancy")
	bool bFollowSurfaceKinematically = false;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Buoyancy", meta = (Units = "cm"))
	float SurfaceOffset = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Buoyancy", meta = (ClampMin = "0", ClampMax = "30"))
	float MaxTiltDegrees = 12.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Buoyancy", meta = (ClampMin = "0"))
	float KinematicFollowSpeed = 4.5f;

	UFUNCTION(BlueprintPure, Category = "Buoyancy")
	bool IsInWater() const { return bInWater; }

	/** Fit a tilted plane through local pontoon offsets and sampled world water heights. */
	static FRotator CalculateWaveTilt(const TArray<FSHPontoon>& Samples, const TArray<float>& SurfaceHeights, float InMaxTiltDegrees);

	/** 0 above the water .. 1 fully under, for a sphere whose centre is Depth cm below the surface. */
	static float SubmergedFraction(float Depth, float Radius);

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

protected:
	virtual void BeginPlay() override;

	UPrimitiveComponent* GetBody() const;
	void SetInWater(UPrimitiveComponent* Body, bool bNowInWater);

	bool bInWater = false;
	float DryLinearDamping = 0.01f;
	float DryAngularDamping = 0.f;
};
