// Salt Horizon — T71 resource creatures on top of ASHCreatureActor:
//   ASHCrabActor    mud crab on the beach and in the shallows: wanders sideways, runs from players, pinches
//                   when cornered (damage 0.45 s into Attack), burrows into the sand after a chase. crab_meat.
//   ASHTurtleActor  green sea turtle: cruises and glides, comes up to breathe now and then, bolts when hurt.
//                   turtle_shell (+ raw_meat).
//   ASHOctopusActor day octopus on the reef floor: crawls, and when a swimmer comes close squirts ink (0.35 s
//                   into Ink) and jets away mantle first; grabs (damage 0.6 s into Grab) a swimmer who corners it.
//                   octopus_ink.
// Event times come from SourceArt/Models/Fauna/<name>/rig.json.

#pragma once

#include "CoreMinimal.h"
#include "Fauna/SHCreatureActor.h"
#include "SHCreatures.generated.h"

UENUM(BlueprintType)
enum class ESHCrabMode : uint8
{
	Idle,
	Walk,
	Run,
	Burrowed,
	Busy
};

UCLASS(Blueprintable)
class SALTHORIZON_API ASHCrabActor : public ASHCreatureActor
{
	GENERATED_BODY()

public:
	ASHCrabActor();

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Crab")
	float WalkSpeed = 35.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Crab")
	float RunSpeed = 150.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Crab")
	float FearRadius = 450.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Crab")
	float PinchRadius = 95.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Crab")
	float PinchDamage = 6.f;
	/** Seconds into A_Crab_Mud_Attack when the claw closes. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Crab")
	float PinchTime = 0.45f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Crab")
	float WanderRadius = 400.f;
	/** How far the body sinks into the sand when burrowed (rig.json burrow_sink_cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Crab")
	float BurrowSink = 4.5f;

	virtual void DebugScare() override;

protected:
	virtual void BeginPlay() override;
	virtual void ServerThink() override;
	virtual void ServerMove(float DeltaSeconds) override;
	virtual void ChooseLoop(float Speed) override;
	virtual void OnHurt(AActor* Attacker) override;
	virtual void OnOneShotFX(FName Clip) override;

private:
	void StartPinch();
	void Pinch();
	void StartBurrow();
	void FinishBurrow();
	void SetFleeFrom(const FVector& From);

	TWeakObjectPtr<AActor> Threat;
	FVector MoveTarget = FVector::ZeroVector;
	/** +1 walks toward the right vector (+Y in the clip), -1 to the left. */
	float SideSign = 1.f;
	float BusyUntil = 0.f;
	float NextPinchTime = 0.f;
	float FleeTime = 0.f;
	float CalmSince = 0.f;
	float NextWanderTime = 0.f;
	FTimerHandle PinchTimer;
	FTimerHandle BurrowTimer;
};

UENUM(BlueprintType)
enum class ESHTurtleMode : uint8
{
	Swim,
	Glide,
	Fast,
	Breathe
};

UCLASS(Blueprintable)
class SALTHORIZON_API ASHTurtleActor : public ASHCreatureActor
{
	GENERATED_BODY()

public:
	ASHTurtleActor();

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Turtle")
	float CruiseSpeed = 70.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Turtle")
	float FleeSpeed = 260.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Turtle")
	float PatrolRadius = 1800.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Turtle")
	float MinDepth = 60.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Turtle")
	float MaxDepth = 900.f;
	/** Seconds between breaths (random in range). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Turtle")
	FVector2D BreathInterval = FVector2D(45.f, 80.f);

	virtual void DebugScare() override;
	/** Debug/test: go up for a breath now. */
	UFUNCTION(BlueprintCallable, Category = "Turtle")
	void DebugBreathe();

protected:
	virtual void BeginPlay() override;
	virtual void ServerThink() override;
	virtual void ServerMove(float DeltaSeconds) override;
	virtual void ChooseLoop(float Speed) override;
	virtual void OnHurt(AActor* Attacker) override;
	virtual void OnOneShotFX(FName Clip) override;
	virtual void OnDeathFX() override;

private:
	void PickWanderTarget();
	FVector ClampToWater(const FVector& Location) const;
	void Flee(const FVector& From);

	FVector WanderTarget = FVector::ZeroVector;
	float WanderUntil = 0.f;
	float NextBreath = 0.f;
	bool bGoingUp = false;
	float BreatheUntil = 0.f;
	float FleeUntil = 0.f;
	float GlideUntil = 0.f;
	float YawRate = 0.f;
	float LastYaw = 0.f;
};

UENUM(BlueprintType)
enum class ESHOctopusMode : uint8
{
	Idle,
	Crawl,
	Jet,
	Busy
};

UCLASS(Blueprintable)
class SALTHORIZON_API ASHOctopusActor : public ASHCreatureActor
{
	GENERATED_BODY()

public:
	ASHOctopusActor();

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Octopus")
	float CrawlSpeed = 35.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Octopus")
	float JetSpeed = 450.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Octopus")
	float FearRadius = 380.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Octopus")
	float GrabRadius = 130.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Octopus")
	float GrabDamage = 8.f;
	/** Seconds into A_Octopus_Day_Grab when the arms close (rig.json grab_hit_time_s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Octopus")
	float GrabTime = 0.6f;
	/** Seconds into A_Octopus_Day_Ink when the ink comes out (rig.json ink_time_s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Octopus")
	float InkTime = 0.35f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Octopus")
	float InkCooldown = 12.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Octopus")
	float WanderRadius = 600.f;

	virtual void DebugScare() override;

protected:
	virtual void BeginPlay() override;
	virtual void ServerThink() override;
	virtual void ServerMove(float DeltaSeconds) override;
	virtual void ChooseLoop(float Speed) override;
	virtual void OnHurt(AActor* Attacker) override;

private:
	void StartInk(const FVector& From);
	void ReleaseInk();
	void StartGrab(AActor* Target);
	void GrabHit();

	TWeakObjectPtr<AActor> Threat;
	FVector JetDir = FVector::ZeroVector;
	FVector MoveTarget = FVector::ZeroVector;
	float BusyUntil = 0.f;
	float JetUntil = 0.f;
	float NextInk = 0.f;
	float NextGrab = 0.f;
	float NextWanderTime = 0.f;
	FTimerHandle InkTimer;
	FTimerHandle GrabTimer;
};
