#include "Player/SHCharacterMovementComponent.h"
#include "Player/SHSwimRules.h"
#include "World/SHWaterSubsystem.h"
#include "Components/CapsuleComponent.h"
#include "GameFramework/Character.h"
#include "GameFramework/PhysicsVolume.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"

namespace
{
	constexpr uint8 SwimMode = static_cast<uint8>(ESHCustomMovement::Swim);

	TAutoConsoleVariable<int32> CVarSHDebugSwim(
		TEXT("sh.Debug.Swim"),
		0,
		TEXT("1 = show the local player's swim state on screen (mode, sea level, waves, depth, immersion)."),
		ECVF_Cheat);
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

float USHCharacterMovementComponent::GetWaveSurfaceZ() const
{
	const UWorld* World = GetWorld();
	const USHWaterSubsystem* Water = World ? World->GetSubsystem<USHWaterSubsystem>() : nullptr;
	if (!Water || !UpdatedComponent)
	{
		return USHWaterSubsystem::NoWaterZ;
	}
	return Water->GetWaveSurfaceZ(UpdatedComponent->GetComponentLocation());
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

float USHCharacterMovementComponent::GetWaterDepthBelow() const
{
	const UWorld* World = GetWorld();
	if (!World || !UpdatedComponent || !CharacterOwner)
	{
		return -1.f;
	}
	const float SeaZ = GetWaterSurfaceZ();
	if (SeaZ <= USHWaterSubsystem::NoWaterZ)
	{
		return -1.f;
	}
	const FVector Start = UpdatedComponent->GetComponentLocation();
	const FVector End = Start - FVector(0.f, 0.f, FloorProbeDistance);
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHSwimFloorProbe), false, CharacterOwner);
	FCollisionResponseParams Response;
	InitCollisionParams(Params, Response);
	FHitResult Hit;
	if (!World->LineTraceSingleByChannel(Hit, Start, End, UpdatedComponent->GetCollisionObjectType(), Params, Response))
	{
		return -1.f;
	}
	return SeaZ - static_cast<float>(Hit.ImpactPoint.Z);
}

bool USHCharacterMovementComponent::IsHeadUnderwater() const
{
	if (!CharacterOwner)
	{
		return false;
	}
	return CharacterOwner->GetPawnViewLocation().Z < GetWaveSurfaceZ();
}

float USHCharacterMovementComponent::GetEyeOffset() const
{
	if (!CharacterOwner || !UpdatedComponent)
	{
		return 60.f;
	}
	const float Offset = CharacterOwner->GetPawnViewLocation().Z - UpdatedComponent->GetComponentLocation().Z;
	return FMath::Clamp(Offset, 20.f, 90.f);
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
	if (MovementMode == MOVE_Walking || MovementMode == MOVE_NavWalking)
	{
		const float Wade = SHSwimRules::WadeSpeedScale(GetImmersionDepth(), WadeStartDepth, WadeFullDepth, WadeMinSpeedScale);
		if (bWantsToSprint && !IsCrouching())
		{
			return SprintSpeed * Wade;
		}
		return Super::GetMaxSpeed() * Wade;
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
	const bool bCanEnter = MovementMode == MOVE_Walking || MovementMode == MOVE_NavWalking
		|| (MovementMode == MOVE_Falling && Velocity.Z <= 0.f); // not while climbing/jumping out
	if (!bCanEnter)
	{
		return;
	}
	const float Immersion = GetImmersionDepth();
	if (Immersion <= 0.f)
	{
		return; // dry feet: skip the floor probe
	}
	const float CapsuleHeight = CharacterOwner->GetCapsuleComponent()->GetScaledCapsuleHalfHeight() * 2.f;
	if (SHSwimRules::ShouldStartSwimming(GetWaterDepthBelow(), Immersion, CapsuleHeight,
		SwimEnterWaterDepth, SwimEnterImmersionFraction))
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
	const bool bWasSwimming = PreviousMovementMode == MOVE_Custom && PreviousCustomMode == SwimMode;
	const bool bIsSwimming = IsSwimmingInWater();
	if (bIsSwimming && PreviousMovementMode == MOVE_Falling)
	{
		// Splash: the water eats most of the fall speed.
		Velocity.Z *= 0.4f;
	}
	if (bIsSwimming != bWasSwimming)
	{
		StrokeAccumulator = 0.f;
		OnSwimmingChanged.Broadcast(bIsSwimming);
	}
}

void USHCharacterMovementComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	if (!CharacterOwner)
	{
		return;
	}
	// Cosmetic events, evaluated on every machine from the replicated position.
	const bool bHeadUnder = IsHeadUnderwater();
	if (bHeadUnder != bWasHeadUnderwater)
	{
		bWasHeadUnderwater = bHeadUnder;
		OnHeadUnderwaterChanged.Broadcast(bHeadUnder);
	}
	if (IsSwimmingInWater() && StrokeDistance > 1.f)
	{
		const float Speed = Velocity.Size();
		if (Speed > 60.f)
		{
			StrokeAccumulator += Speed * DeltaTime;
			if (StrokeAccumulator >= StrokeDistance)
			{
				StrokeAccumulator = FMath::Fmod(StrokeAccumulator, StrokeDistance);
				OnSwimStroke.Broadcast();
			}
		}
	}

#if !UE_BUILD_SHIPPING
	if (CVarSHDebugSwim.GetValueOnGameThread() > 0 && GEngine && CharacterOwner->IsLocallyControlled())
	{
		const UWorld* World = GetWorld();
		const USHWaterSubsystem* Water = World ? World->GetSubsystem<USHWaterSubsystem>() : nullptr;
		const FString ModeText = IsSwimmingInWater() ? FString(TEXT("SWIM")) : GetMovementName();
		const FString Text = FString::Printf(
			TEXT("[sh.Debug.Swim] mode=%s  sea=%s%s  seaZ=%.0f  waveZ=%.0f  feetImmersion=%.0f  depthBelow=%.0f  headUnder=%d  speed=%.0f  (enter>=%.0f exit<%.0f)"),
			*ModeText,
			(Water && Water->HasSea()) ? TEXT("yes") : TEXT("NO"),
			(Water && Water->HasPluginOcean()) ? TEXT(" (WaterBodyOcean)") : TEXT(" (SHOceanLevel)"),
			GetWaterSurfaceZ(), GetWaveSurfaceZ(), GetImmersionDepth(), GetWaterDepthBelow(),
			bHeadUnder ? 1 : 0, Velocity.Size(), SwimEnterWaterDepth, SwimExitWaterDepth);
		GEngine->AddOnScreenDebugMessage(static_cast<uint64>(reinterpret_cast<UPTRINT>(this)), 0.f, FColor::Cyan, Text);
	}
#endif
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

bool USHCharacterMovementComponent::TryClimbOut()
{
	UWorld* World = GetWorld();
	if (!World || !CharacterOwner || !UpdatedComponent)
	{
		return false;
	}
	const UCapsuleComponent* Capsule = CharacterOwner->GetCapsuleComponent();
	const float Radius = Capsule->GetScaledCapsuleRadius();
	const float HalfHeight = Capsule->GetScaledCapsuleHalfHeight();
	const FVector Center = UpdatedComponent->GetComponentLocation();
	const FVector Forward = CharacterOwner->GetActorForwardVector().GetSafeNormal2D();
	if (Forward.IsNearlyZero())
	{
		return false;
	}
	const float SeaZ = GetWaterSurfaceZ(); // flat: identical on client and server

	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHSwimClimb), false, CharacterOwner);
	FCollisionResponseParams Response;
	InitCollisionParams(Params, Response);
	const ECollisionChannel Channel = UpdatedComponent->GetCollisionObjectType();

	// Look down onto the ledge just in front of us.
	const FVector Probe = Center + Forward * (Radius + ClimbReach * 0.5f);
	const FVector Start(Probe.X, Probe.Y, SeaZ + ClimbMaxHeight + 30.f);
	const FVector End(Probe.X, Probe.Y, SeaZ - 30.f);
	FHitResult Hit;
	if (!World->SweepSingleByChannel(Hit, Start, End, FQuat::Identity, Channel,
		FCollisionShape::MakeSphere(Radius * 0.5f), Params, Response) || Hit.bStartPenetrating)
	{
		return false;
	}
	const float LedgeZ = static_cast<float>(Hit.ImpactPoint.Z);
	if (!SHSwimRules::CanClimbOut(LedgeZ - SeaZ, ClimbMaxHeight, static_cast<float>(Hit.ImpactNormal.Z), GetWalkableFloorZ()))
	{
		return false;
	}
	// Room to stand on it?
	const FVector StandAt(Probe.X, Probe.Y, LedgeZ + HalfHeight + 2.f);
	if (World->OverlapBlockingTestByChannel(StandAt, FQuat::Identity, Channel,
		FCollisionShape::MakeCapsule(Radius, HalfHeight), Params, Response))
	{
		return false;
	}

	const float FeetZ = static_cast<float>(Center.Z) - HalfHeight;
	const float Up = SHSwimRules::ClimbLaunchSpeed(FeetZ, LedgeZ, 25.f, GetGravityZ());
	Velocity = Forward * ClimbForwardSpeed + FVector(0.f, 0.f, Up);
	SetMovementMode(MOVE_Falling);
	return true;
}

void USHCharacterMovementComponent::PhysSwim(float DeltaTime, int32 Iterations)
{
	if (DeltaTime < MIN_TICK_TIME)
	{
		return;
	}

	const float WaveZ = GetWaveSurfaceZ();
	const FVector OldLocation = UpdatedComponent->GetComponentLocation();
	const float FloatZ = SHSwimRules::FloatCenterZ(WaveZ, GetEyeOffset(), EyesAboveWater);

	// Space at the surface in front of a raft or rock: climb out.
	if (CharacterOwner && CharacterOwner->bPressedJump && OldLocation.Z > FloatZ - 40.f && TryClimbOut())
	{
		StartNewPhysics(DeltaTime, Iterations);
		return;
	}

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
				// Spring to the float height: follows the waves, so the swimmer bobs with them.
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

	// Shallow water with ground under the feet: stand up and wade. Out of the sea entirely: fall.
	FFindFloorResult Floor;
	FindFloor(UpdatedComponent->GetComponentLocation(), Floor, false);
	if (SHSwimRules::ShouldStopSwimming(Floor.IsWalkableFloor(), GetWaterDepthBelow(), SwimExitWaterDepth))
	{
		SetMovementMode(MOVE_Walking);
	}
	else if (GetImmersionDepth() < 0.f && !Floor.IsWalkableFloor())
	{
		SetMovementMode(MOVE_Falling);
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
