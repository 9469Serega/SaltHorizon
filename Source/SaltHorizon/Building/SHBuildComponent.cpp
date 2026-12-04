#include "Building/SHBuildComponent.h"
#include "Inventory/SHCraftingComponent.h"
#include "Inventory/SHCraftingRules.h"
#include "Inventory/SHInventoryComponent.h"
#include "Items/SHItemVisuals.h"
#include "World/SHWaterSubsystem.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DataTable.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/Controller.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "CollisionQueryParams.h"

namespace
{
	const FName HullFlag(TEXT("hull"));
}

USHBuildComponent::USHBuildComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	SetIsReplicatedByDefault(true);
}

void USHBuildComponent::BeginPlay()
{
	Super::BeginPlay();
	if (Menu.IsEmpty() && PieceTable)
	{
		TArray<TPair<int32, FName>> Ordered;
		for (const TPair<FName, uint8*>& Pair : PieceTable->GetRowMap())
		{
			const FSHBuildPieceRow* R = reinterpret_cast<const FSHBuildPieceRow*>(Pair.Value);
			Ordered.Add(TPair<int32, FName>(R ? R->MenuOrder : 999, Pair.Key));
		}
		Ordered.Sort([](const TPair<int32, FName>& A, const TPair<int32, FName>& B) { return A.Key < B.Key; });
		for (const TPair<int32, FName>& P : Ordered)
		{
			Menu.Add(P.Value);
		}
	}
	// Start with a foundation if there is one.
	const int32 Foundation = Menu.IndexOfByKey(FName(TEXT("foundation")));
	MenuIndex = Foundation != INDEX_NONE ? Foundation : 0;
}

const FSHBuildPieceRow* USHBuildComponent::Row(FName Piece) const
{
	return PieceTable ? PieceTable->FindRow<FSHBuildPieceRow>(Piece, TEXT("SHBuild"), false) : nullptr;
}

bool USHBuildComponent::GetEyes(FVector& Out, FRotator& Rot) const
{
	const APawn* Pawn = Cast<APawn>(GetOwner());
	if (!Pawn)
	{
		return false;
	}
	if (const AController* C = Pawn->GetController())
	{
		C->GetPlayerViewPoint(Out, Rot);
	}
	else
	{
		Out = Pawn->GetPawnViewLocation();
		Rot = Pawn->GetViewRotation();
	}
	return true;
}

// ---------------------------------------------------------------- mode and menu

void USHBuildComponent::ToggleBuildMode()
{
	bBuildMode = !bBuildMode;
	SetGhostVisible(bBuildMode);
	OnBuildModeChanged.Broadcast(bBuildMode, GetSelectedPiece());
}

void USHBuildComponent::SelectPiece(FName Piece)
{
	const int32 I = Menu.IndexOfByKey(Piece);
	if (I != INDEX_NONE)
	{
		MenuIndex = I;
		OnBuildModeChanged.Broadcast(bBuildMode, GetSelectedPiece());
	}
}

void USHBuildComponent::CyclePiece(int32 Direction)
{
	if (Menu.IsEmpty() || Direction == 0)
	{
		return;
	}
	MenuIndex = (MenuIndex + (Direction > 0 ? 1 : -1) + Menu.Num()) % Menu.Num();
	OnBuildModeChanged.Broadcast(bBuildMode, GetSelectedPiece());
}

void USHBuildComponent::Rotate()
{
	Turn = (Turn + 1) % 4;
}

// ---------------------------------------------------------------- ghost

void USHBuildComponent::SetGhostVisible(bool bVisible)
{
	if (bVisible && !Ghost)
	{
		Ghost = NewObject<UStaticMeshComponent>(GetOwner(), TEXT("BuildGhost"));
		Ghost->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Ghost->SetCastShadow(false);
		Ghost->SetUsingAbsoluteLocation(true);
		Ghost->SetUsingAbsoluteRotation(true);
		Ghost->SetUsingAbsoluteScale(true);
		Ghost->SetupAttachment(GetOwner()->GetRootComponent());
		Ghost->RegisterComponent();
		if (GhostMaterial)
		{
			GhostMID = UMaterialInstanceDynamic::Create(GhostMaterial, this);
		}
	}
	if (Ghost)
	{
		Ghost->SetVisibility(bVisible);
	}
}

void USHBuildComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	const APawn* Pawn = Cast<APawn>(GetOwner());
	if (bBuildMode && Pawn && Pawn->IsLocallyControlled())
	{
		UpdateGhost();
	}
}

void USHBuildComponent::UpdateGhost()
{
	bValid = false;
	TargetRaft = nullptr;
	const FName PieceName = GetSelectedPiece();
	const FSHBuildPieceRow* R = Row(PieceName);
	FVector Eyes;
	FRotator Rot;
	if (!R || !Ghost || !GetEyes(Eyes, Rot))
	{
		return;
	}
	const bool bHull = R->Flags.Contains(HullFlag);
	const USHCraftingComponent* Crafting = GetOwner()->FindComponentByClass<USHCraftingComponent>();
	const bool bResearchUnlocked = SHCraftingRules::IsUnsetName(R->Research)
		|| (Crafting && Crafting->IsResearchUnlocked(R->Research));

	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHBuild), false, GetOwner());
	const bool bHit = GetWorld()->LineTraceSingleByChannel(Hit, Eyes, Eyes + Rot.Vector() * Reach, ECC_Visibility, Params);
	ASHRaft* Raft = bHit ? Cast<ASHRaft>(Hit.GetActor()) : nullptr;

	FTransform World;
	FSHRaftPiece P;
	P.Piece = PieceName;
	if (Raft)
	{
		const FTransform RaftXf = Raft->GetActorTransform();
		const FVector Local = RaftXf.InverseTransformPosition(Hit.ImpactPoint);
		const FVector LocalN = RaftXf.InverseTransformVector(Hit.ImpactNormal);
		switch (R->Slot)
		{
		case ESHBuildSlot::Floor:
			// Side faces and the deck: the cell the normal points into (same level for hulls).
			P.Cell = ASHRaft::CellAt(Local + LocalN * (ASHRaft::CellSize * 0.5f));
			if (bHull)
			{
				P.Cell.Z = 0;
			}
			P.Side = Turn;
			break;
		case ESHBuildSlot::Edge:
			P.Cell = ASHRaft::CellAt(Local - LocalN * 5.f);
			P.Side = ASHRaft::NearestSide(Local, P.Cell);
			break;
		default:
			P.Cell = ASHRaft::CellAt(Local - LocalN * 5.f);
			P.Offset = FVector(Local.X - P.Cell.X * ASHRaft::CellSize, Local.Y - P.Cell.Y * ASHRaft::CellSize, 0.f);
			P.Yaw = Turn * 90.f + FMath::RoundToFloat((Rot.Yaw - RaftXf.Rotator().Yaw) / 15.f) * 15.f;
			break;
		}
		World = Raft->PieceTransform(P) * RaftXf;
		bValid = Raft->CanPlace(P);
		TargetRaft = Raft;
	}
	else if (bHull)
	{
		// A new raft on open water in front of the player.
		const USHWaterSubsystem* Water = GetWorld()->GetSubsystem<USHWaterSubsystem>();
		if (Water && Water->HasSea())
		{
			FVector Spot = Eyes + Rot.Vector().GetSafeNormal2D() * 300.f;
			Spot.Z = Water->GetWaterSurfaceZ(Spot) + 18.f;
			NewRaftLocation = Spot;
			NewRaftYaw = FMath::RoundToFloat(Rot.Yaw / 15.f) * 15.f + Turn * 90.f;
			World = FTransform(FRotator(0.f, NewRaftYaw, 0.f), Spot);
			bValid = !bHit || Hit.Location.Z <= Water->GetWaterSurfaceZ(Hit.Location) + 30.f || FVector::Dist(Eyes, Hit.Location) > 350.f;
		}
	}
	TargetPiece = P;

	// Inventory cost.
	if (const USHInventoryComponent* Inv = GetOwner()->FindComponentByClass<USHInventoryComponent>())
	{
		bValid = bValid && Inv->HasItems(R->Cost) && bResearchUnlocked;
	}
	else
	{
		bValid = false;
	}

	UStaticMesh* Mesh = Visuals ? Visuals->LoadMesh(PieceName) : nullptr;
	if (!Mesh || !(Visuals && Visuals->Find(PieceName)))
	{
		Mesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
		const FVector Size = R->SizeCm.IsNearlyZero() ? FVector(200.f, 200.f, 20.f) : R->SizeCm;
		World = FTransform(World.GetRotation(), World.GetLocation() + FVector(0, 0, R->OffsetZCm), Size / 100.f);
	}
	Ghost->SetStaticMesh(Mesh);
	Ghost->SetWorldTransform(World);
	Ghost->SetVisibility(!World.Equals(FTransform::Identity));
	if (GhostMID)
	{
		GhostMID->SetScalarParameterValue(TEXT("Valid"), bValid ? 1.f : 0.f);
		for (int32 i = 0; i < Ghost->GetNumMaterials(); ++i)
		{
			Ghost->SetMaterial(i, GhostMID);
		}
	}
}

// ---------------------------------------------------------------- place / remove

void USHBuildComponent::TryPlace()
{
	if (!bBuildMode || !bValid)
	{
		return;
	}
	ServerPlace(TargetRaft.Get(), TargetPiece, NewRaftLocation, NewRaftYaw);
}

void USHBuildComponent::ServerPlace_Implementation(ASHRaft* Raft, FSHRaftPiece Piece, FVector InNewRaftLocation, float InNewRaftYaw)
{
	const FSHBuildPieceRow* R = Row(Piece.Piece);
	AActor* OwnerActor = GetOwner();
	USHInventoryComponent* Inv = OwnerActor ? OwnerActor->FindComponentByClass<USHInventoryComponent>() : nullptr;
	USHCraftingComponent* Crafting = OwnerActor ? OwnerActor->FindComponentByClass<USHCraftingComponent>() : nullptr;
	if (!R || !Inv || !Inv->HasItems(R->Cost)
		|| (!SHCraftingRules::IsUnsetName(R->Research) && (!Crafting || !Crafting->IsResearchUnlocked(R->Research))))
	{
		return;
	}
	const FVector Me = GetOwner()->GetActorLocation();
	if (Raft)
	{
		if (FVector::Dist(Me, Raft->GetActorTransform().TransformPosition(Raft->PieceTransform(Piece).GetLocation())) > Reach + 300.f)
		{
			return;
		}
		if (!Raft->CanPlace(Piece) || !Inv->RemoveItems(R->Cost))
		{
			return;
		}
		Raft->AddPiece(Piece);
		return;
	}
	// New raft: only hull pieces, near the player.
	if (!R->Flags.Contains(HullFlag) || FVector::Dist(Me, InNewRaftLocation) > Reach + 300.f || !Inv->RemoveItems(R->Cost))
	{
		return;
	}
	UClass* Class = RaftClass ? RaftClass.Get() : ASHRaft::StaticClass();
	const FTransform Xf(FRotator(0.f, InNewRaftYaw, 0.f), InNewRaftLocation);
	ASHRaft* NewRaft = GetWorld()->SpawnActorDeferred<ASHRaft>(Class, Xf, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	if (!NewRaft)
	{
		return;
	}
	if (!NewRaft->PieceTable)
	{
		NewRaft->PieceTable = PieceTable;
	}
	if (!NewRaft->Visuals)
	{
		NewRaft->Visuals = Visuals;
	}
	NewRaft->FinishSpawning(Xf);
	FSHRaftPiece First = Piece;
	First.Cell = FIntVector::ZeroValue;
	NewRaft->AddPiece(First);
}

void USHBuildComponent::TryRemove()
{
	FVector Eyes;
	FRotator Rot;
	if (!bBuildMode || !GetEyes(Eyes, Rot))
	{
		return;
	}
	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHBuildRemove), false, GetOwner());
	if (!GetWorld()->LineTraceSingleByChannel(Hit, Eyes, Eyes + Rot.Vector() * Reach, ECC_Visibility, Params))
	{
		return;
	}
	if (ASHRaft* Raft = Cast<ASHRaft>(Hit.GetActor()))
	{
		const int32 Index = Raft->FindPieceIndex(Hit.GetComponent());
		if (Index != INDEX_NONE)
		{
			ServerRemove(Raft, Index);
		}
	}
}

void USHBuildComponent::ServerRemove_Implementation(ASHRaft* Raft, int32 Index)
{
	if (!Raft || FVector::Dist(GetOwner()->GetActorLocation(), Raft->GetActorLocation()) > 4000.f)
	{
		return;
	}
	const TArray<FSHRaftPiece> Pieces = Raft->GetPieces();
	if (!Pieces.IsValidIndex(Index))
	{
		return;
	}
	const FSHBuildPieceRow* R = Row(Pieces[Index].Piece);
	if (!Raft->RemovePieceAt(Index))
	{
		return;
	}
	USHInventoryComponent* Inv = GetOwner()->FindComponentByClass<USHInventoryComponent>();
	if (R && Inv)
	{
		for (const TPair<FName, int32>& C : R->Cost)
		{
			const int32 Back = (C.Value + 1) / 2;
			const int32 Left = Inv->AddItem(C.Key, Back);
			if (Left > 0)
			{
				Inv->SpawnPickup(C.Key, Left);
			}
		}
	}
}
