// Salt Horizon — a replicated build piece placed directly on terrain or the sea floor.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Interaction/SHInteractable.h"
#include "Items/SHItemTypes.h"
#include "SHBuildable.generated.h"

class UBoxComponent;
class UDataTable;
class USceneComponent;
class UStaticMeshComponent;
class USHItemVisuals;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FSHOnBuildableChanged, float, Health, bool, bDoorOpen);

UCLASS(Blueprintable)
class SALTHORIZON_API ASHBuildable : public AActor, public ISHInteractable
{
	GENERATED_BODY()

public:
	ASHBuildable();

	void InitialiseBuildable(FName InPiece, UDataTable* InPieceTable, USHItemVisuals* InVisuals);
	bool RestoreSavedState(FName InPiece, float SavedHealth, bool bSavedDoorOpen, UDataTable* InPieceTable, USHItemVisuals* InVisuals);

	UFUNCTION(BlueprintPure, Category = "Build")
	FName GetPieceName() const { return Piece; }

	UFUNCTION(BlueprintPure, Category = "Build")
	float GetHealth() const { return Health; }

	UFUNCTION(BlueprintPure, Category = "Build")
	bool IsDoorOpen() const { return bDoorOpen; }

	UPROPERTY(BlueprintAssignable, Category = "Build")
	FSHOnBuildableChanged OnBuildableChanged;

	// --- R3 working stations (see SHStationRules.h) -------------------------------------------------

	/** Units ready to take (fish, crabs, salt, rain water). */
	int32 GetStored() const { return Stored; }
	/** Seconds the signal fire still burns. */
	float GetLitSeconds() const { return LitSeconds; }
	/** A fire that warms: any campfire, a burning signal fire. */
	bool IsWarmFire() const;
	/** Save/load and tests. */
	void SetStationState(int32 InStored, float InProgress, float InLitSeconds);
	float GetStationProgress() const { return StationProgress; }
	/** Advance the station by Seconds (Tick calls it once a second). */
	void StepStation(float Seconds);
	/** E on a station: take the catch, fill cups and canisters with rain water, light the signal fire. */
	void UseStation(class ASHCharacter* Survivor);

	virtual void Tick(float DeltaSeconds) override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	virtual float TakeDamage(float DamageAmount, FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	virtual FText GetInteractionPrompt_Implementation(AActor* Interactor) const override;
	virtual bool CanInteract_Implementation(AActor* Interactor) const override;
	virtual void Interact_Implementation(AActor* Interactor) override;

protected:
	virtual void BeginPlay() override;

	UFUNCTION()
	void OnRep_BuildableState();

	const FSHBuildPieceRow* GetPieceRow() const;
	void RefreshBuildable();

	UPROPERTY(ReplicatedUsing = OnRep_BuildableState, VisibleInstanceOnly, Category = "Build")
	FName Piece;

	UPROPERTY(ReplicatedUsing = OnRep_BuildableState, VisibleInstanceOnly, Category = "Build")
	float Health = 0.f;

	UPROPERTY(ReplicatedUsing = OnRep_BuildableState, VisibleInstanceOnly, Category = "Build")
	bool bDoorOpen = false;

	UPROPERTY(ReplicatedUsing = OnRep_BuildableState, EditAnywhere, Category = "Build")
	TObjectPtr<UDataTable> PieceTable;

	UPROPERTY(ReplicatedUsing = OnRep_BuildableState, EditAnywhere, Category = "Build")
	TObjectPtr<USHItemVisuals> Visuals;

	UPROPERTY(VisibleAnywhere, Category = "Build")
	TObjectPtr<UBoxComponent> CollisionRoot;

	UPROPERTY(VisibleAnywhere, Category = "Build")
	TObjectPtr<UStaticMeshComponent> PieceMesh;

private:
	bool IsStation() const;
	bool LookedAtBy(const APawn* Pawn) const;
	float WaterDepthHere() const;
	void UpdateFireFX();

	int32 Stored = 0;
	float StationProgress = 0.f;
	float LitSeconds = 0.f;
	float CachedWaterDepth = 0.f;
	float WaterProbeAge = 1000.f;

	UPROPERTY(Transient)
	TObjectPtr<AActor> FireFX;
};
