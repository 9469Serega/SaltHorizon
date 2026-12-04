#include "World/SHDebrisActor.h"
#include "World/SHWaterSubsystem.h"
#include "Items/SHItemVisuals.h"
#include "Inventory/SHInventoryComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DataTable.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Net/UnrealNetwork.h"

#define LOCTEXT_NAMESPACE "SHDebris"

ASHDebrisActor::ASHDebrisActor()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	SetReplicatingMovement(true);

	Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh"));
	Mesh->SetCollisionProfileName(TEXT("OverlapAllDynamic"));
	Mesh->SetCollisionResponseToChannel(ECC_Visibility, ECR_Block); // E trace and hook
	Mesh->SetGenerateOverlapEvents(false);
	RootComponent = Mesh;
}

void ASHDebrisActor::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(ASHDebrisActor, DebrisType);
}

void ASHDebrisActor::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	UpdateMesh();
}

void ASHDebrisActor::BeginPlay()
{
	Super::BeginPlay();
	Phase = FMath::FRandRange(0.f, 6.28f);
	UpdateMesh();
	if (!HasAuthority())
	{
		SetActorTickEnabled(false);
	}
}

void ASHDebrisActor::SetDebrisType(FName InType)
{
	DebrisType = InType;
	UpdateMesh();
}

void ASHDebrisActor::OnRep_DebrisType()
{
	UpdateMesh();
}

void ASHDebrisActor::UpdateMesh()
{
	if (!Visuals)
	{
		return;
	}
	FName Model = DebrisType;
	if (DebrisTable)
	{
		if (const FSHDebrisRow* Row = DebrisTable->FindRow<FSHDebrisRow>(DebrisType, TEXT("SHDebris"), false))
		{
			Model = Row->ModelName.IsNone() ? DebrisType : Row->ModelName;
		}
	}
	if (UStaticMesh* Loaded = Visuals->LoadMesh(Model))
	{
		Mesh->SetStaticMesh(Loaded);
	}
}

void ASHDebrisActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (bHooked || bCollected)
	{
		return;
	}
	const float T = GetWorld()->GetTimeSeconds();
	FVector Loc = GetActorLocation() + Drift * DeltaSeconds;
	if (const USHWaterSubsystem* Water = GetWorld()->GetSubsystem<USHWaterSubsystem>())
	{
		if (Water->HasSea())
		{
			Loc.Z = Water->GetWaterSurfaceZ(Loc) + FloatOffset + 3.f * FMath::Sin(T * 1.3f + Phase);
		}
	}
	const FRotator Rot(2.5f * FMath::Sin(T * 0.9f + Phase), GetActorRotation().Yaw + 4.f * DeltaSeconds, 3.f * FMath::Sin(T * 1.1f + Phase * 2.f));
	SetActorLocationAndRotation(Loc, Rot);
}

TArray<FSHItemStack> ASHDebrisActor::RollLoot(const TArray<FSHLootEntry>& Loot, FRandomStream& Rng)
{
	TArray<FSHItemStack> Out;
	for (const FSHLootEntry& E : Loot)
	{
		const int32 N = Rng.RandRange(FMath::Min(E.Min, E.Max), FMath::Max(E.Min, E.Max));
		if (N > 0 && !E.Item.IsNone())
		{
			Out.Add(FSHItemStack(E.Item, N));
		}
	}
	return Out;
}

void ASHDebrisActor::Collect(AActor* Collector)
{
	if (!HasAuthority() || bCollected || !Collector)
	{
		return;
	}
	USHInventoryComponent* Inventory = Collector->FindComponentByClass<USHInventoryComponent>();
	if (!Inventory)
	{
		return;
	}
	bCollected = true;
	TArray<FSHItemStack> Items;
	if (DebrisTable)
	{
		if (const FSHDebrisRow* Row = DebrisTable->FindRow<FSHDebrisRow>(DebrisType, TEXT("SHDebris"), false))
		{
			FRandomStream Rng(FMath::Rand());
			Items = RollLoot(Row->Loot, Rng);
		}
	}
	for (const FSHItemStack& Stack : Items)
	{
		const int32 Left = Inventory->AddItem(Stack.Item, Stack.Count);
		if (Left > 0)
		{
			Inventory->SpawnPickup(Stack.Item, Left);
		}
	}
	BP_OnCollected(Collector);
	Destroy();
}

FText ASHDebrisActor::GetInteractionPrompt_Implementation(AActor* Interactor) const
{
	return LOCTEXT("Grab", "E — выловить");
}

bool ASHDebrisActor::CanInteract_Implementation(AActor* Interactor) const
{
	return !bCollected && Interactor && Interactor->FindComponentByClass<USHInventoryComponent>();
}

void ASHDebrisActor::Interact_Implementation(AActor* Interactor)
{
	Collect(Interactor);
}

#undef LOCTEXT_NAMESPACE
