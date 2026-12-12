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
class USHBuildComponent;
class ASHHookActor;
class UStaticMeshComponent;
class UInputAction;
class UAnimMontage;
class UAnimSequence;
class USoundBase;
class UAudioComponent;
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

	/** R2: bottle notes read so far (the next one shows the next text); saved with the player. */
	UPROPERTY(SaveGame, BlueprintReadOnly, Category = "Salt Horizon")
	int32 NotesRead = 0;

	/** R2: sea current pushing the survivor now, cm/s (zero out of the water or in the shallows). */
	FVector GetCurrentPush() const { return CurrentPush; }

	UFUNCTION(BlueprintPure, Category = "Salt Horizon")
	USHBuildComponent* GetBuild() const { return Build; }

	/** BP_Hook: spawned when the hook item is thrown. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Hook")
	TSubclassOf<ASHHookActor> HookClass;

	/** Item id that throws the hook. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Hook")
	FName HookItem = FName("hook");

	/** Throw speed at zero and at full charge, cm/s. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Hook")
	float HookSpeedMin = 500.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Hook")
	float HookSpeedMax = 1700.f;

	/** Seconds of holding LMB for a full throw. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Hook")
	float HookChargeTime = 1.2f;

	/** 0..1 while charging a throw (for the HUD bar), else 0. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Hook")
	float GetHookCharge() const;

	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Hook")
	ASHHookActor* GetActiveHook() const { return ActiveHook; }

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
	virtual void Landed(const FHitResult& Hit) override;

	// ------------------------------------------------ first person feel (T62 animation, T63 sound)
	/** Arm swing for knife/spear/hook (AM_FP_Strike). Played on the first person arms of every swing. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Animation")
	TObjectPtr<UAnimMontage> StrikeMontage;

	/** Breaststroke (AM_FP_Swim), played on every OnSwimStroke while swimming. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Animation")
	TObjectPtr<UAnimMontage> SwimStrokeMontage;

	/** First person arms: the FP anim blueprint has no montage slot, so strike/swim play as single-node animations. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Animation")
	TObjectPtr<UAnimSequence> StrikeAnimFP;

	/** Looped on the first person arms while swimming; play rate follows swim speed. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Animation")
	TObjectPtr<UAnimSequence> SwimAnimFP;

	/** View bob while walking (cm); sprint multiplies it. 0 disables. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Animation")
	float WalkBobCm = 0.9f;

	/** Arms trail the view when looking around (degrees at full mouse speed). 0 disables. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Animation")
	float LookSwayDeg = 1.4f;

	/** Distance (cm) between two footsteps at walking speed. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Audio")
	float StepLengthCm = 165.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> FootstepSound;

	/** Steps in shallow water (feet wet). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> FootstepWaterSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> SwimStrokeSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> ToolSwingSound;

	/** Jumping/falling into the water, climbing out. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> WaterSplashSound;

	/** 2D loop for the local player while the head is under water. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> UnderwaterAmbienceSound;

	/** Surface footsteps (T63): island ground above GrassMinZ, rafts/wood, rocks. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> FootstepGrassSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> FootstepWoodSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> FootstepRockSound;

	/** Island ground higher than this (cm) is grassy (matches the T61 grass band). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Audio")
	float GrassMinZ = 150.f;

	/** Local player feedback (T63). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> PickupSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> EatSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> DrinkSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> CraftDoneSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> BuildPlaceSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> DiveUnderSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> SurfaceGaspSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> HotbarSelectSound;

	/** Tool hits, by what was hit. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> HitWoodSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> HitStoneSound;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Audio")
	TObjectPtr<USoundBase> HitLeavesSound;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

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
	void UseCompleted();
	void BuildToggleStarted();
	void RotateStarted();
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

	/** Throw the hook with a charge of 0..1. */
	UFUNCTION(Server, Reliable)
	void ServerThrowHook(float Charge);

	UFUNCTION(Server, Reliable)
	void ServerSetReel(bool bReel);

	UFUNCTION(NetMulticast, Unreliable)
	void MulticastToolSwing(FName Item, bool bHit, FVector_NetQuantize HitLocation, uint8 HitSurface);

	/** Item in hand: the owner sees the first-person one, everyone else the body one. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<UStaticMeshComponent> HeldItemFP;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<UStaticMeshComponent> HeldItemTP;

	/** MetaHuman body seen by other players and in shadows (BP_Survivor). It follows the hidden mannequin's pose. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<class UChildActorComponent> BodyVisual;

	/** MetaHuman Blueprint for BodyVisual; empty keeps the plain mannequin. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Appearance")
	TSoftClassPtr<AActor> BodyVisualClass;

	void SetupBodyVisual();

	/** First person arms and shirt sleeves cut from the MetaHuman; they follow the (hidden) SK_FPArms pose. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USkeletalMeshComponent> FPArmsVisual;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USkeletalMeshComponent> FPSleevesVisual;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Appearance")
	TSoftObjectPtr<USkeletalMesh> FPArmsVisualMesh;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Salt Horizon|Appearance")
	TSoftObjectPtr<USkeletalMesh> FPSleevesVisualMesh;

	void SetupFPArmsVisual();

public:
	/** Test/shots: look at this character from an outside camera at Eye (aimed at Target), with the body drawn for
	 *  its owner too and the first person arms hidden. bOn=false returns to the normal first person view. */
	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|Debug")
	void DebugOutsideView(bool bOn, FVector Eye, FVector Target);

protected:
	UPROPERTY(Transient)
	TObjectPtr<class ACameraActor> DebugCamera;

	/** Death in Blueprint: death screen, ragdoll, sound. Runs on server and clients. */
	UFUNCTION(BlueprintImplementableEvent, Category = "Salt Horizon", meta = (DisplayName = "On Died"))
	void BP_OnDied(FName Cause);

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHSurvivalComponent> Survival;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHInventoryComponent> Inventory;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHInteractionComponent> Interaction;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHBuildComponent> Build;

	/** The hook out on the water (server sets, replicated). */
	UPROPERTY(Replicated)
	TObjectPtr<ASHHookActor> ActiveHook;

	/** B: build mode on / off. */
	UPROPERTY(EditAnywhere, Category = "Input")
	TObjectPtr<UInputAction> BuildAction;

	/** R: turn the piece in build mode. */
	UPROPERTY(EditAnywhere, Category = "Input")
	TObjectPtr<UInputAction> RotateAction;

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
	float HookChargeStart = -1.f;
	bool bSwimUpHeld = false;
	bool bSwimDownHeld = false;

	// R2: sea current while swimming
	void UpdateSeaCurrent(float DeltaSeconds, bool bSwimming);
	void ReadBottleNote();
	float SeaDepthProbeTimer = 0.f;
	float SeaDepthCm = 0.f;
	FVector CurrentPush = FVector::ZeroVector;

	// first person feel
	UFUNCTION()
	void HandleSwimStroke();
	UFUNCTION()
	void HandleSwimmingChanged(bool bSwimming);
	UFUNCTION()
	void HandleHeadUnderwaterChanged(bool bUnderwater);
	void UpdateFootsteps(float DeltaSeconds);
	void UpdateViewFeel(float DeltaSeconds);
	void PlayArmsMontage(UAnimMontage* Montage, bool bOnlyIfIdle);
	void PlayFPOneShot(UAnimSequence* Anim);
	void UpdateFPArmsMode();
	void RestoreFPAnimBlueprint();
	/** The T67 arms anim instance on the first person mesh, if that is what it runs. */
	class USHFPArmsAnimInstance* GetFPArms() const;

	// action sounds (T63)
	UFUNCTION()
	void HandleInventoryChanged();
	UFUNCTION()
	void HandleItemUsed(FName Item);
	UFUNCTION()
	void HandleSelectedSlotChanged(int32 SlotIndex);
	UFUNCTION()
	void HandleCraftQueueChanged();
	void UpdateActionSounds();
	int32 CountAllItems() const;
	int32 CountCraftQueue() const;
	USoundBase* GetSurfaceSound(uint8 Surface, bool bStep) const;

	int32 LastItemTotal = -1;
	int32 LastQueueLen = 0;
	bool bInventoryDirty = false;
	float LastPickupSoundTime = -10.f;
	float HeadUnderSince = -1.f;

	FTimerHandle FPOneShotTimer;
	bool bFPOneShot = false;
	bool bFPSwimLoop = false;

	UPROPERTY(Transient)
	TObjectPtr<UAudioComponent> UnderwaterAudio;

	float StepAccumCm = 0.f;
	float BobPhase = 0.f;
	float BobBlend = 0.f;
	float LandDipCm = 0.f;
	FRotator LastControlRot = FRotator::ZeroRotator;
	FVector2D SwayDeg = FVector2D::ZeroVector;
};
