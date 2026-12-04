// Salt Horizon — character movement: walk, sprint, swim on the surface and dive.
// Swimming is a custom movement mode driven by USHWaterSubsystem (sea height),
// so it does not need physics volumes. Sprint is replicated through saved moves.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "SHCharacterMovementComponent.generated.h"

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

	/** Start swimming when this much water (cm) is above the feet. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float SwimEnterDepth = 120.f;

	/** Stand up and walk when the water above the feet drops below this (cm) and there is ground. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float SwimExitDepth = 90.f;

	/** When floating, the capsule centre rests this far (cm) below the surface: eyes just above water. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Salt Horizon|Swim")
	float FloatDepth = 45.f;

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

	/** Sea surface height above the character, or USHWaterSubsystem::NoWaterZ. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Swim")
	float GetWaterSurfaceZ() const;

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
	virtual class FNetworkPredictionData_Client* GetPredictionData_Client() const override;

protected:
	virtual void UpdateFromCompressedFlags(uint8 Flags) override;
	virtual void PhysCustom(float DeltaTime, int32 Iterations) override;
	virtual void OnMovementModeChanged(EMovementMode PreviousMovementMode, uint8 PreviousCustomMode) override;

	void PhysSwim(float DeltaTime, int32 Iterations);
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
