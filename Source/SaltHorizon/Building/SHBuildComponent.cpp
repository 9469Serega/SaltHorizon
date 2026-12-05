#include "Building/SHBuildComponent.h"
#include "Building/SHBuildable.h"
#include "Building/SHRaft.h"
#include "Building/SHBuildRules.h"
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
	const FName BuildFreeFlag(TEXT("free"));
	const FName BuildRaftOnlyFlag(TEXT("raft_only"));
	const FName BuildStairsFlag(TEXT("stairs"));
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
	const bool bFree = R->Flags.Contains(BuildFreeFlag);
	const bool bRaftOnly = R->Flags.Contains(BuildRaftOnlyFlag);
	const bool bStairs = R->Flags.Contains(BuildStairsFlag);
	const USHCraftingComponent* Crafting = GetOwner()->FindComponentByClass<USHCraftingComponent>();
	const bool bResearchUnlocked = SHCraftingRules::IsUnsetName(R->Research)
		|| (Crafting && Crafting->IsResearchUnlocked(R->Research));

	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHBuild), false, GetOwner());
	const bool bHit = GetWorld()->LineTraceSingleByChannel(Hit, Eyes, Eyes + Rot.Vector() * Reach, ECC_Visibility, Params);
	ASHRaft* Raft = bHit ? Cast<ASHRaft>(Hit.GetActor()) : nullptr;

	FTransform World = FTransform::Identity;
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
			if (bStairs)
			{
				P.Side = Turn;
			}
			else
			{
				P.Offset = FVector(Local.X - P.Cell.X * ASHRaft::CellSize, Local.Y - P.Cell.Y * ASHRaft::CellSize, 0.f);
				P.Yaw = Turn * 90.f + FMath::RoundToFloat((Rot.Yaw - RaftXf.Rotator().Yaw) / 15.f) * 15.f;
			}
			break;
		}
		World = Raft->PieceTransform(P) * RaftXf;
		bValid = Raft->CanPlace(P);
		TargetRaft = Raft;
	}
	else if (SHBuildRules::CanPlaceFreeWorld(bFree, bRaftOnly, bHit && Hit.ImpactNormal.Z >= 0.35f))
	{
		NewRaftLocation = Hit.ImpactPoint;
		NewRaftYaw = FMath::RoundToFloat(Rot.Yaw / 15.f) * 15.f + Turn * 90.f;
		World = FTransform(FRotator(0.f, NewRaftYaw, 0.f), NewRaftLocation);
		bValid = true;
	}
	else if (bHull && !bRaftOnly)
	{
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
		const FVector DefaultStairsSize(360.f, 90.f, 18.f);
		const FVector Size = bStairs ? DefaultStairsSize : (R->SizeCm.IsNearlyZero() ? FVector(200.f, 200.f, 20.f) : R->SizeCm);
		World = FTransform(World.GetRotation(), World.GetLocation() + FVector(0.f, 0.f, R->OffsetZCm), Size / 100.f);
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
		|| (!SHCraftingRules::IsUnsetName(R->Research) && (!Crafting || !Crafting->IsResearchUnlocked(R->Research)))
		|| !FMath::IsFinite(InNewRaftYaw)
		|| !FMath::IsFinite(InNewRaftLocation.X)
		|| !FMath::IsFinite(InNewRaftLocation.Y)
		|| !FMath::IsFinite(InNewRaftLocation.Z)
		|| !FMath::IsFinite(Piece.Yaw)
		|| !FMath::IsFinite(Piece.Offset.X)
		|| !FMath::IsFinite(Piece.Offset.Y)
		|| !FMath::IsFinite(Piece.Offset.Z)
		|| FMath::Abs(InNewRaftYaw) > 36000.f
		|| FMath::Abs(Piece.Yaw) > 36000.f
		|| FMath::Abs(Piece.Offset.X) > ASHRaft::CellSize * 0.5f + 1.f
		|| FMath::Abs(Piece.Offset.Y) > ASHRaft::CellSize * 0.5f + 1.f
		|| Piece.Side > 3
		|| Piece.Cell.Z < 0
		|| Piece.Cell.Z > 6)
	{
		return;
	}
	if (Raft)
	{
		FVector Eyes;
		FRotator ViewRotation;
		if (!Raft->HasAuthority() || !GetEyes(Eyes, ViewRotation))
		{
			return;
		}
		FHitResult RaftHit;
		FCollisionQueryParams RaftParams(SCENE_QUERY_STAT(SHBuildServerRaftPiece), false, GetOwner());
		const FVector PieceWorldLocation = Raft->GetActorTransform().TransformPosition(Raft->PieceTransform(Piece).GetLocation());
		const float PlacementSlack = ASHRaft::CellSize * 1.25f;
		if (!GetWorld()->LineTraceSingleByChannel(RaftHit, Eyes, Eyes + ViewRotation.Vector() * Reach, ECC_Visibility, RaftParams)
			|| RaftHit.GetActor() != Raft
			|| FVector::DistSquared(Eyes, RaftHit.ImpactPoint) > FMath::Square(Reach)
			|| FVector::DistSquared(PieceWorldLocation, RaftHit.ImpactPoint) > FMath::Square(PlacementSlack)
			|| FVector::DistSquared(Eyes, PieceWorldLocation) > FMath::Square(Reach + PlacementSlack))
		{
			return;
		}
		if (!Raft->CanPlace(Piece) || !Inv->RemoveItems(R->Cost))
		{
			return;
		}
		if (!Raft->AddPiece(Piece))
		{
			for (const TPair<FName, int32>& Cost : R->Cost)
			{
				const int32 Left = Inv->AddItem(Cost.Key, Cost.Value);
				if (Left > 0)
				{
					Inv->SpawnPickup(Cost.Key, Left);
				}
			}
		}
		return;
	}

	const bool bRaftOnly = R->Flags.Contains(BuildRaftOnlyFlag);
	if (SHBuildRules::CanPlaceFreeWorld(R->Flags.Contains(BuildFreeFlag), bRaftOnly, true))
	{
		FVector Eyes;
		FRotator Rotation;
		if (!GetEyes(Eyes, Rotation))
		{
			return;
		}
		FHitResult Hit;
		FCollisionQueryParams Params(SCENE_QUERY_STAT(SHBuildServerFree), false, GetOwner());
		const FVector End = Eyes + Rotation.Vector() * Reach;
		if (!GetWorld()->LineTraceSingleByChannel(Hit, Eyes, End, ECC_Visibility, Params)
			|| Cast<ASHRaft>(Hit.GetActor())
			|| Hit.ImpactNormal.Z < 0.35f
			|| FVector::DistSquared(Eyes, Hit.ImpactPoint) > FMath::Square(Reach))
		{
			return;
		}

		const FTransform Xf(FRotator(0.f, InNewRaftYaw, 0.f), Hit.ImpactPoint);
		UClass* BuildableClass = FreeBuildableClass ? FreeBuildableClass.Get() : ASHBuildable::StaticClass();
		ASHBuildable* Buildable = GetWorld()->SpawnActorDeferred<ASHBuildable>(BuildableClass, Xf, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
		if (!Buildable)
		{
			return;
		}
		Buildable->InitialiseBuildable(Piece.Piece, PieceTable, Visuals);
		Buildable->FinishSpawning(Xf);
		if (!Inv->RemoveItems(R->Cost))
		{
			Buildable->Destroy();
		}
		return;
	}

	if (bRaftOnly || !R->Flags.Contains(HullFlag))
	{
		return;
	}
	FVector Eyes;
	FRotator Rotation;
	const USHWaterSubsystem* Water = GetWorld()->GetSubsystem<USHWaterSubsystem>();
	if (!GetEyes(Eyes, Rotation) || !Water || !Water->HasSea())
	{
		return;
	}
	FVector ServerRaftLocation = Eyes + Rotation.Vector().GetSafeNormal2D() * 300.f;
	const float WaterZ = Water->GetWaterSurfaceZ(ServerRaftLocation);
	if (WaterZ == USHWaterSubsystem::NoWaterZ || FVector::Dist(Eyes, ServerRaftLocation) > Reach)
	{
		return;
	}
	ServerRaftLocation.Z = WaterZ + 18.f;
	if (FVector::DistSquared(ServerRaftLocation, InNewRaftLocation) > FMath::Square(500.f))
	{
		return;
	}
	FHitResult GroundHit;
	FCollisionQueryParams GroundParams(SCENE_QUERY_STAT(SHBuildServerRaft), false, GetOwner());
	if (GetWorld()->LineTraceSingleByChannel(GroundHit, Eyes, Eyes + Rotation.Vector() * Reach, ECC_Visibility, GroundParams)
		&& GroundHit.Location.Z > Water->GetWaterSurfaceZ(GroundHit.Location) + 30.f
		&& FVector::Dist(Eyes, GroundHit.Location) <= 350.f)
	{
		return;
	}
	FHitResult UnderRaftHit;
	const FVector ProbeStart = ServerRaftLocation + FVector(0.f, 0.f, 500.f);
	const FVector ProbeEnd = ServerRaftLocation - FVector(0.f, 0.f, 1000.f);
	if (GetWorld()->LineTraceSingleByChannel(UnderRaftHit, ProbeStart, ProbeEnd, ECC_Visibility, GroundParams)
		&& UnderRaftHit.ImpactPoint.Z > Water->GetWaterSurfaceZ(UnderRaftHit.ImpactPoint) + 30.f)
	{
		return;
	}

	UClass* RaftActorClass = RaftClass ? RaftClass.Get() : ASHRaft::StaticClass();
	const FTransform Xf(FRotator(0.f, InNewRaftYaw, 0.f), ServerRaftLocation);
	ASHRaft* NewRaft = GetWorld()->SpawnActorDeferred<ASHRaft>(RaftActorClass, Xf, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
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
	if (!NewRaft->AddPiece(First))
	{
		NewRaft->Destroy();
		return;
	}
	if (!Inv->RemoveItems(R->Cost))
	{
		NewRaft->Destroy();
	}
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
	FVector Eyes;
	FRotator ViewRotation;
	if (!Raft || !Raft->HasAuthority() || !GetOwner() || !GetEyes(Eyes, ViewRotation)
		|| FVector::Dist(Eyes, Raft->GetActorLocation()) > Reach + 300.f)
	{
		return;
	}
	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHBuildServerRemove), false, GetOwner());
	if (!GetWorld()->LineTraceSingleByChannel(Hit, Eyes, Eyes + ViewRotation.Vector() * Reach, ECC_Visibility, Params)
		|| Hit.GetActor() != Raft
		|| Raft->FindPieceIndex(Hit.GetComponent()) != Index)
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

ASHRaft* USHBuildComponent::DebugSpawnRaft(FVector Location, float Yaw, const TArray<FSHRaftPiece>& Pieces)
{
	UWorld* World = GetWorld();
	if (!World || !GetOwner() || !GetOwner()->HasAuthority() || !PieceTable)
	{
		return nullptr;
	}
	UClass* RaftActorClass = RaftClass ? RaftClass.Get() : ASHRaft::StaticClass();
	const FTransform Xf(FRotator(0.f, Yaw, 0.f), Location);
	ASHRaft* NewRaft = World->SpawnActorDeferred<ASHRaft>(RaftActorClass, Xf, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	if (!NewRaft)
	{
		return nullptr;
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
	if (!NewRaft->RestoreSavedState(Pieces, FVector::ZeroVector, NewRaft->DeckAboveWater))
	{
		NewRaft->Destroy();
		return nullptr;
	}
	UE_LOG(LogTemp, Display, TEXT("DebugSpawnRaft: %d of %d pieces kept"), NewRaft->GetPieces().Num(), Pieces.Num());
	return NewRaft;
}

ASHBuildable* USHBuildComponent::DebugSpawnFree(FName Piece, FVector Location, float Yaw)
{
	UWorld* World = GetWorld();
	if (!World || !GetOwner() || !GetOwner()->HasAuthority() || !PieceTable)
	{
		return nullptr;
	}
	const FTransform Xf(FRotator(0.f, Yaw, 0.f), Location);
	UClass* BuildableClass = FreeBuildableClass ? FreeBuildableClass.Get() : ASHBuildable::StaticClass();
	ASHBuildable* Buildable = World->SpawnActorDeferred<ASHBuildable>(BuildableClass, Xf, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	if (!Buildable)
	{
		return nullptr;
	}
	Buildable->InitialiseBuildable(Piece, PieceTable, Visuals);
	Buildable->FinishSpawning(Xf);
	return Buildable;
}
