// Salt Horizon — character movement: walk, sprint, swim on the surface and dive.
// Swimming is a custom movement mode driven by USHWaterSubsystem (sea height),
// so it does not need physics volumes. Sprint is replicated through saved moves.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "SHCharacterMovementComponent.generated.h"

DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FSHWaterStateChanged, bool, bNewState);
DECLARE_DYNAMIC_MULTICAST_DELEGATE(FSHSwimStroke);

UENUM(BlueprintType)
enum class ESHCustomMovement : uint8
{
	None = 0 UMETA(Hidden),
	Swim = 1
};

UCLASS()
class SALTHORIZON_API USHCharacterMovementComponent : public UCharacterMovementComponent
{
	GENERATED_BODY()

public:
	USHCharacterMovementComponent();

	/** Running speed on land, cm/s (walk speed is MaxWalkSpeed). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Sprint")
	float SprintSpeed = 700.f;

	/** Swimming speed, cm/s. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float SwimSpeed = 340.f;

	/** Swimming speed multiplier while sprinting. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float SwimSprintMultiplier = 1.4f;

	/** Swim when the sea floor under the character is at least this deep (cm): about chest-deep. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float SwimEnterWaterDepth = 135.f;

	/** Also swim when this part of the capsule is under water (jumping in, steep drop). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim", meta = (ClampMin = "0.1", ClampMax = "1.0"))
	float SwimEnterImmersionFraction = 0.75f;

	/** Stand up and walk when there is ground and the water is shallower than this (cm). Below SwimEnterWaterDepth. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float SwimExitWaterDepth = 115.f;

	/** How far down (cm) from the capsule centre to look for the sea floor. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float FloorProbeDistance = 800.f;

	/** When floating, the eyes stay this far (cm) above the visible (wavy) water surface. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float EyesAboveWater = 12.f;

	/** Wading: walking slows down from WadeStartDepth to WadeFullDepth of water above the feet (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float WadeStartDepth = 35.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float WadeFullDepth = 120.f;

	/** Walking speed multiplier in the deepest wading water. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim", meta = (ClampMin = "0.05", ClampMax = "1.0"))
	float WadeMinSpeedScale = 0.55f;

	/** Climb out onto a raft deck or rock (Jump at the surface) when its top is at most this high above the water (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float ClimbMaxHeight = 130.f;

	/** How far in front of the capsule (cm) a ledge can be grabbed. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float ClimbReach = 70.f;

	/** Forward speed of the climb-out (cm/s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float ClimbForwardSpeed = 230.f;

	/** Distance swum (cm) per stroke event (sound, arm animation). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float StrokeDistance = 160.f;

	/** Within this distance (cm) below the float height buoyancy springs the swimmer back to the surface. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float SurfaceSnapRange = 100.f;

	/** Spring (1/s^2) and damping (1/s) of the surface float. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float BuoyancyStiffness = 8.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float BuoyancyDamping = 4.f;

	/** Slow drift upward (cm/s) deep under water with no vertical input. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float UnderwaterRiseSpeed = 30.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float SwimFriction = 2.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float SwimBrakingDeceleration = 600.f;

	/** Is the character in the swim mode (surface or under water). */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Swim")
	bool IsSwimmingInWater() const;

	/** Are the eyes below the water surface (air runs out). */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Swim")
	bool IsHeadUnderwater() const;

	/** Mean (flat) sea level above the character, or USHWaterSubsystem::NoWaterZ. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Swim")
	float GetWaterSurfaceZ() const;

	/** Visible water surface with waves above the character, or USHWaterSubsystem::NoWaterZ. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Swim")
	float GetWaveSurfaceZ() const;

	/** Sea level minus the sea floor under the character (cm); -1 when no floor is within FloorProbeDistance. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Swim")
	float GetWaterDepthBelow() const;

	/** Swimming started (true) or ended (false). Fires on server and all clients. */
	UPROPERTY(BlueprintAssignable, Category = "Salt Horizon|Swim")
	FSHWaterStateChanged OnSwimmingChanged;

	/** Eyes went under (true) or came out of (false) the water: underwater post-process, muffled sound, air bar. */
	UPROPERTY(BlueprintAssignable, Category = "Salt Horizon|Swim")
	FSHWaterStateChanged OnHeadUnderwaterChanged;

	/** One swim stroke (every StrokeDistance swum): play SC_Swim_Stroke, drive the arm stroke. */
	UPROPERTY(BlueprintAssignable, Category = "Salt Horizon|Swim")
	FSHSwimStroke OnSwimStroke;

	/** Water (cm) above the bottom of the capsule; negative when the feet are out of the water. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Swim")
	float GetImmersionDepth() const;

	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|Sprint")
	void SetSprinting(bool bSprint);

	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Sprint")
	bool IsSprinting() const { return bWantsToSprint; }

	/** Is the character actually running (wants to sprint and moving on ground or in water). */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Sprint")
	bool IsSprintMoving() const;

	/** Input flag, replicated to the server through the saved moves. */
	bool bWantsToSprint = false;

	// UCharacterMovementComponent
	virtual bool IsSwimming() const override;
	virtual float GetMaxSpeed() const override;
	virtual float GetMaxBrakingDeceleration() const override;
	virtual void UpdateCharacterStateBeforeMovement(float DeltaSeconds) override;
	virtual void PhysicsVolumeChanged(class APhysicsVolume* NewVolume) override;
	virtual void TickComponent(float DeltaTime, enum ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;
	virtual class FNetworkPredictionData_Client* GetPredictionData_Client() const override;

protected:
	virtual void UpdateFromCompressedFlags(uint8 Flags) override;
	virtual void PhysCustom(float DeltaTime, int32 Iterations) override;
	virtual void OnMovementModeChanged(EMovementMode PreviousMovementMode, uint8 PreviousCustomMode) override;

	void PhysSwim(float DeltaTime, int32 Iterations);

	/** Jump pressed at the surface in front of a low ledge: launch onto it. Runs identically on client and server. */
	bool TryClimbOut();

	/** Height of the eyes above the capsule centre (cm). */
	float GetEyeOffset() const;

private:
	bool bWasHeadUnderwater = false;
	float StrokeAccumulator = 0.f;
};

/** Saved move with the sprint flag (FLAG_Custom_0). */
class FSHSavedMove : public FSavedMove_Character
{
public:
	typedef FSavedMove_Character Super;

	bool bSavedWantsToSprint = false;

	virtual void Clear() override;
	virtual uint8 GetCompressedFlags() const override;
	virtual bool CanCombineWith(const FSavedMovePtr& NewMove, ACharacter* InCharacter, float MaxDelta) const override;
	virtual void SetMoveFor(ACharacter* C, float InDeltaTime, FVector const& NewAccel, class FNetworkPredictionData_Client_Character& ClientData) override;
	virtual void PrepMoveFor(ACharacter* C) override;
};

class FSHNetworkPredictionData_Client : public FNetworkPredictionData_Client_Character
{
public:
	typedef FNetworkPredictionData_Client_Character Super;

	explicit FSHNetworkPredictionData_Client(const UCharacterMovementComponent& ClientMovement);

	virtual FSavedMovePtr AllocateNewMove() override;
};
