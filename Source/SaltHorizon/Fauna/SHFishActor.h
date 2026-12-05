// Salt Horizon — a reef fish: wanders around its home under the surface, darts away from
// swimmers, dies from a spear or knife and leaves its meat (a pickup) floating up.
// Server-driven; clients follow replicated movement. Body sway is in the material (WPO).

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Fauna/SHSwimVisual.h"
#include "SHFishActor.generated.h"

class UStaticMeshComponent;
class USkeletalMeshComponent;
class UAnimSequenceBase;
class ASHPickupActor;

UCLASS(Blueprintable)
class SALTHORIZON_API ASHFishActor : public AActor
{
	GENERATED_BODY()

public:
	ASHFishActor();

	/** Random body size (scale) of each fish, min..max. Real reef sizes, not toy-sized. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish|Look")
	FVector2D SizeRange = FVector2D(1.f, 1.f);

	/** Tail beats per second: idle cruising .. full speed. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish|Look")
	FVector2D TailBeatHz = FVector2D(1.4f, 5.5f);

	/** One tail-beat cycle of the rig (A_Fish_*_Swim). Its time follows the tail phase, so the
	 *  speed sets the beat rate. Leave empty to keep the static mesh with the WPO sway. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish|Look")
	TObjectPtr<UAnimSequenceBase> SwimAnim;

	/** Skeletal body mesh (SK_Fish_*); set on the Blueprint defaults. Empty = static mesh with WPO sway. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish|Look")
	TObjectPtr<class USkeletalMesh> BodyMesh;

	/** Wander this far (cm) from where it was placed / spawned. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish")
	float HomeRadius = 600.f;

	/** Keep between these depths (cm below the sea surface). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish")
	float MinDepth = 60.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish")
	float MaxDepth = 400.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish")
	float CruiseSpeed = 70.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish")
	float FleeSpeed = 320.f;

	/** A pawn closer than this (cm) scares it. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish")
	float FearRadius = 250.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish")
	float Health = 20.f;

	/** What it leaves behind. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish")
	FName DropItem = FName("raw_fish");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish")
	TSubclassOf<ASHPickupActor> PickupClass;

	virtual void Tick(float DeltaSeconds) override;
	virtual float TakeDamage(float DamageAmount, struct FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser) override;

	/** Pure steering step (unit-tested): new velocity toward Target, turning at most TurnRate rad/s. */
	static FVector SteerToward(const FVector& Velocity, const FVector& From, const FVector& Target, float Speed, float TurnRate, float DeltaSeconds);

protected:
	virtual void BeginPlay() override;

	void PickNewTarget();
	FVector ClampToWater(const FVector& P) const;

	UFUNCTION(BlueprintImplementableEvent, Category = "Fish", meta = (DisplayName = "On Caught"))
	void BP_OnCaught();

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<UStaticMeshComponent> Mesh;

	/** Skeletal body with the swim rig (SK_Fish_*, T66). When it has a mesh, the static Mesh is
	 *  hidden and only keeps the collision. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USkeletalMeshComponent> Body;

	FVector Home = FVector::ZeroVector;
	FVector Target = FVector::ZeroVector;
	FVector Velocity = FVector::ZeroVector;
	float RetargetTime = 0.f;
	float FleeUntil = 0.f;
	bool bDead = false;
	FSHSwimVisual SwimVisual;
};
