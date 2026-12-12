#include "Fauna/SHBarracudaActor.h"

#include "Fauna/SHBarracudaRules.h"
#include "Fauna/SHSharkRules.h"
#include "Interaction/SHPickupActor.h"
#include "Player/SHCharacter.h"
#include "Player/SHCharacterMovementComponent.h"
#include "Survival/SHSurvivalComponent.h"
#include "World/SHWaterSubsystem.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Animation/AnimSequenceBase.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "TimerManager.h"

namespace
{
	const FName BarracudaDeathCause(TEXT("Barracuda"));

	float ClampFinite(float Value, float Fallback, float MinValue, float MaxValue)
	{
		return FMath::IsFinite(Value) ? FMath::Clamp(Value, MinValue, MaxValue) : Fallback;
	}
}

ASHBarracudaActor::ASHBarracudaActor()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	SetReplicatingMovement(true);

	Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh"));
	Mesh->SetCollisionProfileName(TEXT("OverlapAllDynamic"));
	Mesh->SetCollisionResponseToChannel(ECC_Visibility, ECR_Block);
	Mesh->SetGenerateOverlapEvents(false);
	RootComponent = Mesh;

	Body = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Body"));
	Body->SetupAttachment(Mesh);
	FSHSwimVisual::InitBodyComponent(Body);
}

void ASHBarracudaActor::BeginPlay()
{
	Super::BeginPlay();
	if (HasAuthority() || IsNetStartupActor())
	{
		SetActorScale3D(FVector(FSHSwimVisual::PickScale(this, SizeRange)));
	}
	if (BodyMesh && Body && Body->GetSkeletalMeshAsset() != BodyMesh)
	{
		Body->SetSkeletalMesh(BodyMesh);
	}
	FSHSwimVisual::SetupSkeletal(Mesh, Body, SwimAnim);
	HomeLocation = GetActorLocation();
	SanitizeSettings();
	Velocity = GetActorForwardVector() * CruiseSpeed;
	PickWanderTarget();

	if (!HasAuthority())
	{
		// Clients only animate the body (movement is replicated).
		return;
	}

	ServerThink();
	if (UWorld* World = GetWorld())
	{
		World->GetTimerManager().SetTimer(ThinkTimer, this, &ASHBarracudaActor::ServerThink, ThinkInterval, true);
	}
}

void ASHBarracudaActor::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (UWorld* World = GetWorld())
	{
		World->GetTimerManager().ClearTimer(ThinkTimer);
	}
	Super::EndPlay(EndPlayReason);
}

void ASHBarracudaActor::SanitizeSettings()
{
	DetectionRadius = ClampFinite(DetectionRadius, 1800.f, 100.f, 10000.f);
	AttackRadius = FMath::Min(ClampFinite(AttackRadius, 180.f, 40.f, 500.f), DetectionRadius);
	AttackDamage = ClampFinite(AttackDamage, 18.f, 0.f, 100.f);
	AttackInterval = ClampFinite(AttackInterval, 2.5f, 0.2f, 30.f);
	ThinkInterval = ClampFinite(ThinkInterval, 0.35f, 0.1f, 2.f);
	CruiseSpeed = ClampFinite(CruiseSpeed, 150.f, 0.f, 1000.f);
	ChaseSpeed = ClampFinite(ChaseSpeed, 480.f, 0.f, 2000.f);
	TurnRate = ClampFinite(TurnRate, 2.8f, 0.f, 10.f);
	PatrolRadius = ClampFinite(PatrolRadius, 1200.f, 100.f, 20000.f);
	MinDepth = ClampFinite(MinDepth, 80.f, 30.f, 4999.f);
	MaxDepth = ClampFinite(MaxDepth, 800.f, 31.f, 5000.f);
	MaxDepth = FMath::Max(MaxDepth, MinDepth + 1.f);
	Health = ClampFinite(Health, 80.f, 1.f, 1000.f);
}

FVector ASHBarracudaActor::ClampToWater(const FVector& Location) const
{
	const UWorld* World = GetWorld();
	const USHWaterSubsystem* Water = World ? World->GetSubsystem<USHWaterSubsystem>() : nullptr;
	if (!Water || !Water->HasSea())
	{
		return Location;
	}

	const float SurfaceZ = Water->GetWaterSurfaceZ(Location);
	return FVector(Location.X, Location.Y, FMath::Clamp(Location.Z, SurfaceZ - MaxDepth, SurfaceZ - MinDepth));
}

void ASHBarracudaActor::PickWanderTarget()
{
	const FVector2D Offset = FMath::RandPointInCircle(PatrolRadius);
	WanderTarget = ClampToWater(HomeLocation + FVector(Offset.X, Offset.Y, FMath::FRandRange(-200.f, 200.f)));
	const UWorld* World = GetWorld();
	WanderTargetEndTime = World ? World->GetTimeSeconds() + FMath::FRandRange(4.f, 8.f) : 0.f;
}

ASHCharacter* ASHBarracudaActor::FindNearestSwimmer() const
{
	const UWorld* World = GetWorld();
	if (!World)
	{
		return nullptr;
	}

	ASHCharacter* Nearest = nullptr;
	float NearestDistanceSquared = FMath::Square(DetectionRadius);
	for (TActorIterator<ASHCharacter> It(World); It; ++It)
	{
		ASHCharacter* Candidate = *It;
		if (!IsValid(Candidate) || !Candidate->GetSurvival() || Candidate->GetSurvival()->IsDead())
		{
			continue;
		}

		const USHCharacterMovementComponent* Movement = Candidate->GetSHMovement();
		if (!Movement || !Movement->IsSwimmingInWater())
		{
			continue;
		}

		const float DistanceSquared = FVector::DistSquared(GetActorLocation(), Candidate->GetActorLocation());
		if (SHBarracudaRules::CanAcquireTarget(true, true, DistanceSquared, DetectionRadius)
			&& DistanceSquared < NearestDistanceSquared)
		{
			Nearest = Candidate;
			NearestDistanceSquared = DistanceSquared;
		}
	}

	return Nearest;
}

void ASHBarracudaActor::ServerThink()
{
	if (!HasAuthority() || bDead)
	{
		return;
	}

	CurrentTarget = FindNearestSwimmer();
	if (CurrentTarget.IsValid())
	{
		TryAttack();
	}
	else if (const UWorld* World = GetWorld())
	{
		if (World->GetTimeSeconds() >= WanderTargetEndTime
			|| FVector::DistSquared(GetActorLocation(), WanderTarget) <= FMath::Square(80.f))
		{
			PickWanderTarget();
		}
	}
}

void ASHBarracudaActor::TryAttack()
{
	ASHCharacter* TargetCharacter = CurrentTarget.Get();
	UWorld* World = GetWorld();
	if (!HasAuthority() || bDead || !IsValid(TargetCharacter) || !World)
	{
		return;
	}

	USHCharacterMovementComponent* Movement = TargetCharacter->GetSHMovement();
	USHSurvivalComponent* Survival = TargetCharacter->GetSurvival();
	if (!Movement || !Movement->IsSwimmingInWater() || !Survival || Survival->IsDead())
	{
		return;
	}

	const float Now = World->GetTimeSeconds();
	if (SizedUpTarget.Get() != TargetCharacter)
	{
		SizedUpTarget = TargetCharacter;
		const bool bBleeding = Survival->GetVitals().BleedSeconds > 0.f;
		NextAttackTime = FMath::Max(NextAttackTime, Now + 0.5f * SHSharkRules::CircleSeconds(bBleeding, false));
	}
	if (!bProvoked && Survival->GetVitals().BleedSeconds <= 0.f)
	{
		return; // a calm swimmer is only shadowed
	}
	const float DistanceSquared = FVector::DistSquared(GetActorLocation(), TargetCharacter->GetActorLocation());
	if (!SHBarracudaRules::CanAttack(true, true, DistanceSquared, AttackRadius, Now, NextAttackTime)
		|| AttackDamage <= 0.f)
	{
		return;
	}

	NextAttackTime = Now + AttackInterval;
	Survival->ApplyDamage(AttackDamage, USHSurvivalComponent::CauseBarracuda);
	MulticastBite(TargetCharacter->GetActorLocation());
}

void ASHBarracudaActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const float BankDeg = SwimVisual.Update(Mesh, this, DeltaSeconds, CruiseSpeed, ChaseSpeed, TailBeatHz);
	SwimVisual.DriveSkeletal(Body, SwimAnim);
	if (!HasAuthority() || bDead || DeltaSeconds <= 0.f)
	{
		return;
	}

	const FVector Location = GetActorLocation();
	const bool bChasing = CurrentTarget.IsValid();
	const FVector Destination = bChasing ? CurrentTarget->GetActorLocation() : WanderTarget;
	const float Speed = bChasing ? ChaseSpeed : CruiseSpeed;
	Velocity = SHBarracudaRules::SteerToward(Velocity, Location, Destination, Speed, TurnRate, DeltaSeconds);

	FHitResult Hit;
	SetActorLocation(ClampToWater(Location + Velocity * DeltaSeconds), true, &Hit);
	if (Hit.bBlockingHit && !bChasing)
	{
		PickWanderTarget();
	}
	if (!Velocity.IsNearlyZero())
	{
		FRotator Want = Velocity.Rotation();
		Want.Pitch = FMath::Clamp(Want.Pitch, -35.f, 35.f);
		Want.Roll = BankDeg;
		SetActorRotation(FMath::RInterpTo(GetActorRotation(), Want, DeltaSeconds, 5.f));
	}
}

float ASHBarracudaActor::TakeDamage(float DamageAmount, FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser)
{
	if (!HasAuthority() || bDead || !FMath::IsFinite(DamageAmount) || DamageAmount <= 0.f)
	{
		return 0.f;
	}

	const float Applied = Super::TakeDamage(DamageAmount, DamageEvent, EventInstigator, DamageCauser);
	const float PreviousHealth = Health;
	Health = FMath::Max(0.f, Health - DamageAmount);
	if (Health > 0.f)
	{
		bProvoked = true;
		return PreviousHealth - Health;
	}

	bDead = true;
	CurrentTarget.Reset();
	if (DropItem != NAME_None)
	{
		if (UWorld* World = GetWorld())
		{
			UClass* SpawnClass = PickupClass ? PickupClass.Get() : ASHPickupActor::StaticClass();
			FActorSpawnParameters Params;
			Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			if (ASHPickupActor* Meat = World->SpawnActor<ASHPickupActor>(SpawnClass, GetActorTransform(), Params))
			{
				Meat->SetItem(DropItem, 1);
			}
		}
	}

	MulticastCaught();
	Destroy();
	return FMath::Min(PreviousHealth, DamageAmount);
}

void ASHBarracudaActor::MulticastBite_Implementation(FVector_NetQuantize BiteLocation)
{
	BP_OnBite(FVector(BiteLocation));
}

void ASHBarracudaActor::MulticastCaught_Implementation()
{
	BP_OnCaught();
}