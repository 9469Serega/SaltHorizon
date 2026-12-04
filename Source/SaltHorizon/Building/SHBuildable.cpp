#include "Building/SHBuildable.h"
#include "Building/SHBuildRules.h"
#include "Save/SHBuildableSaveRules.h"
#include "Components/BoxComponent.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "CollisionQueryParams.h"
#include "Engine/DataTable.h"
#include "Engine/StaticMesh.h"
#include "GameFramework/Controller.h"
#include "GameFramework/Pawn.h"
#include "Items/SHItemVisuals.h"
#include "Net/UnrealNetwork.h"

namespace
{
	const FName BuildableDoorFlag(TEXT("door"));
	const FName BuildableFreeFlag(TEXT("free"));
	const FName BuildableNoCollideFlag(TEXT("no_collide"));
}

ASHBuildable::ASHBuildable()
{
	bReplicates = true;
	SetReplicatingMovement(true);

	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	CollisionRoot = CreateDefaultSubobject<UBoxComponent>(TEXT("Collision"));
	CollisionRoot->SetupAttachment(RootComponent);
	CollisionRoot->SetCollisionProfileName(TEXT("BlockAll"));

	PieceMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("PieceMesh"));
	PieceMesh->SetupAttachment(RootComponent);
	PieceMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	PieceMesh->SetCanEverAffectNavigation(false);
}

void ASHBuildable::BeginPlay()
{
	Super::BeginPlay();
	RefreshBuildable();
}

void ASHBuildable::InitialiseBuildable(FName InPiece, UDataTable* InPieceTable, USHItemVisuals* InVisuals)
{
	if (!HasAuthority())
	{
		return;
	}

	Piece = InPiece;
	PieceTable = InPieceTable;
	Visuals = InVisuals;
	const FSHBuildPieceRow* Row = GetPieceRow();
	Health = SHBuildRules::InitialHealth(Row ? Row->MaxHealth : 100.f);
	RefreshBuildable();
	ForceNetUpdate();
}

bool ASHBuildable::RestoreSavedState(FName InPiece, float SavedHealth, bool bSavedDoorOpen, UDataTable* InPieceTable, USHItemVisuals* InVisuals)
{
	if (!HasAuthority() || InPiece.IsNone() || !InPieceTable)
	{
		return false;
	}

	const FSHBuildPieceRow* Row = InPieceTable->FindRow<FSHBuildPieceRow>(InPiece, TEXT("SHBuildableSave"), false);
	float NormalizedHealth = 0.f;
	if (!Row || !Row->Flags.Contains(BuildableFreeFlag)
		|| !FSHBuildableSaveRules::NormalizeHealth(SavedHealth, Row->MaxHealth, NormalizedHealth))
	{
		return false;
	}

	Piece = InPiece;
	PieceTable = InPieceTable;
	Visuals = InVisuals;
	Health = NormalizedHealth;
	bDoorOpen = FSHBuildableSaveRules::NormalizeDoorState(bSavedDoorOpen, Row->Flags.Contains(BuildableDoorFlag));
	RefreshBuildable();
	ForceNetUpdate();
	return true;
}

const FSHBuildPieceRow* ASHBuildable::GetPieceRow() const
{
	return PieceTable ? PieceTable->FindRow<FSHBuildPieceRow>(Piece, TEXT("SHBuildable"), false) : nullptr;
}

void ASHBuildable::RefreshBuildable()
{
	const FSHBuildPieceRow* Row = GetPieceRow();
	if (!Row || !CollisionRoot || !PieceMesh)
	{
		return;
	}

	const FVector Size = Row->SizeCm.IsNearlyZero() ? FVector(100.f, 100.f, 100.f) : Row->SizeCm;
	CollisionRoot->SetBoxExtent(Size * 0.5f);
	CollisionRoot->SetRelativeLocation(FVector(0.f, 0.f, Row->OffsetZCm));

	const bool bIsDoor = Row->Flags.Contains(BuildableDoorFlag);
	const bool bNoCollision = Row->Flags.Contains(BuildableNoCollideFlag);
	if (bNoCollision)
	{
		CollisionRoot->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	}
	else if (bIsDoor && bDoorOpen)
	{
		CollisionRoot->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
		CollisionRoot->SetCollisionResponseToAllChannels(ECR_Ignore);
		CollisionRoot->SetCollisionResponseToChannel(ECC_Visibility, ECR_Block);
	}
	else
	{
		CollisionRoot->SetCollisionProfileName(TEXT("BlockAll"));
		CollisionRoot->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	}

	UStaticMesh* Mesh = Visuals ? Visuals->LoadMesh(Piece) : nullptr;
	if (!Mesh || !(Visuals && Visuals->Find(Piece)))
	{
		Mesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
		PieceMesh->SetRelativeLocation(FVector(0.f, 0.f, Row->OffsetZCm));
		PieceMesh->SetRelativeScale3D(Size / 100.f);
	}
	else if (const FSHItemVisual* Visual = Visuals->Find(Piece))
	{
		PieceMesh->SetRelativeTransform(Visual->HandOffset);
	}
	PieceMesh->SetStaticMesh(Mesh);
	OnBuildableChanged.Broadcast(Health, bDoorOpen);
}

void ASHBuildable::OnRep_BuildableState()
{
	RefreshBuildable();
}

void ASHBuildable::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(ASHBuildable, Piece);
	DOREPLIFETIME(ASHBuildable, Health);
	DOREPLIFETIME(ASHBuildable, bDoorOpen);
	DOREPLIFETIME(ASHBuildable, PieceTable);
	DOREPLIFETIME(ASHBuildable, Visuals);
}

float ASHBuildable::TakeDamage(float DamageAmount, FDamageEvent const&, AController*, AActor*)
{
	if (!HasAuthority() || DamageAmount <= 0.f || !GetPieceRow())
	{
		return 0.f;
	}

	if (Health <= 0.f)
	{
		Health = SHBuildRules::InitialHealth(GetPieceRow()->MaxHealth);
	}
	const float PreviousHealth = Health;
	Health = SHBuildRules::ApplyDamage(Health, DamageAmount);
	if (Health <= 0.f)
	{
		Destroy();
		return PreviousHealth;
	}

	ForceNetUpdate();
	OnBuildableChanged.Broadcast(Health, bDoorOpen);
	return PreviousHealth - Health;
}

FText ASHBuildable::GetInteractionPrompt_Implementation(AActor*) const
{
	const FSHBuildPieceRow* Row = GetPieceRow();
	if (!Row || !Row->Flags.Contains(BuildableDoorFlag))
	{
		return FText::GetEmpty();
	}
	return bDoorOpen
		? NSLOCTEXT("SaltHorizon", "CloseBuildableDoor", "E — закрыть дверь")
		: NSLOCTEXT("SaltHorizon", "OpenBuildableDoor", "E — открыть дверь");
}

bool ASHBuildable::CanInteract_Implementation(AActor* Interactor) const
{
	const FSHBuildPieceRow* Row = GetPieceRow();
	const APawn* Pawn = Cast<APawn>(Interactor);
	if (!Pawn || !Row || !Row->Flags.Contains(BuildableDoorFlag))
	{
		return false;
	}

	FVector Eyes;
	FRotator Rotation;
	if (const AController* ViewController = Pawn->GetController())
	{
		ViewController->GetPlayerViewPoint(Eyes, Rotation);
	}
	else
	{
		Eyes = Pawn->GetPawnViewLocation();
		Rotation = Pawn->GetViewRotation();
	}

	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHBuildableDoor), false, Interactor);
	return GetWorld()->LineTraceSingleByChannel(Hit, Eyes, Eyes + Rotation.Vector() * 350.f, ECC_Visibility, Params)
		&& Hit.GetActor() == this;
}

void ASHBuildable::Interact_Implementation(AActor* Interactor)
{
	if (!HasAuthority() || !CanInteract_Implementation(Interactor))
	{
		return;
	}
	bDoorOpen = !bDoorOpen;
	RefreshBuildable();
	ForceNetUpdate();
}
