#include "Fauna/SHFXPuffs.h"

USHFXPuffs::USHFXPuffs()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.bStartWithTickEnabled = true;
	SetUsingAbsoluteLocation(true);
	SetUsingAbsoluteRotation(true);
	SetUsingAbsoluteScale(true);
	SetCollisionEnabled(ECollisionEnabled::NoCollision);
	SetGenerateOverlapEvents(false);
	CastShadow = false;
	NumCustomDataFloats = 1;
	SetCanEverAffectNavigation(false);
}

void USHFXPuffs::BeginPlay()
{
	Super::BeginPlay();
	SetWorldTransform(FTransform::Identity);
	EnsurePool();
}

void USHFXPuffs::EnsurePool()
{
	PoolSize = FMath::Clamp(PoolSize, 1, 512);
	if (Puffs.Num() == PoolSize && GetInstanceCount() == PoolSize)
	{
		return;
	}
	ClearInstances();
	SetNumCustomDataFloats(1);
	Puffs.SetNum(PoolSize);
	TArray<FTransform> Hidden;
	Hidden.Init(FTransform(FQuat::Identity, FVector::ZeroVector, FVector::ZeroVector), PoolSize);
	AddInstances(Hidden, false, true);
	for (int32 Index = 0; Index < PoolSize; ++Index)
	{
		SetCustomDataValue(Index, 0, 0.f, false);
	}
	MarkRenderStateDirty();
}

void USHFXPuffs::Emit(const FVector& Location, int32 Count, float Spread, float Speed, const FVector& BaseVelocity,
	const FVector2D& StartSize, float GrowTo, float Life)
{
	EnsurePool();
	for (int32 I = 0; I < FMath::Clamp(Count, 0, PoolSize); ++I)
	{
		FPuff& P = Puffs[Next];
		Next = (Next + 1) % Puffs.Num();
		P.Location = Location + FMath::VRand() * FMath::FRand() * Spread;
		P.Velocity = BaseVelocity + FMath::VRand() * Speed * FMath::FRandRange(0.4f, 1.f);
		P.Size = FMath::FRandRange(StartSize.X, StartSize.Y);
		P.GrowTo = FMath::Max(GrowTo, 0.01f);
		P.Age = 0.f;
		P.Life = FMath::Max(Life * FMath::FRandRange(0.75f, 1.25f), 0.05f);
		P.Seed = FMath::FRand() * 100.f;
	}
}

int32 USHFXPuffs::NumAlive() const
{
	int32 Alive = 0;
	for (const FPuff& P : Puffs)
	{
		Alive += P.Life > 0.f && P.Age < P.Life ? 1 : 0;
	}
	return Alive;
}

void USHFXPuffs::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	if (Puffs.Num() == 0 || DeltaTime <= 0.f)
	{
		return;
	}
	bool bAny = false;
	const float Damp = FMath::Exp(-Drag * DeltaTime);
	for (int32 Index = 0; Index < Puffs.Num(); ++Index)
	{
		FPuff& P = Puffs[Index];
		if (P.Life <= 0.f)
		{
			continue;
		}
		bAny = true;
		P.Age += DeltaTime;
		const bool bDead = P.Age >= P.Life || P.Location.Z > KillAboveZ;
		FTransform T(FQuat::Identity, P.Location, FVector::ZeroVector);
		float Fade = 0.f;
		if (bDead)
		{
			P.Life = 0.f;
		}
		else
		{
			P.Velocity = P.Velocity * Damp + FVector(0.f, 0.f, Buoyancy * DeltaTime);
			FVector Step = P.Velocity * DeltaTime;
			if (Wobble > 0.f)
			{
				Step += FVector(FMath::Sin(P.Seed + P.Age * 9.f), FMath::Cos(P.Seed * 1.3f + P.Age * 7.f), 0.f) * Wobble * DeltaTime;
			}
			P.Location += Step;
			const float U = P.Age / P.Life;
			const float S = P.Size * FMath::Lerp(1.f, P.GrowTo, FMath::Sqrt(U));
			T.SetLocation(P.Location);
			T.SetScale3D(bFlat ? FVector(S, S, 1.f) : FVector(S));
			// Quick fade-in, slow fade-out.
			Fade = FMath::Min(U * 8.f, 1.f) * (1.f - U * U);
		}
		UpdateInstanceTransform(Index, T, true, false, true);
		SetCustomDataValue(Index, 0, Fade, false);
	}
	if (bAny)
	{
		MarkRenderStateDirty();
	}
}
