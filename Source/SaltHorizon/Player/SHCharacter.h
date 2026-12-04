// Salt Horizon — the player: first-person body from the template (ASaltHorizonCharacter)
// plus sprint, swimming and diving, survival, inventory and interaction.
// Blueprint: reparent BP_FirstPersonCharacter to this class (keeps meshes and input),
// then assign the new input actions below.

#pragma once

#include "CoreMinimal.h"
#include "SaltHorizonCharacter.h"
#include "SHCharacter.generated.h"

class USHCharacterMovementComponent;
class USHSurvivalComponent;
class USHInventoryComponent;
class USHInteractionComponent;
class USHItemVisuals;
class UStaticMeshComponent;
class UInputAction;
struct FInputActionValue;

UCLASS()
class SALTHORIZON_API ASHCharacter : public ASaltHorizonCharacter
{
	GENERATED_BODY()

public:
	ASHCharacter(const FObjectInitializer& ObjectInitializer);

	UFUNCTION(BlueprintPure, Category = "Salt Horizon")
	USHCharacterMovementComponent* GetSHMovement() const;

	UFUNCTION(BlueprintPure, Category = "Salt Horizon")
	USHSurvivalComponent* GetSurvival() const { return Survival; }

	UFUNCTION(BlueprintPure, Category = "Salt Horizon")
	USHInventoryComponent* GetInventory() const { return Inventory; }

	UFUNCTION(BlueprintPure, Category = "Salt Horizon")
	USHInteractionComponent* GetInteraction() const { return Interaction; }

	/** At the surface, looking down steeper than this (degrees) dives when swimming forward. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float SurfaceDivePitch = 30.f;

	/** Shared item meshes (DA_ItemVisuals): what is shown in the hand. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Items")
	TObjectPtr<USHItemVisuals> ItemVisuals;

	/** Hand sockets on the first-person arms and on the body. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Items")
	FName FirstPersonHandSocket = FName("HandGrip_R");

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Items")
	FName ThirdPersonHandSocket = FName("HandGrip_R");

	/** Seconds between tool swings. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Items")
	float ToolCooldown = 0.6f;

	/** Swing / use effects in Blueprint (arm animation, whoosh, hit sound). Runs on everyone. */
	UFUNCTION(BlueprintImplementableEvent, Category = "Salt Horizon|Items", meta = (DisplayName = "On Tool Swing"))
	void BP_OnToolSwing(FName Item, bool bHit, FVector HitLocation);

	/** Seconds from death to respawn at a player start. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Death")
	float RespawnDelay = 6.f;

	/** Server: back to life at a player start (later: at the bed or the nearest raft). */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Salt Horizon|Death")
	void Respawn();

	/** Energy needed to start sprinting. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Sprint")
	float MinSprintEnergy = 5.f;

	virtual void Tick(float DeltaSeconds) override;

protected:
	virtual void BeginPlay() override;
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;

	virtual void DoMove(float Right, float Forward) override;
	virtual void DoJumpStart() override;
	virtual void DoJumpEnd() override;

	void SprintStarted();
	void SprintCompleted();
	void DiveStarted();
	void DiveCompleted();
	void InteractStarted();
	void UseStarted();
	void DropStarted();
	void HotbarScroll(const FInputActionValue& Value);

	UFUNCTION()
	void HandleDied(FName Cause);

	UFUNCTION()
	void HandleRevived();

	UFUNCTION()
	void HandleHeldItemChanged(FName Item);

	/** Use the tool in hand: knife opens a coconut from the inventory; any tool hits what is in front. */
	UFUNCTION(Server, Reliable)
	void ServerUseTool();

	UFUNCTION(NetMulticast, Unreliable)
	void MulticastToolSwing(FName Item, bool bHit, FVector_NetQuantize HitLocation);

	/** Item in hand: the owner sees the first-person one, everyone else the body one. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<UStaticMeshComponent> HeldItemFP;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<UStaticMeshComponent> HeldItemTP;

	/** Death in Blueprint: death screen, ragdoll, sound. Runs on server and clients. */
	UFUNCTION(BlueprintImplementableEvent, Category = "Salt Horizon", meta = (DisplayName = "On Died"))
	void BP_OnDied(FName Cause);

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHSurvivalComponent> Survival;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHInventoryComponent> Inventory;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHInteractionComponent> Interaction;

	/** Shift (hold). */
	UPROPERTY(EditAnywhere, Category = "Input")
	TObjectPtr<UInputAction> SprintAction;

	/** C / Ctrl (hold): swim down. On land: nothing yet (crouch later). */
	UPROPERTY(EditAnywhere, Category = "Input")
	TObjectPtr<UInputAction> DiveAction;

	/** Left mouse: eat / drink / use the item in hand (tools and weapons come in later tasks). */
	UPROPERTY(EditAnywhere, Category = "Input")
	TObjectPtr<UInputAction> UseAction;

	/** G: throw the item in hand (Shift+G later: the whole stack). */
	UPROPERTY(EditAnywhere, Category = "Input")
	TObjectPtr<UInputAction> DropAction;

	/** E. */
	UPROPERTY(EditAnywhere, Category = "Input")
	TObjectPtr<UInputAction> InteractAction;

	/** Mouse wheel (Axis1D). */
	UPROPERTY(EditAnywhere, Category = "Input")
	TObjectPtr<UInputAction> HotbarScrollAction;

	/** 1..9 select hotbar slots 0..8 (Digital). Order matters. */
	UPROPERTY(EditAnywhere, Category = "Input")
	TArray<TObjectPtr<UInputAction>> HotbarSlotActions;

private:
	FTimerHandle RespawnTimer;
	float LastToolTime = -100.f;
	bool bSwimUpHeld = false;
	bool bSwimDownHeld = false;
};
