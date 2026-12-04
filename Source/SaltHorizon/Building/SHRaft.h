// Salt Horizon — a raft: a grid of build pieces (DT_BuildPieces) floating on the sea.
// Cells are 200 cm; level height 300 cm. Floor pieces fill a cell, edge pieces sit on a
// cell side (walls, railings), objects stand on a floor. Pieces replicate as a list; each
// machine rebuilds the meshes from it. The raft floats at sea level and drifts with the
// current unless it has an anchor. Characters ride it (moving base).

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Interaction/SHInteractable.h"
#include "Items/SHItemTypes.h"
#include "Templates/Function.h"
#include "SHRaft.generated.h"

class UDataTable;
class USHItemVisuals;
class UStaticMeshComponent;
class USHBuoyancyComponent;

USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHRaftPiece
{
	GENERATED_BODY()

	/** Row in DT_BuildPieces. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Raft")
	FName Piece;

	/** X, Y = grid cell; Z = level (0 = on the water). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Raft")
	FIntVector Cell = FIntVector::ZeroValue;

	/** Edge pieces: 0 = +X side, 1 = +Y side (stored normalised). Floors and objects: quarter turns. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Raft")
	uint8 Side = 0;

	/** Objects: offset from the cell centre on the floor, cm. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Raft")
	FVector Offset = FVector::ZeroVector;

	/** Objects: free yaw, degrees. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Raft")
	float Yaw = 0.f;

	/** Current health; zero means initialise from the row MaxHealth. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Raft")
	float Health = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Raft")
	bool bDoorOpen = false;
};

/** What the grid rules need to know about a piece type. */
struct FSHPieceInfo
{
	ESHBuildSlot Slot = ESHBuildSlot::Floor;
	bool bHull = false;
	bool bFree = false;
	bool bRaftOnly = false;
	bool bStairs = false;
	bool bDoor = false;
};

DECLARE_DYNAMIC_MULTICAST_DELEGATE(FSHOnRaftChanged);

UCLASS(Blueprintable)
class SALTHORIZON_API ASHRaft : public AActor, public ISHInteractable
{
	GENERATED_BODY()

public:
	ASHRaft();

	static constexpr float CellSize = 200.f;
	static constexpr float LevelHeight = 300.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Raft")
	TObjectPtr<UDataTable> PieceTable;

	/** Meshes by piece name (same asset type as item visuals). Pivot convention: see Docs/CPP_CORE.md. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Raft")
	TObjectPtr<USHItemVisuals> Visuals;

	/** Sea current, cm/s; an anchor stops it. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Replicated, Category = "Raft")
	FVector Drift = FVector(20.f, 8.f, 0.f);

	/** Deck height above the sea (top of the foundations), cm. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, ReplicatedUsing = OnRep_DeckAboveWater, Category = "Raft")
	float DeckAboveWater = 18.f;

	UPROPERTY(BlueprintAssignable, Category = "Raft")
	FSHOnRaftChanged OnRaftChanged;

	UFUNCTION(BlueprintPure, Category = "Raft")
	TArray<FSHRaftPiece> GetPieces() const { return Pieces; }

	/** Can this piece go there (grid rules only; costs are checked by the builder). */
	bool CanPlace(const FSHRaftPiece& NewPiece) const;

	/** Server: add after CanPlace. Returns false if refused. */
	bool AddPiece(const FSHRaftPiece& NewPiece);

	/** Server: remove the piece at Index; the raft disappears with its last piece. */
	bool RemovePieceAt(int32 Index);

	/** Server: apply tool damage to a placed piece. */
	float DamagePiece(int32 Index, float Damage);

	/** Server: replace the grid from validated save data without charging materials. */
	bool RestoreSavedState(const TArray<FSHRaftPiece>& SavedPieces, const FVector& SavedDrift, float SavedDeckAboveWater);

	/** Which piece a component belongs to (from a hit), INDEX_NONE if none. */
	int32 FindPieceIndex(const UPrimitiveComponent* Component) const;

	/** Local transform of a piece (raft space). */
	FTransform PieceTransform(const FSHRaftPiece& P) const;

	/** Raft-space point to grid cell (level from height). */
	static FIntVector CellAt(const FVector& Local);

	/** Nearest cell side to a raft-space point inside Cell: 0 +X, 1 +Y, 2 -X, 3 -Y. */
	static uint8 NearestSide(const FVector& Local, const FIntVector& Cell);

	/** Edge (cell, side 0..3) to its stored form: sides 2/3 become the neighbour's 0/1. */
	static void NormaliseEdge(FIntVector& Cell, uint8& Side);

	/** Pure grid rules (unit-tested). */
	static bool CanPlaceRule(const TArray<FSHRaftPiece>& Existing, const FSHRaftPiece& NewPiece, TFunctionRef<FSHPieceInfo(FName)> Info);

	FSHPieceInfo GetInfo(FName Piece) const;

	virtual void Tick(float DeltaSeconds) override;
	virtual float TakeDamage(float DamageAmount, FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	virtual FText GetInteractionPrompt_Implementation(AActor* Interactor) const override;
	virtual bool CanInteract_Implementation(AActor* Interactor) const override;
	virtual void Interact_Implementation(AActor* Interactor) override;

protected:
	virtual void BeginPlay() override;

	UFUNCTION()
	void OnRep_Pieces();

	UFUNCTION()
	void OnRep_DeckAboveWater();

	void RebuildMeshes();
	void UpdateBuoyancyPontoons();
	bool FindDoorPieceUnderCrosshair(AActor* Interactor, int32& OutIndex) const;

	UPROPERTY(ReplicatedUsing = OnRep_Pieces, VisibleInstanceOnly, Category = "Raft")
	TArray<FSHRaftPiece> Pieces;

	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMeshComponent>> PieceMeshes;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Raft")
	TObjectPtr<USHBuoyancyComponent> BuoyancyComponent;

	bool bAnchored = false;
};
