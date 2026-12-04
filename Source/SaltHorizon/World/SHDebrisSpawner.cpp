#include "World/SHDebrisSpawner.h"
#include "World/SHDebrisActor.h"
#include "World/SHWaterSubsystem.h"
#include "Items/SHItemTypes.h"
#include "Engine/DataTable.h"
#include "Engine/World.h"
#include "GameFramework/GameStateBase.h"
#include "GameFramework/PlayerState.h"
#include "GameFramework/Pawn.h"

ASHDebrisSpawner::ASHDebrisSpawner()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetHidden(true);
}

int32 ASHDebrisSpawner::PickWeighted(const TArray<int32>& InWeights, float Roll)
{
	int64 Total = 0;
	for (int32 W : InWeights)
	{
		Total += FMath::Max(W, 0);
	}
	if (Total <= 0)
	{
		return INDEX_NONE;
	}
	const float Target = FMath::Clamp(Roll, 0.f, 0.99999f) * Total;
	float Acc = 0.f;
	for (int32 i = 0; i < InWeights.Num(); ++i)
	{
		Acc += FMath::Max(InWeights[i], 0);
		if (Target < Acc)
		{
			return i;
		}
	}
	return InWeights.Num() - 1;
}

void ASHDebrisSpawner::BeginPlay()
{
	Super::BeginPlay();
	if (!HasAuthority() || !DebrisTable)
	{
		SetActorTickEnabled(HasAuthority() && DebrisTable != nullptr);
		return;
	}
	for (const TPair<FName, uint8*>& Pair : DebrisTable->GetRowMap())
	{
		const FSHDebrisRow* Row = reinterpret_cast<const FSHDebrisRow*>(Pair.Value);
		Types.Add(Pair.Key);
		Weights.Add(Row ? Row->Weight : 0);
	}
}

FName ASHDebrisSpawner::PickType() const
{
	const int32 I = PickWeighted(Weights, FMath::FRand());
	return Types.IsValidIndex(I) ? Types[I] : NAME_None;
}

void ASHDebrisSpawner::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const float Now = GetWorld()->GetTimeSeconds();
	if (Now >= NextCheck)
	{
		NextCheck = Now + 1.f;
		Maintain();
	}
}

void ASHDebrisSpawner::Maintain()
{
	const USHWaterSubsystem* Water = GetWorld()->GetSubsystem<USHWaterSubsystem>();
	if (!Water || !Water->HasSea())
	{
		return;
	}
	TArray<FVector> Players;
	if (const AGameStateBase* GS = GetWorld()->GetGameState())
	{
		for (const APlayerState* PS : GS->PlayerArray)
		{
			if (const APawn* Pawn = PS ? PS->GetPawn() : nullptr)
			{
				Players.Add(Pawn->GetActorLocation());
			}
		}
	}
	Spawned.RemoveAll([](const TWeakObjectPtr<ASHDebrisActor>& D) { return !D.IsValid(); });

	// Despawn what drifted away from everyone.
	for (const TWeakObjectPtr<ASHDebrisActor>& D : Spawned)
	{
		if (D->IsHooked())
		{
			continue;
		}
		bool bNear = false;
		for (const FVector& P : Players)
		{
			if (FVector::DistSquared2D(P, D->GetActorLocation()) < FMath::Square(DespawnRadius))
			{
				bNear = true;
				break;
			}
		}
		if (!bNear)
		{
			D->Destroy();
		}
	}
	Spawned.RemoveAll([](const TWeakObjectPtr<ASHDebrisActor>& D) { return !D.IsValid() || D->IsActorBeingDestroyed(); });

	// Top up around each player, upstream so it drifts towards them.
	const FVector Up = -Current.GetSafeNormal2D();
	UClass* Class = DebrisClass ? DebrisClass.Get() : ASHDebrisActor::StaticClass();
	for (const FVector& P : Players)
	{
		int32 Near = 0;
		for (const TWeakObjectPtr<ASHDebrisActor>& D : Spawned)
		{
			if (FVector::DistSquared2D(P, D->GetActorLocation()) < FMath::Square(SpawnMaxRadius))
			{
				++Near;
			}
		}
		for (int32 i = Near; i < PerPlayer && i < Near + 3; ++i) // a few per second, no bursts
		{
			FVector2D Dir = FMath::RandPointInCircle(1.f).GetSafeNormal();
			if (!Up.IsNearlyZero() && FMath::FRand() < 0.7f)
			{
				const float Spread = FMath::FRandRange(-1.f, 1.f);
				Dir = FVector2D(Up.X - Up.Y * Spread, Up.Y + Up.X * Spread).GetSafeNormal();
			}
			const float R = FMath::FRandRange(SpawnMinRadius, SpawnMaxRadius);
			FVector Loc = P + FVector(Dir.X, Dir.Y, 0.f) * R;
			if (IslandClearRadius > 0.f && FVector::Dist2D(Loc, GetActorLocation()) < IslandClearRadius)
			{
				continue;
			}
			Loc.Z = Water->GetWaterSurfaceZ(Loc);
			const FName Type = PickType();
			if (Type.IsNone())
			{
				return;
			}
			const FTransform Xf(FRotator(0.f, FMath::FRandRange(0.f, 360.f), 0.f), Loc);
			ASHDebrisActor* D = GetWorld()->SpawnActorDeferred<ASHDebrisActor>(Class, Xf, this, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
			if (!D)
			{
				continue;
			}
			D->DebrisTable = DebrisTable;
			if (Visuals)
			{
				D->Visuals = Visuals;
			}
			D->Drift = Current * FMath::FRandRange(0.8f, 1.2f);
			D->SetDebrisType(Type);
			D->FinishSpawning(Xf);
			Spawned.Add(D);
		}
	}
}
