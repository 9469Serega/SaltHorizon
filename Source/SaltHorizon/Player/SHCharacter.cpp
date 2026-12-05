#include "Player/SHCharacter.h"
#include "Player/SHCharacterMovementComponent.h"
#include "Survival/SHSurvivalComponent.h"
#include "Inventory/SHInventoryComponent.h"
#include "Interaction/SHInteractionComponent.h"
#include "Items/SHItemVisuals.h"
#include "Building/SHBuildComponent.h"
#include "Interaction/SHHookActor.h"
#include "Net/UnrealNetwork.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "EnhancedInputComponent.h"
#include "InputActionValue.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/PlayerController.h"
#include "Engine/World.h"
#include "TimerManager.h"
#include "Kismet/GameplayStatics.h"
#include "Engine/DamageEvents.h"
#include "CollisionQueryParams.h"

ASHCharacter::ASHCharacter(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer.SetDefaultSubobjectClass<USHCharacterMovementComponent>(ACharacter::CharacterMovementComponentName))
{
	PrimaryActorTick.bCanEverTick = true;

	Survival = CreateDefaultSubobject<USHSurvivalComponent>(TEXT("Survival"));
	Inventory = CreateDefaultSubobject<USHInventoryComponent>(TEXT("Inventory"));
	Interaction = CreateDefaultSubobject<USHInteractionComponent>(TEXT("Interaction"));
	Build = CreateDefaultSubobject<USHBuildComponent>(TEXT("Build"));

	HeldItemFP = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Held Item FP"));
	HeldItemFP->SetupAttachment(GetFirstPersonMesh(), FirstPersonHandSocket);
	HeldItemFP->SetCollisionProfileName(FName("NoCollision"));
	HeldItemFP->SetFirstPersonPrimitiveType(EFirstPersonPrimitiveType::FirstPerson);
	HeldItemFP->SetOnlyOwnerSee(true);
	HeldItemFP->SetCastShadow(false);

	HeldItemTP = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Held Item TP"));
	HeldItemTP->SetupAttachment(GetMesh(), ThirdPersonHandSocket);
	HeldItemTP->SetCollisionProfileName(FName("NoCollision"));
	HeldItemTP->SetFirstPersonPrimitiveType(EFirstPersonPrimitiveType::WorldSpaceRepresentation);
	HeldItemTP->SetOwnerNoSee(true);
}

void ASHCharacter::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME_CONDITION(ASHCharacter, ActiveHook, COND_OwnerOnly);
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
	// Sockets may be changed in the Blueprint after construction.
	HeldItemFP->AttachToComponent(GetFirstPersonMesh(), FAttachmentTransformRules::SnapToTargetNotIncludingScale, FirstPersonHandSocket);
	HeldItemTP->AttachToComponent(GetMesh(), FAttachmentTransformRules::SnapToTargetNotIncludingScale, ThirdPersonHandSocket);
	if (Inventory)
	{
		Inventory->OnHeldItemChanged.AddDynamic(this, &ASHCharacter::HandleHeldItemChanged);
		HandleHeldItemChanged(Inventory->GetHeldItem());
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
		Input->BindAction(UseAction, ETriggerEvent::Completed, this, &ASHCharacter::UseCompleted);
		Input->BindAction(UseAction, ETriggerEvent::Canceled, this, &ASHCharacter::UseCompleted);
	}
	if (BuildAction)
	{
		Input->BindAction(BuildAction, ETriggerEvent::Started, this, &ASHCharacter::BuildToggleStarted);
	}
	if (RotateAction)
	{
		Input->BindAction(RotateAction, ETriggerEvent::Started, this, &ASHCharacter::RotateStarted);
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
	// In water Space swims up; the jump press itself (bPressedJump, sent with the saved moves)
	// lets USHCharacterMovementComponent climb out onto a raft or rock in front.
	bSwimUpHeld = true;
	Super::DoJumpStart();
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
	if (!Inventory || !Survival || Survival->IsDead())
	{
		return;
	}
	if (Build && Build->IsBuilding())
	{
		Build->TryPlace();
		return;
	}
	if (HookItem != NAME_None && Inventory->GetHeldItem() == HookItem)
	{
		if (IsValid(ActiveHook))
		{
			ServerSetReel(true);
		}
		else
		{
			HookChargeStart = GetWorld()->GetTimeSeconds();
		}
		return;
	}
	if (Inventory->IsSlotConsumable(Inventory->GetSelectedSlot()))
	{
		Inventory->ServerUseSelected();
		return;
	}
	FSHItemRow Row;
	if (Inventory->GetItemData(Inventory->GetHeldItem(), Row) && Row.Kind == ESHItemKind::Tool)
	{
		ServerUseTool();
	}
}

void ASHCharacter::UseCompleted()
{
	if (HookChargeStart >= 0.f)
	{
		const float Charge = GetHookCharge();
		HookChargeStart = -1.f;
		if (Survival && !Survival->IsDead() && Inventory && Inventory->GetHeldItem() == HookItem)
		{
			ServerThrowHook(Charge);
		}
		return;
	}
	if (IsValid(ActiveHook))
	{
		ServerSetReel(false);
	}
}

float ASHCharacter::GetHookCharge() const
{
	if (HookChargeStart < 0.f || !GetWorld())
	{
		return 0.f;
	}
	return FMath::Clamp((GetWorld()->GetTimeSeconds() - HookChargeStart) / FMath::Max(HookChargeTime, 0.05f), 0.f, 1.f);
}

void ASHCharacter::ServerThrowHook_Implementation(float Charge)
{
	if (IsValid(ActiveHook) || !HookClass || !Inventory || !Survival || Survival->IsDead()
		|| Inventory->GetHeldItem() != HookItem)
	{
		return;
	}
	FVector Eyes;
	FRotator Rot;
	GetActorEyesViewPoint(Eyes, Rot);
	// Aim a little upwards so a level look still gives an arc.
	Rot.Pitch = FMath::Clamp(Rot.Pitch + 12.f, -60.f, 75.f);
	const FVector Dir = Rot.Vector();
	const FVector Start = Eyes + Dir * 60.f - FVector(0.f, 0.f, 20.f);

	FActorSpawnParameters Params;
	Params.Owner = this;
	Params.Instigator = this;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	ASHHookActor* Hook = GetWorld()->SpawnActor<ASHHookActor>(HookClass, Start, Dir.Rotation(), Params);
	if (!Hook)
	{
		return;
	}
	const float Speed = FMath::Lerp(HookSpeedMin, HookSpeedMax, FMath::Clamp(Charge, 0.f, 1.f));
	Hook->Launch(Dir * Speed + GetVelocity() * 0.5f);
	ActiveHook = Hook;
	MulticastToolSwing(HookItem, false, Start);
}

void ASHCharacter::ServerSetReel_Implementation(bool bReel)
{
	if (IsValid(ActiveHook))
	{
		ActiveHook->SetReeling(bReel);
	}
}

void ASHCharacter::BuildToggleStarted()
{
	if (Build && Survival && !Survival->IsDead())
	{
		HookChargeStart = -1.f;
		Build->ToggleBuildMode();
	}
}

void ASHCharacter::RotateStarted()
{
	if (Build && Build->IsBuilding())
	{
		Build->Rotate();
	}
}

void ASHCharacter::ServerUseTool_Implementation()
{
	if (!Inventory || !Survival || Survival->IsDead())
	{
		return;
	}
	const float Now = GetWorld()->GetTimeSeconds();
	if (Now - LastToolTime < ToolCooldown)
	{
		return;
	}
	const FName Item = Inventory->GetHeldItem();
	const FSHItemRow* Row = Inventory->FindItemRow(Item);
	if (!Row || Row->Kind != ESHItemKind::Tool)
	{
		return;
	}
	LastToolTime = Now;

	// Knife + coconut in the bag: crack it open (drink coconut_open with LMB afterwards).
	static const FName Knife(TEXT("knife"));
	static const FName Coconut(TEXT("coconut"));
	static const FName CoconutOpen(TEXT("coconut_open"));
	if (Item == Knife && Inventory->CountItem(Coconut) > 0 && Inventory->RemoveItem(Coconut, 1))
	{
		const int32 Left = Inventory->AddItem(CoconutOpen, 1);
		if (Left > 0)
		{
			Inventory->SpawnPickup(CoconutOpen, Left);
		}
		MulticastToolSwing(Item, false, GetActorLocation());
		return;
	}

	// Swing: hit what is in front of the eyes.
	FVector Eyes;
	FRotator Rot;
	GetActorEyesViewPoint(Eyes, Rot);
	const float Reach = Row->ReachCm > 0.f ? Row->ReachCm : 180.f;
	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHToolSwing), false, this);
	const bool bHit = GetWorld()->SweepSingleByChannel(Hit, Eyes, Eyes + Rot.Vector() * Reach, FQuat::Identity,
		ECC_Visibility, FCollisionShape::MakeSphere(8.f), Params);
	if (bHit && Hit.GetActor() && Row->Damage > 0.f)
	{
		UGameplayStatics::ApplyPointDamage(Hit.GetActor(), Row->Damage, Rot.Vector(), Hit, GetController(), this, nullptr);
	}
	MulticastToolSwing(Item, bHit, bHit ? FVector(Hit.ImpactPoint) : Eyes + Rot.Vector() * Reach);
}

void ASHCharacter::MulticastToolSwing_Implementation(FName Item, bool bHit, FVector_NetQuantize HitLocation)
{
	BP_OnToolSwing(Item, bHit, HitLocation);
}

void ASHCharacter::DropStarted()
{
	if (Build && Build->IsBuilding())
	{
		Build->TryRemove();
		return;
	}
	if (Inventory && Survival && !Survival->IsDead())
	{
		Inventory->ServerDropSlot(Inventory->GetSelectedSlot(), 1);
	}
}

void ASHCharacter::HotbarScroll(const FInputActionValue& Value)
{
	const float Axis = Value.Get<float>();
	if (Build && Build->IsBuilding() && Axis != 0.f)
	{
		Build->CyclePiece(Axis < 0.f ? 1 : -1);
		return;
	}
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
	HookChargeStart = -1.f;
	if (Build && Build->IsBuilding())
	{
		Build->ToggleBuildMode();
	}
	if (HasAuthority() && IsValid(ActiveHook))
	{
		ActiveHook->Destroy();
		ActiveHook = nullptr;
	}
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

void ASHCharacter::HandleHeldItemChanged(FName Item)
{
	// Put the hook away: it reels itself in.
	if (Item != HookItem)
	{
		HookChargeStart = -1.f;
		if (HasAuthority() && IsValid(ActiveHook))
		{
			ActiveHook->SetReeling(true);
		}
	}

	const FSHItemVisual* Visual = ItemVisuals ? ItemVisuals->Find(Item) : nullptr;
	UStaticMesh* ItemMesh = (Visual && !Visual->bHideInHand) ? Visual->Mesh.LoadSynchronous() : nullptr;
	const FTransform Offset = Visual ? Visual->HandOffset : FTransform::Identity;
	for (UStaticMeshComponent* Held : { HeldItemFP.Get(), HeldItemTP.Get() })
	{
		if (Held)
		{
			Held->SetStaticMesh(ItemMesh);
			Held->SetRelativeTransform(Offset);
			Held->SetVisibility(ItemMesh != nullptr);
		}
	}
}

void ASHCharacter::HandleRevived()
{
	if (UCharacterMovementComponent* Move = GetCharacterMovement())
	{
		Move->StopMovementImmediately();
		Move->SetMovementMode(MOVE_Walking);
	}
}
