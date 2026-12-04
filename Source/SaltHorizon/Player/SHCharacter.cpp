#include "Player/SHCharacter.h"
#include "Player/SHCharacterMovementComponent.h"
#include "Survival/SHSurvivalComponent.h"
#include "Inventory/SHInventoryComponent.h"
#include "Interaction/SHInteractionComponent.h"
#include "EnhancedInputComponent.h"
#include "InputActionValue.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/PlayerController.h"
#include "Engine/World.h"
#include "TimerManager.h"

ASHCharacter::ASHCharacter(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer.SetDefaultSubobjectClass<USHCharacterMovementComponent>(ACharacter::CharacterMovementComponentName))
{
	PrimaryActorTick.bCanEverTick = true;

	Survival = CreateDefaultSubobject<USHSurvivalComponent>(TEXT("Survival"));
	Inventory = CreateDefaultSubobject<USHInventoryComponent>(TEXT("Inventory"));
	Interaction = CreateDefaultSubobject<USHInteractionComponent>(TEXT("Interaction"));
}

USHCharacterMovementComponent* ASHCharacter::GetSHMovement() const
{
	return Cast<USHCharacterMovementComponent>(GetCharacterMovement());
}

void ASHCharacter::BeginPlay()
{
	Super::BeginPlay();
	if (Survival)
	{
		Survival->OnDied.AddDynamic(this, &ASHCharacter::HandleDied);
		Survival->OnRevived.AddDynamic(this, &ASHCharacter::HandleRevived);
	}
}

void ASHCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);

	UEnhancedInputComponent* Input = Cast<UEnhancedInputComponent>(PlayerInputComponent);
	if (!Input)
	{
		return;
	}
	if (SprintAction)
	{
		Input->BindAction(SprintAction, ETriggerEvent::Started, this, &ASHCharacter::SprintStarted);
		Input->BindAction(SprintAction, ETriggerEvent::Completed, this, &ASHCharacter::SprintCompleted);
	}
	if (DiveAction)
	{
		Input->BindAction(DiveAction, ETriggerEvent::Started, this, &ASHCharacter::DiveStarted);
		Input->BindAction(DiveAction, ETriggerEvent::Completed, this, &ASHCharacter::DiveCompleted);
	}
	if (InteractAction)
	{
		Input->BindAction(InteractAction, ETriggerEvent::Started, this, &ASHCharacter::InteractStarted);
	}
	if (UseAction)
	{
		Input->BindAction(UseAction, ETriggerEvent::Started, this, &ASHCharacter::UseStarted);
	}
	if (DropAction)
	{
		Input->BindAction(DropAction, ETriggerEvent::Started, this, &ASHCharacter::DropStarted);
	}
	if (HotbarScrollAction)
	{
		Input->BindAction(HotbarScrollAction, ETriggerEvent::Triggered, this, &ASHCharacter::HotbarScroll);
	}
	for (int32 i = 0; i < HotbarSlotActions.Num(); ++i)
	{
		if (HotbarSlotActions[i])
		{
			Input->BindActionValueLambda(HotbarSlotActions[i], ETriggerEvent::Started,
				[this, i](const FInputActionValue&)
				{
					if (Inventory)
					{
						Inventory->SelectHotbarSlot(i);
					}
				});
		}
	}
}

// ---------------------------------------------------------------- movement

void ASHCharacter::DoMove(float Right, float Forward)
{
	USHCharacterMovementComponent* Move = GetSHMovement();
	if (!GetController() || !Move || !Move->IsSwimmingInWater())
	{
		Super::DoMove(Right, Forward);
		return;
	}

	// In water forward follows the camera pitch: look down and swim to dive.
	const FRotator Control = GetControlRotation().GetNormalized();
	const FRotator Yaw(0.f, Control.Yaw, 0.f);
	FVector ForwardDir = Control.Vector();
	if (!Move->IsHeadUnderwater() && Control.Pitch > -SurfaceDivePitch)
	{
		ForwardDir = Yaw.Vector(); // stay on the surface unless looking well down
	}
	AddMovementInput(FRotationMatrix(Yaw).GetUnitAxis(EAxis::Y), Right);
	AddMovementInput(ForwardDir, Forward);
}

void ASHCharacter::DoJumpStart()
{
	const USHCharacterMovementComponent* Move = GetSHMovement();
	bSwimUpHeld = true;
	if (!Move || !Move->IsSwimmingInWater())
	{
		Super::DoJumpStart();
	}
}

void ASHCharacter::DoJumpEnd()
{
	bSwimUpHeld = false;
	Super::DoJumpEnd();
}

void ASHCharacter::DiveStarted()
{
	bSwimDownHeld = true;
}

void ASHCharacter::DiveCompleted()
{
	bSwimDownHeld = false;
}

void ASHCharacter::SprintStarted()
{
	USHCharacterMovementComponent* Move = GetSHMovement();
	if (Move && Survival && Survival->GetVitals().Energy >= MinSprintEnergy)
	{
		Move->SetSprinting(true);
	}
}

void ASHCharacter::SprintCompleted()
{
	if (USHCharacterMovementComponent* Move = GetSHMovement())
	{
		Move->SetSprinting(false);
	}
}

void ASHCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	if (!IsLocallyControlled())
	{
		return;
	}
	USHCharacterMovementComponent* Move = GetSHMovement();
	if (!Move)
	{
		return;
	}
	if (Move->IsSwimmingInWater())
	{
		const float Vertical = (bSwimUpHeld ? 1.f : 0.f) - (bSwimDownHeld ? 1.f : 0.f);
		if (Vertical != 0.f)
		{
			AddMovementInput(FVector::UpVector, Vertical);
		}
	}
	// Out of energy: stop running.
	if (Move->IsSprinting() && Survival && Survival->GetVitals().Energy <= 0.f)
	{
		Move->SetSprinting(false);
	}
}

// ---------------------------------------------------------------- actions

void ASHCharacter::InteractStarted()
{
	if (Interaction && !(Survival && Survival->IsDead()))
	{
		Interaction->TryInteract();
	}
}

void ASHCharacter::UseStarted()
{
	if (Inventory && Survival && !Survival->IsDead() && Inventory->IsSlotConsumable(Inventory->GetSelectedSlot()))
	{
		Inventory->ServerUseSelected();
	}
}

void ASHCharacter::DropStarted()
{
	if (Inventory && Survival && !Survival->IsDead())
	{
		Inventory->ServerDropSlot(Inventory->GetSelectedSlot(), 1);
	}
}

void ASHCharacter::HotbarScroll(const FInputActionValue& Value)
{
	const float Axis = Value.Get<float>();
	if (Inventory && Axis != 0.f)
	{
		// Wheel down = next slot.
		Inventory->CycleHotbar(Axis < 0.f ? 1 : -1);
	}
}

void ASHCharacter::HandleDied(FName Cause)
{
	if (USHCharacterMovementComponent* Move = GetSHMovement())
	{
		Move->SetSprinting(false);
		Move->DisableMovement();
	}
	bSwimUpHeld = false;
	bSwimDownHeld = false;
	BP_OnDied(Cause);

	if (HasAuthority())
	{
		GetWorldTimerManager().SetTimer(RespawnTimer, this, &ASHCharacter::Respawn, RespawnDelay, false);
	}
}

void ASHCharacter::Respawn()
{
	if (!HasAuthority() || !Survival)
	{
		return;
	}
	GetWorldTimerManager().ClearTimer(RespawnTimer);

	FVector Location = GetActorLocation();
	FRotator Rotation = GetActorRotation();
	if (AGameModeBase* GameMode = GetWorld()->GetAuthGameMode())
	{
		if (AActor* Start = GameMode->FindPlayerStart(GetController()))
		{
			Location = Start->GetActorLocation();
			Rotation = FRotator(0.f, Start->GetActorRotation().Yaw, 0.f);
		}
	}
	TeleportTo(Location, Rotation);
	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		PC->ClientSetRotation(Rotation);
	}
	Survival->Revive(); // -> HandleRevived on server and clients
}

void ASHCharacter::HandleRevived()
{
	if (UCharacterMovementComponent* Move = GetCharacterMovement())
	{
		Move->StopMovementImmediately();
		Move->SetMovementMode(MOVE_Walking);
	}
}
