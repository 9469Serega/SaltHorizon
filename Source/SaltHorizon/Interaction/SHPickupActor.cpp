#include "Interaction/SHPickupActor.h"
#include "Inventory/SHInventoryComponent.h"
#include "World/SHBuoyancyComponent.h"
#include "Items/SHItemVisuals.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Net/UnrealNetwork.h"

#define LOCTEXT_NAMESPACE "SHPickup"

ASHPickupActor::ASHPickupActor()
{
	PrimaryActorTick.bCanEverTick = false;
	bReplicates = true;
	SetReplicatingMovement(true);

	Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh"));
	Mesh->SetCollisionProfileName(TEXT("PhysicsActor"));
	Mesh->SetSimulatePhysics(true);
	if (!HasAnyFlags(RF_ClassDefaultObject))
	{
		Mesh->SetMassOverrideInKg(NAME_None, 2.f, true);
	}
	RootComponent = Mesh;

	Buoyancy = CreateDefaultSubobject<USHBuoyancyComponent>(TEXT("Buoyancy"));
	Buoyancy->Buoyancy = 2.5f;
}

void ASHPickupActor::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(ASHPickupActor, Item);
	DOREPLIFETIME(ASHPickupActor, Count);
}

void ASHPickupActor::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	UpdateMesh();
}

void ASHPickupActor::BeginPlay()
{
	Super::BeginPlay();
	UpdateMesh();
	if (HasAuthority())
	{
		Mesh->SetMassOverrideInKg(NAME_None, 2.f, true);
	}
	else
	{
		// Clients follow the replicated movement.
		Mesh->SetSimulatePhysics(false);
	}
}

void ASHPickupActor::SetItem(FName InItem, int32 InCount)
{
	Item = InItem;
	Count = FMath::Max(InCount, 1);
	UpdateMesh();
}

void ASHPickupActor::OnRep_Item()
{
	UpdateMesh();
}

void ASHPickupActor::UpdateMesh()
{
	if (Visuals && Visuals->Find(Item))
	{
		if (UStaticMesh* FromVisuals = Visuals->LoadMesh(Item))
		{
			if (Mesh->GetStaticMesh() != FromVisuals)
			{
				Mesh->SetStaticMesh(FromVisuals);
			}
			return;
		}
	}
	const TSoftObjectPtr<UStaticMesh>* Found = MeshByItem.Find(Item);
	const TSoftObjectPtr<UStaticMesh>& Soft = Found ? *Found : FallbackMesh;
	if (UStaticMesh* Loaded = Soft.LoadSynchronous())
	{
		if (Mesh->GetStaticMesh() != Loaded)
		{
			Mesh->SetStaticMesh(Loaded);
		}
	}
}

FText ASHPickupActor::GetInteractionPrompt_Implementation(AActor* Interactor) const
{
	FText Name = FText::FromName(Item);
	if (const USHInventoryComponent* Inventory = Interactor ? Interactor->FindComponentByClass<USHInventoryComponent>() : nullptr)
	{
		if (const FSHItemRow* Row = Inventory->FindItemRow(Item))
		{
			Name = Row->DisplayName;
		}
	}
	if (Count > 1)
	{
		return FText::Format(LOCTEXT("PickupMany", "E — подобрать: {0} ×{1}"), Name, FText::AsNumber(Count));
	}
	return FText::Format(LOCTEXT("PickupOne", "E — подобрать: {0}"), Name);
}

bool ASHPickupActor::CanInteract_Implementation(AActor* Interactor) const
{
	return !Item.IsNone() && Count > 0 && Interactor && Interactor->FindComponentByClass<USHInventoryComponent>();
}

void ASHPickupActor::Interact_Implementation(AActor* Interactor)
{
	if (!HasAuthority() || !Interactor)
	{
		return;
	}
	USHInventoryComponent* Inventory = Interactor->FindComponentByClass<USHInventoryComponent>();
	if (!Inventory)
	{
		return;
	}
	const int32 Left = Inventory->AddItemWithState(Item, Count, Freshness, Durability);
	if (Left <= 0)
	{
		Destroy();
	}
	else
	{
		Count = Left; // inventory full: the rest stays on the ground
	}
}

#undef LOCTEXT_NAMESPACE
