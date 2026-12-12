// Salt Horizon — server-driven barracuda that hunts swimmers and can be hunted in return.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Fauna/SHSwimVisual.h"
#include "SHBarracudaActor.generated.h"

class ASHCharacter;
class ASHPickupActor;
class UStaticMeshComponent;
class USkeletalMeshComponent;
class UAnimSequenceBase;

UCLASS(Blueprintable)
class SALTHORIZON_API ASHBarracudaActor : public AActor
{
	GENERATED_BODY()

public:
	ASHBarracudaActor();

	/** Random body size (scale) of each fish, min..max. Real reef sizes, not toy-sized. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish|Look")
	FVector2D SizeRange = FVector2D(1.1f, 1.4f);

	/** Tail beats per second: idle cruising .. full speed. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Fish|Look")
	FVector2D TailBeatHz = FVector2D(0.9f, 3.6f);

	/** One tail-beat cycle of the rig (A_Fish_*_Swim). Its time follows the tail phase, so the
	 *  speed sets the beat rate. Leave empty to keep the static mesh with the WPO sway. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Look")
	TObjectPtr<UAnimSequenceBase> SwimAnim;

	/** Skeletal body mesh (SK_Fish_*); set on the Blueprint defaults. Empty = static mesh with WPO sway. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Look")
	TObjectPtr<class USkeletalMesh> BodyMesh;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Hunt", meta = (ClampMin = "100.0", ClampMax = "10000.0"))
	float DetectionRadius = 1800.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Hunt", meta = (ClampMin = "40.0", ClampMax = "500.0"))
	float AttackRadius = 180.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Hunt", meta = (ClampMin = "0.0", ClampMax = "100.0"))
	float AttackDamage = 18.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Hunt", meta = (ClampMin = "0.2", ClampMax = "30.0"))
	float AttackInterval = 2.5f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Hunt", meta = (ClampMin = "0.1", ClampMax = "2.0"))
	float ThinkInterval = 0.35f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Movement", meta = (ClampMin = "0.0", ClampMax = "1000.0"))
	float CruiseSpeed = 150.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Movement", meta = (ClampMin = "0.0", ClampMax = "2000.0"))
	float ChaseSpeed = 480.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Movement", meta = (ClampMin = "0.0", ClampMax = "10.0"))
	float TurnRate = 2.8f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Movement", meta = (ClampMin = "100.0", ClampMax = "20000.0"))
	float PatrolRadius = 1200.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Movement", meta = (ClampMin = "30.0", ClampMax = "5000.0"))
	float MinDepth = 80.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Movement", meta = (ClampMin = "30.0", ClampMax = "5000.0"))
	float MaxDepth = 800.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Hunt", meta = (ClampMin = "1.0", ClampMax = "1000.0"))
	float Health = 80.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Drops")
	FName DropItem = FName("raw_meat");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Barracuda|Drops")
	TSubclassOf<ASHPickupActor> PickupClass;

	UFUNCTION(BlueprintPure, Category = "Barracuda")
	ASHCharacter* GetTargetCharacter() const { return CurrentTarget.Get(); }

	virtual void Tick(float DeltaSeconds) override;
	virtual float TakeDamage(float DamageAmount, FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser) override;

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	void SanitizeSettings();
	void ServerThink();
	void TryAttack();
	void PickWanderTarget();
	FVector ClampToWater(const FVector& Location) const;
	ASHCharacter* FindNearestSwimmer() const;

	UFUNCTION(NetMulticast, Unreliable)
	void MulticastBite(FVector_NetQuantize BiteLocation);

	UFUNCTION(NetMulticast, Unreliable)
	void MulticastCaught();

	UFUNCTION(BlueprintImplementableEvent, Category = "Barracuda", meta = (DisplayName = "On Bite"))
	void BP_OnBite(FVector BiteLocation);

	UFUNCTION(BlueprintImplementableEvent, Category = "Barracuda", meta = (DisplayName = "On Caught"))
	void BP_OnCaught();

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<UStaticMeshComponent> Mesh;

	/** Skeletal body with the swim rig (SK_Fish_*, T66). When it has a mesh, the static Mesh is
	 *  hidden and only keeps the collision. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USkeletalMeshComponent> Body;

private:
	TWeakObjectPtr<ASHCharacter> CurrentTarget;
	FTimerHandle ThinkTimer;
	FVector HomeLocation = FVector::ZeroVector;
	FVector WanderTarget = FVector::ZeroVector;
	FVector Velocity = FVector::ZeroVector;
	float WanderTargetEndTime = 0.f;
	float NextAttackTime = 0.f;
	/** R4: a new target is sized up first (half a shark's circling) before the first bite. */
	TWeakObjectPtr<ASHCharacter> SizedUpTarget;
	/** R4: barracudas bite only blood in the water, or whoever struck them. */
	bool bProvoked = false;
	bool bDead = false;
	FSHSwimVisual SwimVisual;
};