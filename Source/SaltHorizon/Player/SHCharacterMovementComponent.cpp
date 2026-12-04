#include "Player/SHCharacterMovementComponent.h"
#include "World/SHWaterSubsystem.h"
#include "Components/CapsuleComponent.h"
#include "GameFramework/Character.h"
#include "GameFramework/PhysicsVolume.h"
#include "Engine/World.h"

namespace
{
	constexpr uint8 SwimMode = static_cast<uint8>(ESHCustomMovement::Swim);
}

USHCharacterMovementComponent::USHCharacterMovementComponent()
{
	MaxWalkSpeed = 460.f;
	MaxCustomMovementSpeed = SwimSpeed;
	JumpZVelocity = 520.f;
	GravityScale = 1.5f;
	NavAgentProps.bCanSwim = true;
	NavAgentProps.bCanCrouch = true;
}

// ---------------------------------------------------------------- queries

bool USHCharacterMovementComponent::IsSwimmingInWater() const
{
	return MovementMode == MOVE_Custom && CustomMovementMode == SwimMode;
}

float USHCharacterMovementComponent::GetWaterSurfaceZ() const
{
	const UWorld* World = GetWorld();
	const USHWaterSubsystem* Water = World ? World->GetSubsystem<USHWaterSubsystem>() : nullptr;
	if (!Water || !UpdatedComponent)
	{
		return USHWaterSubsystem::NoWaterZ;
	}
	return Water->GetWaterSurfaceZ(UpdatedComponent->GetComponentLocation());
}

float USHCharacterMovementComponent::GetImmersionDepth() const
{
	if (!CharacterOwner || !UpdatedComponent)
	{
		return -1.f;
	}
	const float FeetZ = UpdatedComponent->GetComponentLocation().Z - CharacterOwner->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	return GetWaterSurfaceZ() - FeetZ;
}

bool USHCharacterMovementComponent::IsHeadUnderwater() const
{
	if (!CharacterOwner)
	{
		return false;
	}
	return CharacterOwner->GetPawnViewLocation().Z < GetWaterSurfaceZ();
}

void USHCharacterMovementComponent::SetSprinting(bool bSprint)
{
	bWantsToSprint = bSprint;
}

bool USHCharacterMovementComponent::IsSprintMoving() const
{
	return bWantsToSprint && (IsMovingOnGround() || IsSwimmingInWater()) && Velocity.SizeSquared2D() > FMath::Square(50.f);
}

// ---------------------------------------------------------------- overrides

bool USHCharacterMovementComponent::IsSwimming() const
{
	// Lets the engine keep the vertical part of the input (dive/ascend) and treats us as swimming for AI and anims.
	return IsSwimmingInWater() || Super::IsSwimming();
}

float USHCharacterMovementComponent::GetMaxSpeed() const
{
	if (IsSwimmingInWater())
	{
		return SwimSpeed * (bWantsToSprint ? SwimSprintMultiplier : 1.f);
	}
	if ((MovementMode == MOVE_Walking || MovementMode == MOVE_NavWalking) && bWantsToSprint && !IsCrouching())
	{
		return SprintSpeed;
	}
	return Super::GetMaxSpeed();
}

float USHCharacterMovementComponent::GetMaxBrakingDeceleration() const
{
	return IsSwimmingInWater() ? SwimBrakingDeceleration : Super::GetMaxBrakingDeceleration();
}

void USHCharacterMovementComponent::UpdateCharacterStateBeforeMovement(float DeltaSeconds)
{
	Super::UpdateCharacterStateBeforeMovement(DeltaSeconds);

	if (IsSwimmingInWater() || !CharacterOwner)
	{
		return;
	}
	const bool bCanEnter = MovementMode == MOVE_Walking || MovementMode == MOVE_NavWalking || MovementMode == MOVE_Falling;
	if (bCanEnter && GetImmersionDepth() > SwimEnterDepth)
	{
		if (IsCrouching())
		{
			UnCrouch(false);
		}
		SetMovementMode(MOVE_Custom, SwimMode);
	}
}

void USHCharacterMovementComponent::PhysicsVolumeChanged(APhysicsVolume* NewVolume)
{
	// Water comes from USHWaterSubsystem; the engine's water-volume switch (and its jump out of
	// the water on leaving a volume) would fight our swim mode, so it is not called.
}

void USHCharacterMovementComponent::OnMovementModeChanged(EMovementMode PreviousMovementMode, uint8 PreviousCustomMode)
{
	Super::OnMovementModeChanged(PreviousMovementMode, PreviousCustomMode);

	if (MovementMode == MOVE_Swimming)
	{
		// Something (a water physics volume) asked for engine swimming: use ours.
		SetMovementMode(MOVE_Custom, SwimMode);
		return;
	}
	if (IsSwimmingInWater() && PreviousMovementMode == MOVE_Falling)
	{
		// Splash: the water eats most of the fall speed.
		Velocity.Z *= 0.4f;
	}
}

void USHCharacterMovementComponent::PhysCustom(float DeltaTime, int32 Iterations)
{
	if (CustomMovementMode == SwimMode)
	{
		PhysSwim(DeltaTime, Iterations);
		return;
	}
	Super::PhysCustom(DeltaTime, Iterations);
}

void USHCharacterMovementComponent::PhysSwim(float DeltaTime, int32 Iterations)
{
	if (DeltaTime < MIN_TICK_TIME)
	{
		return;
	}

	const float SurfaceZ = GetWaterSurfaceZ();
	const FVector OldLocation = UpdatedComponent->GetComponentLocation();
	const float FloatZ = SurfaceZ - FloatDepth;

	RestorePreAdditiveRootMotionVelocity();

	if (!HasAnimRootMotion() && !CurrentRootMotion.HasOverrideVelocity())
	{
		CalcVelocity(DeltaTime, SwimFriction, true, GetMaxBrakingDeceleration());

		const bool bVerticalInput = FMath::Abs(Acceleration.Z) > 1.f;
		const float BelowFloat = FloatZ - OldLocation.Z; // > 0: deeper than the float height
		if (!bVerticalInput)
		{
			if (BelowFloat < SurfaceSnapRange)
			{
				Velocity.Z += (BelowFloat * BuoyancyStiffness - Velocity.Z * BuoyancyDamping) * DeltaTime;
			}
			else
			{
				Velocity.Z = FMath::FInterpTo(Velocity.Z, UnderwaterRiseSpeed, DeltaTime, 2.f);
			}
		}
		// Swimming up never lifts the body out of the water.
		if (OldLocation.Z > FloatZ + 15.f && Velocity.Z > 0.f)
		{
			Velocity.Z = 0.f;
		}
	}

	ApplyRootMotionToVelocity(DeltaTime);

	Iterations++;
	bJustTeleported = false;

	const FVector Delta = Velocity * DeltaTime;
	FHitResult Hit(1.f);
	SafeMoveUpdatedComponent(Delta, UpdatedComponent->GetComponentQuat(), true, Hit);
	if (Hit.Time < 1.f)
	{
		HandleImpact(Hit, DeltaTime, Delta);
		SlideAlongSurface(Delta, 1.f - Hit.Time, Hit.Normal, Hit, true);
	}

	if (!bJustTeleported && !HasAnimRootMotion() && !CurrentRootMotion.HasOverrideVelocity())
	{
		Velocity = (UpdatedComponent->GetComponentLocation() - OldLocation) / DeltaTime;
	}

	// Out of the water: stand on the beach, or fall if the sea is gone.
	const float Immersion = GetImmersionDepth();
	if (Immersion < SwimExitDepth)
	{
		FFindFloorResult Floor;
		FindFloor(UpdatedComponent->GetComponentLocation(), Floor, false);
		if (Floor.IsWalkableFloor())
		{
			SetMovementMode(MOVE_Walking);
		}
		else if (Immersion < 0.f)
		{
			SetMovementMode(MOVE_Falling);
		}
	}
}

// ---------------------------------------------------------------- networking

void USHCharacterMovementComponent::UpdateFromCompressedFlags(uint8 Flags)
{
	Super::UpdateFromCompressedFlags(Flags);
	bWantsToSprint = (Flags & FSavedMove_Character::FLAG_Custom_0) != 0;
}

FNetworkPredictionData_Client* USHCharacterMovementComponent::GetPredictionData_Client() const
{
	if (ClientPredictionData == nullptr)
	{
		USHCharacterMovementComponent* MutableThis = const_cast<USHCharacterMovementComponent*>(this);
		MutableThis->ClientPredictionData = new FSHNetworkPredictionData_Client(*this);
	}
	return ClientPredictionData;
}

void FSHSavedMove::Clear()
{
	Super::Clear();
	bSavedWantsToSprint = false;
}

uint8 FSHSavedMove::GetCompressedFlags() const
{
	uint8 Result = Super::GetCompressedFlags();
	if (bSavedWantsToSprint)
	{
		Result |= FLAG_Custom_0;
	}
	return Result;
}

bool FSHSavedMove::CanCombineWith(const FSavedMovePtr& NewMove, ACharacter* InCharacter, float MaxDelta) const
{
	if (bSavedWantsToSprint != static_cast<const FSHSavedMove*>(NewMove.Get())->bSavedWantsToSprint)
	{
		return false;
	}
	return Super::CanCombineWith(NewMove, InCharacter, MaxDelta);
}

void FSHSavedMove::SetMoveFor(ACharacter* C, float InDeltaTime, FVector const& NewAccel, FNetworkPredictionData_Client_Character& ClientData)
{
	Super::SetMoveFor(C, InDeltaTime, NewAccel, ClientData);
	if (const USHCharacterMovementComponent* Move = Cast<USHCharacterMovementComponent>(C->GetCharacterMovement()))
	{
		bSavedWantsToSprint = Move->bWantsToSprint;
	}
}

void FSHSavedMove::PrepMoveFor(ACharacter* C)
{
	Super::PrepMoveFor(C);
	if (USHCharacterMovementComponent* Move = Cast<USHCharacterMovementComponent>(C->GetCharacterMovement()))
	{
		Move->bWantsToSprint = bSavedWantsToSprint;
	}
}

FSHNetworkPredictionData_Client::FSHNetworkPredictionData_Client(const UCharacterMovementComponent& ClientMovement)
	: Super(ClientMovement)
{
}

FSavedMovePtr FSHNetworkPredictionData_Client::AllocateNewMove()
{
	return FSavedMovePtr(new FSHSavedMove());
}
