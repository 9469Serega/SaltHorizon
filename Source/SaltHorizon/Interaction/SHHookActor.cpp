#include "Interaction/SHHookActor.h"
#include "World/SHDebrisActor.h"
#include "World/SHWaterSubsystem.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "Net/UnrealNetwork.h"

ASHHookActor::ASHHookActor()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	SetReplicatingMovement(true);

	Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh"));
	Mesh->SetCollisionProfileName(TEXT("NoCollision"));
	RootComponent = Mesh;
}

void ASHHookActor::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(ASHHookActor, State);
}

void ASHHookActor::Launch(const FVector& InVelocity)
{
	Velocity = InVelocity;
	State = ESHHookState::Flying;
}

void ASHHookActor::SetReeling(bool bReel)
{
	if (bReel && State != ESHHookState::Flying)
	{
		State = ESHHookState::Reeling;
	}
	else if (!bReel && State == ESHHookState::Reeling)
	{
		State = ESHHookState::Floating;
	}
}

FVector ASHHookActor::GetRopeStart() const
{
	const APawn* Pawn = Cast<APawn>(GetOwner());
	return Pawn ? Pawn->GetPawnViewLocation() + Pawn->GetViewRotation().Vector() * 40.f - FVector(0, 0, 25.f) : GetActorLocation();
}

void ASHHookActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!HasAuthority())
	{
		return;
	}
	const APawn* Thrower = Cast<APawn>(GetOwner());
	if (!Thrower)
	{
		Destroy();
		return;
	}
	const USHWaterSubsystem* Water = GetWorld()->GetSubsystem<USHWaterSubsystem>();
	const FVector Loc = GetActorLocation();
	const float SurfaceZ = Water ? Water->GetWaterSurfaceZ(Loc) : USHWaterSubsystem::NoWaterZ;
	const float FromOwner = FVector::Dist(Loc, Thrower->GetActorLocation());

	if (State == ESHHookState::Flying)
	{
		Velocity.Z += GetWorld()->GetGravityZ() * DeltaSeconds;
		FHitResult Hit;
		FVector Next = Loc + Velocity * DeltaSeconds;
		SetActorLocation(Next, true, &Hit);
		if (Next.Z <= SurfaceZ)
		{
			SetActorLocation(FVector(Next.X, Next.Y, SurfaceZ));
			State = ESHHookState::Floating;
			BP_OnSplash();
		}
		else if (Hit.bBlockingHit)
		{
			State = ESHHookState::Floating; // lies on the sand or the raft
		}
	}
	else if (State == ESHHookState::Reeling)
	{
		const FVector Target = Thrower->GetActorLocation();
		FVector Dir = Target - Loc;
		Dir.Z = 0.f;
		FVector Next = Loc + Dir.GetSafeNormal() * FMath::Min(ReelSpeed * DeltaSeconds, Dir.Size());
		Next.Z = SurfaceZ > USHWaterSubsystem::NoWaterZ ? FMath::Max(SurfaceZ, FMath::Min(Loc.Z + 200.f * DeltaSeconds, Target.Z)) : Target.Z;
		SetActorLocation(Next);
		if (FVector::Dist2D(Next, Target) < CollectDistance)
		{
			ReturnToOwner();
			return;
		}
	}
	else if (SurfaceZ > USHWaterSubsystem::NoWaterZ && Loc.Z < SurfaceZ + 5.f)
	{
		SetActorLocation(FVector(Loc.X, Loc.Y, SurfaceZ)); // bob on the surface
	}

	if (FromOwner > MaxRope && State != ESHHookState::Reeling)
	{
		State = ESHHookState::Reeling;
	}
	if (State != ESHHookState::Flying)
	{
		CatchDebris();
	}
	// Caught debris follows the hook.
	int32 k = 0;
	for (const TWeakObjectPtr<ASHDebrisActor>& D : Caught)
	{
		if (D.IsValid())
		{
			D->SetActorLocation(GetActorLocation() + FVector(FMath::Cos(k * 2.1f), FMath::Sin(k * 2.1f), 0.f) * 30.f * (k > 0));
			++k;
		}
	}
}

void ASHHookActor::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	for (const TWeakObjectPtr<ASHDebrisActor>& D : Caught)
	{
		if (D.IsValid())
		{
			D->SetHooked(false); // let go: it drifts on
		}
	}
	Caught.Reset();
	Super::EndPlay(EndPlayReason);
}

void ASHHookActor::CatchDebris()
{
	const FVector Loc = GetActorLocation();
	for (TActorIterator<ASHDebrisActor> It(GetWorld()); It; ++It)
	{
		if (!It->IsHooked() && FVector::DistSquared(Loc, It->GetActorLocation()) < FMath::Square(GrabRadius))
		{
			It->SetHooked(true);
			Caught.Add(*It);
		}
	}
}

void ASHHookActor::ReturnToOwner()
{
	AActor* Thrower = GetOwner();
	for (const TWeakObjectPtr<ASHDebrisActor>& D : Caught)
	{
		if (D.IsValid())
		{
			D->Collect(Thrower);
		}
	}
	Caught.Reset();
	Destroy();
}
