// Salt Horizon — build mode on the player. B toggles it; the wheel picks a piece; R turns it;
// LMB places (costs come from the inventory); G takes the looked-at piece apart (half back).
// The ghost preview is local; placing and removing run on the server.

#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "Building/SHRaft.h"
#include "SHBuildComponent.generated.h"

class ASHBuildable;
class UStaticMeshComponent;
class UMaterialInterface;
class UMaterialInstanceDynamic;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FSHOnBuildModeChanged, bool, bBuildMode, FName, Piece);

UCLASS(ClassGroup = (SaltHorizon), meta = (BlueprintSpawnableComponent))
class SALTHORIZON_API USHBuildComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	USHBuildComponent();

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	TObjectPtr<UDataTable> PieceTable;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	TObjectPtr<USHItemVisuals> Visuals;

	/** BP_Raft (with the same tables and visuals). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	TSubclassOf<ASHRaft> RaftClass;

	/** BP_Buildable (defaults to ASHBuildable) for pieces flagged free. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	TSubclassOf<ASHBuildable> FreeBuildableClass;

	/** Translucent ghost material with a scalar parameter "Valid" (1 green, 0 red). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	TObjectPtr<UMaterialInterface> GhostMaterial;

	/** Pieces offered in the menu, in order (empty: every row of PieceTable by MenuOrder). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	TArray<FName> Menu;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	float Reach = 650.f;

	UPROPERTY(BlueprintAssignable, Category = "Build")
	FSHOnBuildModeChanged OnBuildModeChanged;

	UFUNCTION(BlueprintPure, Category = "Build")
	bool IsBuilding() const { return bBuildMode; }

	UFUNCTION(BlueprintPure, Category = "Build")
	FName GetSelectedPiece() const { return Menu.IsValidIndex(MenuIndex) ? Menu[MenuIndex] : NAME_None; }

	UFUNCTION(BlueprintPure, Category = "Build")
	bool IsPlacementValid() const { return bValid; }

	UFUNCTION(BlueprintCallable, Category = "Build")
	void ToggleBuildMode();

	UFUNCTION(BlueprintCallable, Category = "Build")
	void SelectPiece(FName Piece);

	UFUNCTION(BlueprintCallable, Category = "Build")
	void CyclePiece(int32 Direction);

	UFUNCTION(BlueprintCallable, Category = "Build")
	void Rotate();

	/** LMB in build mode. */
	UFUNCTION(BlueprintCallable, Category = "Build")
	void TryPlace();

	/** G in build mode: take apart the piece under the crosshair. */
	UFUNCTION(BlueprintCallable, Category = "Build")
	void TryRemove();

	/** Debug and screenshot tools (server): spawn a raft from a piece list without costs; dropped pieces are
	 *  logged. Returns the raft or null. */
	UFUNCTION(BlueprintCallable, Category = "Build|Debug")
	ASHRaft* DebugSpawnRaft(FVector Location, float Yaw, const TArray<FSHRaftPiece>& Pieces);

	/** Debug: place a free-standing piece on the ground at Location without costs. */
	UFUNCTION(BlueprintCallable, Category = "Build|Debug")
	ASHBuildable* DebugSpawnFree(FName Piece, FVector Location, float Yaw);

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

protected:
	virtual void BeginPlay() override;

	UFUNCTION(Server, Reliable)
	void ServerPlace(ASHRaft* Raft, FSHRaftPiece Piece, FVector InNewRaftLocation, float InNewRaftYaw);

	UFUNCTION(Server, Reliable)
	void ServerRemove(ASHRaft* Raft, int32 Index);

	void UpdateGhost();
	void SetGhostVisible(bool bVisible);
	bool GetEyes(FVector& Out, FRotator& Rot) const;
	const FSHBuildPieceRow* Row(FName Piece) const;

	UPROPERTY(Transient)
	TObjectPtr<UStaticMeshComponent> Ghost;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> GhostMID;

	bool bBuildMode = false;
	int32 MenuIndex = 0;
	uint8 Turn = 0;

	// Current target (local)
	bool bValid = false;
	TWeakObjectPtr<ASHRaft> TargetRaft;
	FSHRaftPiece TargetPiece;
	FVector NewRaftLocation = FVector::ZeroVector;
	float NewRaftYaw = 0.f;
};
