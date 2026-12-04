#include "Building/SHRaft.h"
#include "World/SHWaterSubsystem.h"
#include "World/SHBuoyancyComponent.h"
#include "Building/SHBuildRules.h"
#include "Items/SHItemVisuals.h"
#include "Save/SHRaftSaveRules.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/Controller.h"
#include "Engine/DamageEvents.h"
#include "CollisionQueryParams.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DataTable.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Net/UnrealNetwork.h"

namespace
{
	const FName AnchorPiece(TEXT("anchor"));
	const FName RaftHullFlag(TEXT("hull"));
	const FName RaftFreeFlag(TEXT("free"));
	const FName RaftOnlyPieceFlag(TEXT("raft_only"));
	const FName RaftStairsFlag(TEXT("stairs"));
	const FName RaftDoorFlag(TEXT("door"));
	const FName RaftNoCollideFlag(TEXT("no_collide"));
	const FIntVector Dir4[4] = { FIntVector(1, 0, 0), FIntVector(0, 1, 0), FIntVector(-1, 0, 0), FIntVector(0, -1, 0) };
}

ASHRaft::ASHRaft()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	SetReplicatingMovement(true);
	bAlwaysRelevant = false;
	SetNetCullDistanceSquared(FMath::Square(40000.f));
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Movable);

	BuoyancyComponent = CreateDefaultSubobject<USHBuoyancyComponent>(TEXT("Buoyancy"));
	BuoyancyComponent->bFollowSurfaceKinematically = true;
	BuoyancyComponent->MaxTiltDegrees = 12.f;
}

void ASHRaft::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(ASHRaft, Drift);
	DOREPLIFETIME(ASHRaft, DeckAboveWater);
	DOREPLIFETIME(ASHRaft, Pieces);
}

void ASHRaft::BeginPlay()
{
	Super::BeginPlay();
	UpdateBuoyancyPontoons();
	RebuildMeshes();
}

// ---------------------------------------------------------------- grid math

FIntVector ASHRaft::CellAt(const FVector& L)
{
	return FIntVector(FMath::RoundToInt(L.X / CellSize), FMath::RoundToInt(L.Y / CellSize), FMath::Max(0, FMath::FloorToInt((L.Z + 60.f) / LevelHeight)));
}

uint8 ASHRaft::NearestSide(const FVector& L, const FIntVector& Cell)
{
	const float Dx = L.X - Cell.X * CellSize;
	const float Dy = L.Y - Cell.Y * CellSize;
	if (FMath::Abs(Dx) >= FMath::Abs(Dy))
	{
		return Dx >= 0.f ? 0 : 2;
	}
	return Dy >= 0.f ? 1 : 3;
}

void ASHRaft::NormaliseEdge(FIntVector& Cell, uint8& Side)
{
	if (Side == 2)
	{
		Cell.X -= 1;
		Side = 0;
	}
	else if (Side == 3)
	{
		Cell.Y -= 1;
		Side = 1;
	}
}

FSHPieceInfo ASHRaft::GetInfo(FName Piece) const
{
	FSHPieceInfo Info;
	if (const FSHBuildPieceRow* Row = PieceTable ? PieceTable->FindRow<FSHBuildPieceRow>(Piece, TEXT("SHRaft"), false) : nullptr)
	{
		Info.Slot = Row->Slot;
		Info.bHull = Row->Flags.Contains(RaftHullFlag);
		Info.bFree = Row->Flags.Contains(RaftFreeFlag);
		Info.bRaftOnly = Row->Flags.Contains(RaftOnlyPieceFlag);
		Info.bStairs = Row->Flags.Contains(RaftStairsFlag);
		Info.bDoor = Row->Flags.Contains(RaftDoorFlag);
	}
	return Info;
}

bool ASHRaft::CanPlaceRule(const TArray<FSHRaftPiece>& Existing, const FSHRaftPiece& N, TFunctionRef<FSHPieceInfo(FName)> Info)
{
	const FSHPieceInfo NI = Info(N.Piece);
	if (N.Piece.IsNone() || N.Side > 3 || N.Cell.Z < 0 || N.Cell.Z > 6)
	{
		return false;
	}
	auto FloorAt = [&](const FIntVector& C) -> const FSHRaftPiece*
	{
		for (const FSHRaftPiece& P : Existing)
		{
			if (P.Cell == C && Info(P.Piece).Slot == ESHBuildSlot::Floor)
			{
				return &P;
			}
		}
		return nullptr;
	};
	auto EdgeAt = [&](FIntVector C, uint8 S) -> bool
	{
		NormaliseEdge(C, S);
		for (const FSHRaftPiece& P : Existing)
		{
			if (P.Cell == C && P.Side == S && Info(P.Piece).Slot == ESHBuildSlot::Edge)
			{
				return true;
			}
		}
		return false;
	};

	if (NI.bStairs)
	{
		if (!FloorAt(N.Cell))
		{
			return false;
		}
		for (const FSHRaftPiece& ExistingPiece : Existing)
		{
			if (Info(ExistingPiece.Piece).bStairs && ExistingPiece.Cell == N.Cell && ExistingPiece.Side == N.Side)
			{
				return false;
			}
		}
		const FIntVector UpperCell = N.Cell + Dir4[N.Side % 4] + FIntVector(0, 0, 1);
		return FloorAt(UpperCell) != nullptr;
	}

	switch (NI.Slot)
	{
	case ESHBuildSlot::Floor:
	{
		if (FloorAt(N.Cell))
		{
			return false;
		}
		bool bAnyFloor = false;
		for (const FSHRaftPiece& P : Existing)
		{
			bAnyFloor |= Info(P.Piece).Slot == ESHBuildSlot::Floor;
		}
		if (N.Cell.Z == 0)
		{
			// On the water only hull pieces (foundations), joined side by side.
			if (!NI.bHull)
			{
				return false;
			}
			if (!bAnyFloor)
			{
				return true;
			}
			for (const FIntVector& D : Dir4)
			{
				if (const FSHRaftPiece* F = FloorAt(N.Cell + D))
				{
					if (F->Cell.Z == 0)
					{
						return true;
					}
				}
			}
			return false;
		}
		// Upper floors and roofs: next to another floor on this level, or on walls below.
		for (const FIntVector& D : Dir4)
		{
			if (FloorAt(N.Cell + D))
			{
				return true;
			}
		}
		const FIntVector Below(N.Cell.X, N.Cell.Y, N.Cell.Z - 1);
		for (uint8 S = 0; S < 4; ++S)
		{
			if (EdgeAt(Below, S))
			{
				return true;
			}
		}
		return false;
	}
	case ESHBuildSlot::Edge:
	{
		FIntVector C = N.Cell;
		uint8 S = N.Side;
		NormaliseEdge(C, S);
		if (EdgeAt(C, S))
		{
			return false;
		}
		const FIntVector Other = C + Dir4[S];
		return FloorAt(C) != nullptr || FloorAt(Other) != nullptr;
	}
	case ESHBuildSlot::Object:
	default:
	{
		if (!FloorAt(N.Cell))
		{
			return false;
		}
		int32 Objects = 0;
		for (const FSHRaftPiece& P : Existing)
		{
			const FSHPieceInfo ExistingInfo = Info(P.Piece);
			Objects += (P.Cell == N.Cell && ExistingInfo.Slot == ESHBuildSlot::Object && !ExistingInfo.bStairs) ? 1 : 0;
		}
		return Objects < 4;
	}
	}
}

bool ASHRaft::CanPlace(const FSHRaftPiece& NewPiece) const
{
	return CanPlaceRule(Pieces, NewPiece, [this](FName P) { return GetInfo(P); });
}

bool ASHRaft::AddPiece(const FSHRaftPiece& NewPiece)
{
	if (!HasAuthority() || !CanPlace(NewPiece))
	{
		return false;
	}
	FSHRaftPiece P = NewPiece;
	const FSHBuildPieceRow* Row = PieceTable ? PieceTable->FindRow<FSHBuildPieceRow>(P.Piece, TEXT("SHRaft"), false) : nullptr;
	P.Health = SHBuildRules::InitialHealth(Row ? Row->MaxHealth : 100.f);
	P.bDoorOpen = false;
	if (GetInfo(P.Piece).Slot == ESHBuildSlot::Edge)
	{
		NormaliseEdge(P.Cell, P.Side);
	}
	Pieces.Add(P);
	UpdateBuoyancyPontoons();
	bAnchored = Pieces.ContainsByPredicate([](const FSHRaftPiece& X) { return X.Piece == AnchorPiece; });
	RebuildMeshes();
	ForceNetUpdate();
	return true;
}

bool ASHRaft::RemovePieceAt(int32 Index)
{
	if (!HasAuthority() || !Pieces.IsValidIndex(Index))
	{
		return false;
	}
	Pieces.RemoveAt(Index);
	UpdateBuoyancyPontoons();
	bAnchored = Pieces.ContainsByPredicate([](const FSHRaftPiece& X) { return X.Piece == AnchorPiece; });
	if (!Pieces.ContainsByPredicate([this](const FSHRaftPiece& X) { return GetInfo(X.Piece).Slot == ESHBuildSlot::Floor; }))
	{
		Destroy();
		return true;
	}
	RebuildMeshes();
	ForceNetUpdate();
	return true;
}

bool ASHRaft::RestoreSavedState(const TArray<FSHRaftPiece>& SavedPieces, const FVector& SavedDrift, float SavedDeckAboveWater)
{
	if (!HasAuthority() || !PieceTable || SavedPieces.Num() > FSHRaftSaveRules::MaxRaftPieces)
	{
		return false;
	}

	TArray<FSHRaftPiece> RestoredPieces;
	RestoredPieces.Reserve(SavedPieces.Num());
	for (const FSHRaftPiece& SavedPiece : SavedPieces)
	{
		if (!FSHRaftSaveRules::IsSafeCell(SavedPiece.Cell) || SavedPiece.Side > 3)
		{
			continue;
		}

		const FSHBuildPieceRow* Row = PieceTable->FindRow<FSHBuildPieceRow>(SavedPiece.Piece, TEXT("SHRaftSave"), false);
		if (!Row)
		{
			continue;
		}

		FSHRaftPiece Candidate = FSHRaftSaveRules::NormalizePiece(
			SavedPiece, Row->MaxHealth, Row->Flags.Contains(RaftDoorFlag));
		FSHPieceInfo Info = GetInfo(Candidate.Piece);
		if (Info.Slot == ESHBuildSlot::Edge)
		{
			NormaliseEdge(Candidate.Cell, Candidate.Side);
			if (!FSHRaftSaveRules::IsSafeCell(Candidate.Cell))
			{
				continue;
			}
		}

		if (!CanPlaceRule(RestoredPieces, Candidate, [this](FName PieceName) { return GetInfo(PieceName); }))
		{
			continue;
		}
		RestoredPieces.Add(Candidate);
	}

	const bool bHasFloor = RestoredPieces.ContainsByPredicate([this](const FSHRaftPiece& Piece)
	{
		return GetInfo(Piece.Piece).Slot == ESHBuildSlot::Floor;
	});
	if (!bHasFloor)
	{
		return false;
	}

	Pieces = MoveTemp(RestoredPieces);
	Drift = FSHRaftSaveRules::NormalizeDrift(SavedDrift);
	DeckAboveWater = FSHRaftSaveRules::NormalizeDeckAboveWater(SavedDeckAboveWater);
	UpdateBuoyancyPontoons();
	bAnchored = Pieces.ContainsByPredicate([](const FSHRaftPiece& Piece) { return Piece.Piece == AnchorPiece; });
	RebuildMeshes();
	ForceNetUpdate();
	return true;
}

// ---------------------------------------------------------------- meshes

FTransform ASHRaft::PieceTransform(const FSHRaftPiece& P) const
{
	const FVector Centre(P.Cell.X * CellSize, P.Cell.Y * CellSize, P.Cell.Z * LevelHeight);
	if (GetInfo(P.Piece).bStairs)
	{
		const FIntVector GridDirection = Dir4[P.Side % 4];
		const FVector Start = Centre;
		const FVector End = Centre + FVector(GridDirection.X * CellSize, GridDirection.Y * CellSize, LevelHeight);
		const FVector RampDirection = End - Start;
		return FTransform(FRotationMatrix::MakeFromX(RampDirection).Rotator(), (Start + End) * 0.5f);
	}
	switch (GetInfo(P.Piece).Slot)
	{
	case ESHBuildSlot::Edge:
	{
		const FVector Out = P.Side == 0 ? FVector(1, 0, 0) : FVector(0, 1, 0);
		// Edge meshes run along their X axis: a wall on the +X side runs along Y.
		return FTransform(FRotator(0.f, P.Side == 0 ? 90.f : 0.f, 0.f), Centre + Out * CellSize * 0.5f);
	}
	case ESHBuildSlot::Object:
		return FTransform(FRotator(0.f, P.Yaw, 0.f), Centre + FVector(P.Offset.X, P.Offset.Y, 0.f));
	case ESHBuildSlot::Floor:
	default:
		return FTransform(FRotator(0.f, P.Side * 90.f, 0.f), Centre);
	}
}

int32 ASHRaft::FindPieceIndex(const UPrimitiveComponent* Component) const
{
	for (int32 i = 0; i < PieceMeshes.Num(); ++i)
	{
		if (PieceMeshes[i] == Component)
		{
			return i;
		}
	}
	return INDEX_NONE;
}

void ASHRaft::RebuildMeshes()
{
	for (UStaticMeshComponent* C : PieceMeshes)
	{
		if (C)
		{
			C->DestroyComponent();
		}
	}
	PieceMeshes.Reset();

	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	for (const FSHRaftPiece& P : Pieces)
	{
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
		C->SetMobility(EComponentMobility::Movable);
		C->SetupAttachment(RootComponent);
		C->SetCollisionProfileName(TEXT("BlockAll"));
		C->SetCanEverAffectNavigation(false);
		FTransform Xf = PieceTransform(P);
		const FSHBuildPieceRow* Row = PieceTable ? PieceTable->FindRow<FSHBuildPieceRow>(P.Piece, TEXT("SHRaft"), false) : nullptr;
		const FSHPieceInfo Info = GetInfo(P.Piece);
		if (Row && Row->Flags.Contains(RaftNoCollideFlag))
		{
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		}
		else if (Info.bDoor && P.bDoorOpen)
		{
			C->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
			C->SetCollisionResponseToAllChannels(ECR_Ignore);
			C->SetCollisionResponseToChannel(ECC_Visibility, ECR_Block);
		}

		UStaticMesh* PieceMesh = Visuals ? Visuals->LoadMesh(P.Piece) : nullptr;
		const bool bFound = Visuals && Visuals->Find(P.Piece);
		if (!bFound || !PieceMesh)
		{
			// No model yet: a box of the piece's collision size.
			PieceMesh = Cube;
			if (Row)
			{
				const FVector DefaultStairsSize(360.f, 90.f, 18.f);
				const FVector Size = Info.bStairs ? DefaultStairsSize : (Row->SizeCm.IsNearlyZero() ? FVector(CellSize, CellSize, 20.f) : Row->SizeCm);
				Xf.SetScale3D(Size / 100.f);
				Xf.AddToTranslation(FVector(0.f, 0.f, Row->OffsetZCm));
			}
		}
		else if (const FSHItemVisual* Visual = Visuals->Find(P.Piece))
		{
			Xf = Visual->HandOffset * Xf; // per-model fine offset
		}
		C->SetStaticMesh(PieceMesh);
		C->SetRelativeTransform(Xf);
		C->RegisterComponent();
		PieceMeshes.Add(C);
	}
	OnRaftChanged.Broadcast();
}

void ASHRaft::OnRep_Pieces()
{
	UpdateBuoyancyPontoons();
	bAnchored = Pieces.ContainsByPredicate([](const FSHRaftPiece& X) { return X.Piece == AnchorPiece; });
	RebuildMeshes();
}

void ASHRaft::OnRep_DeckAboveWater()
{
	UpdateBuoyancyPontoons();
}

void ASHRaft::UpdateBuoyancyPontoons()
{
	if (!BuoyancyComponent)
	{
		return;
	}

	int32 MinX = 0;
	int32 MaxX = 0;
	int32 MinY = 0;
	int32 MaxY = 0;
	bool bFoundFloor = false;
	for (const FSHRaftPiece& RaftPiece : Pieces)
	{
		if (GetInfo(RaftPiece.Piece).Slot != ESHBuildSlot::Floor)
		{
			continue;
		}
		if (!bFoundFloor)
		{
			MinX = MaxX = RaftPiece.Cell.X;
			MinY = MaxY = RaftPiece.Cell.Y;
			bFoundFloor = true;
		}
		else
		{
			MinX = FMath::Min(MinX, RaftPiece.Cell.X);
			MaxX = FMath::Max(MaxX, RaftPiece.Cell.X);
			MinY = FMath::Min(MinY, RaftPiece.Cell.Y);
			MaxY = FMath::Max(MaxY, RaftPiece.Cell.Y);
		}
	}
	if (!bFoundFloor)
	{
		MinX = MinY = -1;
		MaxX = MaxY = 1;
	}

	const float Left = MinX * CellSize - CellSize * 0.5f;
	const float Right = MaxX * CellSize + CellSize * 0.5f;
	const float Back = MinY * CellSize - CellSize * 0.5f;
	const float Front = MaxY * CellSize + CellSize * 0.5f;
	BuoyancyComponent->SurfaceOffset = DeckAboveWater;
	BuoyancyComponent->Pontoons.Reset();

	const FVector Offsets[4] =
	{
		FVector(Left, Back, 0.f),
		FVector(Left, Front, 0.f),
		FVector(Right, Back, 0.f),
		FVector(Right, Front, 0.f)
	};
	for (const FVector& Offset : Offsets)
	{
		FSHPontoon Pontoon;
		Pontoon.Offset = Offset;
		Pontoon.Radius = 60.f;
		BuoyancyComponent->Pontoons.Add(Pontoon);
	}
}

void ASHRaft::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!HasAuthority())
	{
		return;
	}
	const USHWaterSubsystem* Water = GetWorld()->GetSubsystem<USHWaterSubsystem>();
	if (!Water || !Water->HasSea())
	{
		return;
	}
	if (!bAnchored)
	{
		AddActorWorldOffset(Drift * DeltaSeconds, false, nullptr, ETeleportType::None);
	}
	if (BuoyancyComponent)
	{
		BuoyancyComponent->SurfaceOffset = DeckAboveWater;
	}
}

float ASHRaft::TakeDamage(float DamageAmount, FDamageEvent const& DamageEvent, AController*, AActor*)
{
	if (!HasAuthority() || DamageAmount <= 0.f || !DamageEvent.IsOfType(FPointDamageEvent::ClassID))
	{
		return 0.f;
	}
	const FPointDamageEvent* PointDamage = static_cast<const FPointDamageEvent*>(&DamageEvent);
	const int32 Index = FindPieceIndex(PointDamage->HitInfo.GetComponent());
	return DamagePiece(Index, DamageAmount);
}

float ASHRaft::DamagePiece(int32 Index, float Damage)
{
	if (!HasAuthority() || !Pieces.IsValidIndex(Index) || Damage <= 0.f)
	{
		return 0.f;
	}
	FSHRaftPiece& RaftPiece = Pieces[Index];
	const FSHBuildPieceRow* Row = PieceTable ? PieceTable->FindRow<FSHBuildPieceRow>(RaftPiece.Piece, TEXT("SHRaftDamage"), false) : nullptr;
	if (RaftPiece.Health <= 0.f)
	{
		RaftPiece.Health = SHBuildRules::InitialHealth(Row ? Row->MaxHealth : 100.f);
	}
	const float PreviousHealth = RaftPiece.Health;
	RaftPiece.Health = SHBuildRules::ApplyDamage(RaftPiece.Health, Damage);
	const float AppliedDamage = PreviousHealth - RaftPiece.Health;
	if (RaftPiece.Health <= 0.f)
	{
		RemovePieceAt(Index);
	}
	else
	{
		ForceNetUpdate();
		OnRaftChanged.Broadcast();
	}
	return AppliedDamage;
}

bool ASHRaft::FindDoorPieceUnderCrosshair(AActor* Interactor, int32& OutIndex) const
{
	const APawn* Pawn = Cast<APawn>(Interactor);
	if (!Pawn)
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
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHRaftDoor), false, Interactor);
	if (!GetWorld()->LineTraceSingleByChannel(Hit, Eyes, Eyes + Rotation.Vector() * 350.f, ECC_Visibility, Params) || Hit.GetActor() != this)
	{
		return false;
	}
	OutIndex = FindPieceIndex(Hit.GetComponent());
	return Pieces.IsValidIndex(OutIndex) && GetInfo(Pieces[OutIndex].Piece).bDoor;
}

FText ASHRaft::GetInteractionPrompt_Implementation(AActor* Interactor) const
{
	int32 Index = INDEX_NONE;
	if (!FindDoorPieceUnderCrosshair(Interactor, Index))
	{
		return FText::GetEmpty();
	}
	return Pieces[Index].bDoorOpen
		? NSLOCTEXT("SaltHorizon", "CloseRaftDoor", "E — закрыть дверь")
		: NSLOCTEXT("SaltHorizon", "OpenRaftDoor", "E — открыть дверь");
}

bool ASHRaft::CanInteract_Implementation(AActor* Interactor) const
{
	int32 Index = INDEX_NONE;
	return IsValid(Interactor) && FindDoorPieceUnderCrosshair(Interactor, Index);
}

void ASHRaft::Interact_Implementation(AActor* Interactor)
{
	if (!HasAuthority())
	{
		return;
	}
	int32 Index = INDEX_NONE;
	if (FindDoorPieceUnderCrosshair(Interactor, Index))
	{
		Pieces[Index].bDoorOpen = !Pieces[Index].bDoorOpen;
		RebuildMeshes();
		ForceNetUpdate();
	}
}
