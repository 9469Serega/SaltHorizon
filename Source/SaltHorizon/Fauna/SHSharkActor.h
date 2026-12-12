// Salt Horizon — T69 great hammerhead: server-driven predator. Patrols deep water, chases swimmers,
// bites (damage lands when the jaw snaps shut, 0.45 s into A_Shark_Hammerhead_Bite), flinches when hit,
// dies belly-up and sinks. Effects (pooled, no Niagara): gill and bite bubbles, blood clouds, surface wake.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "SHSharkActor.generated.h"

class ASHCharacter;
class ASHPickupActor;
class UBoxComponent;
class USkeletalMeshComponent;
class UAnimSequenceBase;
class USHFXPuffs;
class USoundBase;

UENUM(BlueprintType)
enum class ESHSharkState : uint8
{
	Patrol,
	Chase,
	Bite,
	Recover,
	Dead
};

UCLASS(Blueprintable)
class SALTHORIZON_API ASHSharkActor : public AActor
{
	GENERATED_BODY()

public:
	ASHSharkActor();

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Look")
	TObjectPtr<UAnimSequenceBase> SwimAnim;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Look")
	TObjectPtr<UAnimSequenceBase> SwimFastAnim;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Look")
	TObjectPtr<UAnimSequenceBase> BiteAnim;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Look")
	TObjectPtr<UAnimSequenceBase> HitAnim;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Look")
	TObjectPtr<UAnimSequenceBase> DeathAnim;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Look")
	TObjectPtr<USoundBase> BiteSound;


	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Hunt")
	float DetectionRadius = 2200.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Hunt")
	float AttackRadius = 260.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Hunt")
	float AttackDamage = 35.f;
	/** Seconds into the bite clip when the jaw snaps shut and damage lands. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Hunt")
	float BiteHitTime = 0.45f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Hunt")
	float AttackInterval = 5.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Hunt")
	float Health = 300.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Movement")
	float CruiseSpeed = 120.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Movement")
	float ChaseSpeed = 520.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Movement")
	float TurnRate = 1.6f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Movement")
	float PatrolRadius = 2500.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Movement")
	float MinDepth = 70.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Movement")
	float MaxDepth = 1400.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Drops")
	FName DropItem = FName("raw_shark");
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Shark|Drops")
	int32 DropCount = 4;

	UFUNCTION(BlueprintPure, Category = "Shark")
	ESHSharkState GetState() const { return State; }
	UFUNCTION(BlueprintPure, Category = "Shark")
	bool IsDead() const { return State == ESHSharkState::Dead; }
	/** Bites started so far (tests). */
	int32 GetBitesStarted() const { return BitesStarted; }

	/** Spawn a shark in the world of WorldContextObject (tests, cheats, spawners). */
	UFUNCTION(BlueprintCallable, Category = "Shark", meta = (WorldContext = "WorldContextObject"))
	static ASHSharkActor* SpawnShark(const UObject* WorldContextObject, FVector Location, FRotator Rotation);

	/** Debug/test: start a bite at the current target (or straight ahead). */
	UFUNCTION(BlueprintCallable, Category = "Shark")
	void DebugBite();

	virtual void Tick(float DeltaSeconds) override;
	virtual float TakeDamage(float DamageAmount, FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser) override;

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<UBoxComponent> Collision;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USkeletalMeshComponent> Body;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHFXPuffs> Bubbles;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHFXPuffs> Blood;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHFXPuffs> Wake;

private:
	void LoadDefaultAssets();
	void ServerThink();
	void StartBite();
	void BiteSnap();
	void EndBite();
	void PickWanderTarget();
	FVector ClampToWater(const FVector& Location) const;
	float SurfaceZAt(const FVector& Location) const;
	ASHCharacter* FindNearestSwimmer() const;
	void PlayLoop(UAnimSequenceBase* Anim, float Rate);
	void PlayOnce(UAnimSequenceBase* Anim);
	FVector BoneOr(FName Bone, const FVector& Fallback) const;
	void TickEffects(float DeltaSeconds);

	UFUNCTION(NetMulticast, Reliable)
	void MulticastBiteStart();
	UFUNCTION(NetMulticast, Unreliable)
	void MulticastBlood(FVector_NetQuantize Where, uint8 Amount);
	UFUNCTION(NetMulticast, Reliable)
	void MulticastHit();
	UFUNCTION(NetMulticast, Reliable)
	void MulticastDeath();

	ESHSharkState State = ESHSharkState::Patrol;
	// R4: circling before the first bite, provoked by a hit
	TWeakObjectPtr<ASHCharacter> CircledTarget;
	float FirstBiteTime = 0.f;
	float OrbitSign = 1.f;
	bool bProvoked = false;
	int32 BitesStarted = 0;
	float MaxHealth = 300.f;
	TWeakObjectPtr<ASHCharacter> CurrentTarget;
	FTimerHandle ThinkTimer;
	FTimerHandle BiteTimer;
	FTimerHandle BiteEndTimer;
	FVector HomeLocation = FVector::ZeroVector;
	FVector WanderTarget = FVector::ZeroVector;
	FVector Velocity = FVector::ZeroVector;
	float WanderTargetEndTime = 0.f;
	float NextAttackTime = 0.f;
	float RecoverUntil = 0.f;
	float LocalOneShotUntil = 0.f;
	UPROPERTY(Transient)
	TObjectPtr<UAnimSequenceBase> CurrentLoop;
	float GillTimer = 0.f;
	float WakeTimer = 0.f;
	float DeathTime = 0.f;
	FVector LastLocation = FVector::ZeroVector;
};
