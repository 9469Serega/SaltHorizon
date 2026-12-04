#include "Building/SHRaft.h"
#include "World/SHWaterSubsystem.h"
#include "Items/SHItemVisuals.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DataTable.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Net/UnrealNetwork.h"

namespace
{
	const FName AnchorPiece(TEXT("anchor"));
	const FName RaftHullFlag(TEXT("hull"));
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
}

void ASHRaft::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(ASHRaft, Pieces);
}

void ASHRaft::BeginPlay()
{
	Super::BeginPlay();
	Phase = FMath::FRandRange(0.f, 6.28f);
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
	}
	return Info;
}

bool ASHRaft::CanPlaceRule(const TArray<FSHRaftPiece>& Existing, const FSHRaftPiece& N, TFunctionRef<FSHPieceInfo(FName)> Info)
{
	const FSHPieceInfo NI = Info(N.Piece);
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
			Objects += (P.Cell == N.Cell && Info(P.Piece).Slot == ESHBuildSlot::Object) ? 1 : 0;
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
	if (GetInfo(P.Piece).Slot == ESHBuildSlot::Edge)
	{
		NormaliseEdge(P.Cell, P.Side);
	}
	Pieces.Add(P);
	bAnchored = Pieces.ContainsByPredicate([](const FSHRaftPiece& X) { return X.Piece == AnchorPiece; });
	RebuildMeshes();
	return true;
}

bool ASHRaft::RemovePieceAt(int32 Index)
{
	if (!HasAuthority() || !Pieces.IsValidIndex(Index))
	{
		return false;
	}
	Pieces.RemoveAt(Index);
	bAnchored = Pieces.ContainsByPredicate([](const FSHRaftPiece& X) { return X.Piece == AnchorPiece; });
	if (!Pieces.ContainsByPredicate([this](const FSHRaftPiece& X) { return GetInfo(X.Piece).Slot == ESHBuildSlot::Floor; }))
	{
		Destroy();
		return true;
	}
	RebuildMeshes();
	return true;
}

// ---------------------------------------------------------------- meshes

FTransform ASHRaft::PieceTransform(const FSHRaftPiece& P) const
{
	const FVector Centre(P.Cell.X * CellSize, P.Cell.Y * CellSize, P.Cell.Z * LevelHeight);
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

		UStaticMesh* PieceMesh = Visuals ? Visuals->LoadMesh(P.Piece) : nullptr;
		const bool bFound = Visuals && Visuals->Find(P.Piece);
		if (!bFound || !PieceMesh)
		{
			// No model yet: a box of the piece's collision size.
			PieceMesh = Cube;
			if (const FSHBuildPieceRow* Row = PieceTable ? PieceTable->FindRow<FSHBuildPieceRow>(P.Piece, TEXT("SHRaft"), false) : nullptr)
			{
				const FVector Size = Row->SizeCm.IsNearlyZero() ? FVector(CellSize, CellSize, 20.f) : Row->SizeCm;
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
	bAnchored = Pieces.ContainsByPredicate([](const FSHRaftPiece& X) { return X.Piece == AnchorPiece; });
	RebuildMeshes();
}

// ---------------------------------------------------------------- floating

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
	const float T = GetWorld()->GetTimeSeconds();
	FVector Loc = GetActorLocation();
	if (!bAnchored)
	{
		Loc += Drift * DeltaSeconds;
	}
	Loc.Z = Water->GetWaterSurfaceZ(Loc) + DeckAboveWater + 3.f * FMath::Sin(T * 0.8f + Phase);
	SetActorLocation(Loc);
}
