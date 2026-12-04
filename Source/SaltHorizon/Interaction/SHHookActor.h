// Salt Horizon — the throwing hook on a rope. Hold LMB to charge, release to throw;
// it floats where it lands; hold LMB again to reel in. Debris it passes gets caught and
// lands in the inventory when the hook comes back. Server-driven, movement replicates.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "SHHookActor.generated.h"

class UStaticMeshComponent;
class ASHDebrisActor;

UENUM(BlueprintType)
enum class ESHHookState : uint8
{
	Flying,
	Floating,
	Reeling
};

UCLASS(Blueprintable)
class SALTHORIZON_API ASHHookActor : public AActor
{
	GENERATED_BODY()

public:
	ASHHookActor();

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hook")
	float ReelSpeed = 450.f;

	/** Debris closer than this to the hook gets caught, cm. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hook")
	float GrabRadius = 90.f;

	/** Rope length: past it the hook reels in by itself, cm. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hook")
	float MaxRope = 2600.f;

	/** Back in the hand at this distance from the thrower, cm. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Hook")
	float CollectDistance = 160.f;

	/** Server: start flying with this velocity. Owner must be the thrower. */
	void Launch(const FVector& Velocity);

	/** Server: reel in while true. */
	void SetReeling(bool bReel);

	UFUNCTION(BlueprintPure, Category = "Hook")
	ESHHookState GetState() const { return State; }

	/** For the rope (cable) in Blueprint: where the rope leaves the thrower. */
	UFUNCTION(BlueprintPure, Category = "Hook")
	FVector GetRopeStart() const;

	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

protected:
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	void CatchDebris();
	void ReturnToOwner();

	UFUNCTION(BlueprintImplementableEvent, Category = "Hook", meta = (DisplayName = "On Splash"))
	void BP_OnSplash();

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<UStaticMeshComponent> Mesh;

	UPROPERTY(Replicated)
	ESHHookState State = ESHHookState::Flying;

	FVector Velocity = FVector::ZeroVector;
	TArray<TWeakObjectPtr<ASHDebrisActor>> Caught;
};
