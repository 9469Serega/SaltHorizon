#include "Fauna/SHFishActor.h"
#include "Interaction/SHPickupActor.h"
#include "World/SHWaterSubsystem.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Animation/AnimSequenceBase.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "Engine/DamageEvents.h"

ASHFishActor::ASHFishActor()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	SetReplicatingMovement(true);

	Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh"));
	Mesh->SetCollisionProfileName(TEXT("OverlapAllDynamic"));
	Mesh->SetCollisionResponseToChannel(ECC_Visibility, ECR_Block); // spears and knives trace Visibility
	Mesh->SetGenerateOverlapEvents(false);
	RootComponent = Mesh;

	Body = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Body"));
	Body->SetupAttachment(Mesh);
	FSHSwimVisual::InitBodyComponent(Body);
}

void ASHFishActor::BeginPlay()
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
	Home = GetActorLocation();
	Velocity = GetActorForwardVector() * CruiseSpeed;
	if (HasAuthority())
	{
		PickNewTarget();
	}
	else
	{
		// Clients only animate the body (movement is replicated).
	}
}

FVector ASHFishActor::ClampToWater(const FVector& P) const
{
	const USHWaterSubsystem* Water = GetWorld()->GetSubsystem<USHWaterSubsystem>();
	if (!Water || !Water->HasSea())
	{
		return P;
	}
	const float Surface = Water->GetWaterSurfaceZ(P);
	return FVector(P.X, P.Y, FMath::Clamp(P.Z, Surface - MaxDepth, Surface - MinDepth));
}

void ASHFishActor::PickNewTarget()
{
	const FVector2D Off = FMath::RandPointInCircle(HomeRadius);
	Target = ClampToWater(Home + FVector(Off.X, Off.Y, FMath::FRandRange(-150.f, 150.f)));
	RetargetTime = GetWorld()->GetTimeSeconds() + FMath::FRandRange(4.f, 9.f);
}

FVector ASHFishActor::SteerToward(const FVector& Vel, const FVector& From, const FVector& To, float Speed, float TurnRate, float Dt)
{
	const FVector Want = (To - From).GetSafeNormal();
	if (Want.IsNearlyZero())
	{
		return Vel;
	}
	const FVector Cur = Vel.IsNearlyZero() ? Want : Vel.GetSafeNormal();
	const float Angle = FMath::Acos(FMath::Clamp(FVector::DotProduct(Cur, Want), -1.f, 1.f));
	const float MaxTurn = TurnRate * Dt;
	FVector Dir = Want;
	if (Angle > MaxTurn && Angle > KINDA_SMALL_NUMBER)
	{
		Dir = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(Cur, Want), MaxTurn / Angle).RotateVector(Cur);
	}
	return Dir.GetSafeNormal() * Speed;
}

void ASHFishActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const float BankDeg = SwimVisual.Update(Mesh, this, DeltaSeconds, CruiseSpeed, FleeSpeed, TailBeatHz);
	SwimVisual.DriveSkeletal(Body, SwimAnim);
	if (bDead || !HasAuthority())
	{
		return;
	}
	const UWorld* World = GetWorld();
	const float Now = World->GetTimeSeconds();
	const FVector Loc = GetActorLocation();

	// Fear: the nearest pawn inside FearRadius pushes the target away.
	for (TActorIterator<APawn> It(World); It; ++It)
	{
		const FVector Away = Loc - It->GetActorLocation();
		if (Away.SizeSquared() < FMath::Square(FearRadius))
		{
			Target = ClampToWater(Loc + Away.GetSafeNormal() * HomeRadius * 0.6f);
			FleeUntil = Now + 2.5f;
			RetargetTime = FleeUntil + 1.f;
			break;
		}
	}
	if (Now > RetargetTime || FVector::DistSquared(Loc, Target) < FMath::Square(40.f))
	{
		PickNewTarget();
	}

	const bool bFleeing = Now < FleeUntil;
	Velocity = SteerToward(Velocity, Loc, Target, bFleeing ? FleeSpeed : CruiseSpeed, bFleeing ? 6.f : 1.5f, DeltaSeconds);
	FHitResult Hit;
	SetActorLocation(ClampToWater(Loc + Velocity * DeltaSeconds), true, &Hit);
	if (Hit.bBlockingHit)
	{
		PickNewTarget();
	}
	if (!Velocity.IsNearlyZero())
	{
		FRotator Want = Velocity.Rotation();
		Want.Pitch = FMath::Clamp(Want.Pitch, -35.f, 35.f);
		Want.Roll = BankDeg;
		SetActorRotation(FMath::RInterpTo(GetActorRotation(), Want, DeltaSeconds, 6.f));
	}
}

float ASHFishActor::TakeDamage(float DamageAmount, FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser)
{
	const float Applied = Super::TakeDamage(DamageAmount, DamageEvent, EventInstigator, DamageCauser);
	if (bDead || !HasAuthority() || DamageAmount <= 0.f)
	{
		return Applied;
	}
	Health -= DamageAmount;
	if (Health > 0.f)
	{
		FleeUntil = GetWorld()->GetTimeSeconds() + 3.f;
		return DamageAmount;
	}
	bDead = true;
	BP_OnCaught();
	UClass* Class = PickupClass ? PickupClass.Get() : ASHPickupActor::StaticClass();
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	if (ASHPickupActor* Meat = GetWorld()->SpawnActor<ASHPickupActor>(Class, GetActorTransform(), Params))
	{
		Meat->SetItem(DropItem, 1);
	}
	Destroy();
	return DamageAmount;
}
