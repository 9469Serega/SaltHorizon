#include "Player/SHCharacter.h"
#include "SaltHorizonPlayerController.h"
#include "Player/SHFaceAnimInstance.h"
#include "UI/SHSettings.h"
#include "Camera/CameraComponent.h"
#include "Player/SHCharacterMovementComponent.h"
#include "Player/SHFPArmsAnimInstance.h"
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
#include "Camera/CameraComponent.h"
#include "Components/AudioComponent.h"
#include "Components/CapsuleComponent.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimMontage.h"
#include "Animation/AnimSequence.h"
#include "Sound/SoundBase.h"
#include "UObject/ConstructorHelpers.h"
#include "Components/ChildActorComponent.h"
#include "Camera/CameraActor.h"
#include "Inventory/SHCraftingComponent.h"
#include "Building/SHRaft.h"
#include "Building/SHBuildable.h"
#include "Engine/StaticMesh.h"
#include "World/SHWeatherSubsystem.h"
#include "World/SHWaterSubsystem.h"

namespace
{
	// What a footstep or a tool hit touched (T63).
	enum ESHSurface : uint8 { Surf_None = 0, Surf_Sand, Surf_Grass, Surf_Wood, Surf_Rock, Surf_Leaves };

	uint8 ClassifySurface(const FHitResult& Hit, float GrassMinZ)
	{
		const AActor* A = Hit.GetActor();
		if (!A)
		{
			return Surf_None;
		}
		if (A->IsA<ASHRaft>() || A->IsA<ASHBuildable>())
		{
			return Surf_Wood;
		}
		FString Name;
		if (const UStaticMeshComponent* SMC = Cast<UStaticMeshComponent>(Hit.GetComponent()))
		{
			if (const UStaticMesh* Mesh = SMC->GetStaticMesh())
			{
				Name = Mesh->GetName();
			}
		}
		for (const TCHAR* Key : { TEXT("Rock"), TEXT("Stone"), TEXT("Boulder"), TEXT("Coral"), TEXT("Cliff") })
		{
			if (Name.Contains(Key))
			{
				return Surf_Rock;
			}
		}
		for (const TCHAR* Key : { TEXT("Palm"), TEXT("Wood"), TEXT("Log"), TEXT("Plank"), TEXT("Raft"), TEXT("Wreck"), TEXT("Hull"), TEXT("Crate"), TEXT("Barrel"), TEXT("Trunk") })
		{
			if (Name.Contains(Key))
			{
				return Surf_Wood;
			}
		}
		for (const TCHAR* Key : { TEXT("Bush"), TEXT("Banana"), TEXT("Fern"), TEXT("Grass"), TEXT("Leaf"), TEXT("Litter") })
		{
			if (Name.Contains(Key))
			{
				return Surf_Leaves;
			}
		}
		return Hit.ImpactPoint.Z > GrassMinZ ? Surf_Grass : Surf_Sand;
	}

	void PlayFeedback2D(const UObject* Ctx, USoundBase* Sound)
	{
		if (Sound)
		{
			UE_LOG(LogTemp, Verbose, TEXT("SHSound 2D %s"), *Sound->GetName());
			UGameplayStatics::PlaySound2D(Ctx, Sound);
		}
	}

	void PlayFeedbackAt(const UObject* Ctx, USoundBase* Sound, const FVector& At, float Volume = 1.f)
	{
		if (Sound)
		{
			UE_LOG(LogTemp, Verbose, TEXT("SHSound 3D %s"), *Sound->GetName());
			UGameplayStatics::PlaySoundAtLocation(Ctx, Sound, At, Volume);
		}
	}
}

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

	BodyVisual = CreateDefaultSubobject<UChildActorComponent>(TEXT("Body Visual"));
	BodyVisual->SetupAttachment(GetMesh());
	for (TObjectPtr<USkeletalMeshComponent>* Slot : { &FPArmsVisual, &FPSleevesVisual })
	{
		USkeletalMeshComponent* V = CreateDefaultSubobject<USkeletalMeshComponent>(Slot == &FPArmsVisual ? TEXT("FP Arms Visual") : TEXT("FP Sleeves Visual"));
		V->SetupAttachment(GetFirstPersonMesh());
		V->SetOnlyOwnerSee(true);
		V->SetFirstPersonPrimitiveType(EFirstPersonPrimitiveType::FirstPerson);
		V->SetCollisionProfileName(FName("NoCollision"));
		V->SetCastShadow(false);
		*Slot = V;
	}
	FPArmsVisualMesh = TSoftObjectPtr<USkeletalMesh>(FSoftObjectPath(TEXT("/Game/SaltHorizon/Characters/MetaHuman/FP/SK_MH_FPArms.SK_MH_FPArms")));
	// FPSleevesVisualMesh: empty, the survivor wears short sleeves (set it for a long-sleeved outfit)
	BodyVisualClass = TSoftClassPtr<AActor>(FSoftObjectPath(TEXT("/Game/SaltHorizon/Characters/MetaHuman/Survivor/Survivor/BP_Survivor.BP_Survivor_C")));

	// Default animation/sound assets (T51 montages, T27/T50 cues); the Blueprint may override them.
	static ConstructorHelpers::FObjectFinder<UAnimMontage> StrikeFinder(TEXT("/Game/SaltHorizon/Characters/FPArms/AM_FP_Strike.AM_FP_Strike"));
	static ConstructorHelpers::FObjectFinder<UAnimMontage> SwimFinder(TEXT("/Game/SaltHorizon/Characters/FPArms/AM_FP_Swim.AM_FP_Swim"));
	static ConstructorHelpers::FObjectFinder<USoundBase> StepFinder(TEXT("/Game/SaltHorizon/Audio/SC_Step_Sand.SC_Step_Sand"));
	static ConstructorHelpers::FObjectFinder<USoundBase> StepWaterFinder(TEXT("/Game/SaltHorizon/Audio/SC_Step_Water.SC_Step_Water"));
	static ConstructorHelpers::FObjectFinder<USoundBase> StrokeFinder(TEXT("/Game/SaltHorizon/Audio/Underwater/SC_Swim_Stroke.SC_Swim_Stroke"));
	static ConstructorHelpers::FObjectFinder<USoundBase> SwingFinder(TEXT("/Game/SaltHorizon/Audio/SC_Tool_Swing.SC_Tool_Swing"));
	static ConstructorHelpers::FObjectFinder<USoundBase> SplashFinder(TEXT("/Game/SaltHorizon/Audio/SC_Water_Splash.SC_Water_Splash"));
	static ConstructorHelpers::FObjectFinder<USoundBase> UnderwaterFinder(TEXT("/Game/SaltHorizon/Audio/Underwater/SC_Underwater_Ambience.SC_Underwater_Ambience"));
	static ConstructorHelpers::FObjectFinder<UAnimSequence> StrikeSeqFinder(TEXT("/Game/SaltHorizon/Characters/FPArms/A_FP_Strike.A_FP_Strike"));
	static ConstructorHelpers::FObjectFinder<UAnimSequence> SwimSeqFinder(TEXT("/Game/SaltHorizon/Characters/FPArms/A_FP_Swim.A_FP_Swim"));
	StrikeAnimFP = StrikeSeqFinder.Object;
	SwimAnimFP = SwimSeqFinder.Object;
	StrikeMontage = StrikeFinder.Object;
	SwimStrokeMontage = SwimFinder.Object;
	FootstepSound = StepFinder.Object;
	FootstepWaterSound = StepWaterFinder.Object;
	SwimStrokeSound = StrokeFinder.Object;
	ToolSwingSound = SwingFinder.Object;
	WaterSplashSound = SplashFinder.Object;
	UnderwaterAmbienceSound = UnderwaterFinder.Object;

	// T63 action sounds
	static ConstructorHelpers::FObjectFinder<USoundBase> GrassFinder(TEXT("/Game/SaltHorizon/Audio/SC_Step_Grass.SC_Step_Grass"));
	static ConstructorHelpers::FObjectFinder<USoundBase> WoodFinder(TEXT("/Game/SaltHorizon/Audio/SC_Step_Wood.SC_Step_Wood"));
	static ConstructorHelpers::FObjectFinder<USoundBase> RockFinder(TEXT("/Game/SaltHorizon/Audio/SC_Step_Rock.SC_Step_Rock"));
	static ConstructorHelpers::FObjectFinder<USoundBase> PickupFinder(TEXT("/Game/SaltHorizon/Audio/Actions/SC_Item_Pickup.SC_Item_Pickup"));
	static ConstructorHelpers::FObjectFinder<USoundBase> EatFinder(TEXT("/Game/SaltHorizon/Audio/Actions/SC_Eat.SC_Eat"));
	static ConstructorHelpers::FObjectFinder<USoundBase> DrinkFinder(TEXT("/Game/SaltHorizon/Audio/Actions/SC_Drink.SC_Drink"));
	static ConstructorHelpers::FObjectFinder<USoundBase> CraftFinder(TEXT("/Game/SaltHorizon/Audio/Actions/SC_Craft_Done.SC_Craft_Done"));
	static ConstructorHelpers::FObjectFinder<USoundBase> PlaceFinder(TEXT("/Game/SaltHorizon/Audio/Actions/SC_Build_Place.SC_Build_Place"));
	static ConstructorHelpers::FObjectFinder<USoundBase> DiveFinder(TEXT("/Game/SaltHorizon/Audio/Actions/SC_Dive_Under.SC_Dive_Under"));
	static ConstructorHelpers::FObjectFinder<USoundBase> GaspFinder(TEXT("/Game/SaltHorizon/Audio/Actions/SC_Surface_Gasp.SC_Surface_Gasp"));
	static ConstructorHelpers::FObjectFinder<USoundBase> ClickFinder(TEXT("/Game/SaltHorizon/Audio/UI/SC_UI_Click.SC_UI_Click"));
	static ConstructorHelpers::FObjectFinder<USoundBase> HitWoodFinder(TEXT("/Game/SaltHorizon/Audio/Actions/SC_Chop_Wood.SC_Chop_Wood"));
	static ConstructorHelpers::FObjectFinder<USoundBase> HitStoneFinder(TEXT("/Game/SaltHorizon/Audio/Actions/SC_Hit_Stone.SC_Hit_Stone"));
	static ConstructorHelpers::FObjectFinder<USoundBase> HitLeavesFinder(TEXT("/Game/SaltHorizon/Audio/Actions/SC_Harvest_Leaves.SC_Harvest_Leaves"));
	FootstepGrassSound = GrassFinder.Object;
	FootstepWoodSound = WoodFinder.Object;
	FootstepRockSound = RockFinder.Object;
	PickupSound = PickupFinder.Object;
	EatSound = EatFinder.Object;
	DrinkSound = DrinkFinder.Object;
	CraftDoneSound = CraftFinder.Object;
	BuildPlaceSound = PlaceFinder.Object;
	DiveUnderSound = DiveFinder.Object;
	SurfaceGaspSound = GaspFinder.Object;
	HotbarSelectSound = ClickFinder.Object;
	HitWoodSound = HitWoodFinder.Object;
	HitStoneSound = HitStoneFinder.Object;
	HitLeavesSound = HitLeavesFinder.Object;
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
	if (UCameraComponent* Camera = GetFirstPersonCameraComponent())
	{
		Camera->SetFieldOfView(FSHPlayerSettings::Get().FieldOfView);
	}
	if (Survival)
	{
		Survival->OnDied.AddDynamic(this, &ASHCharacter::HandleDied);
		Survival->OnRevived.AddDynamic(this, &ASHCharacter::HandleRevived);
	}
	// Sockets may be changed in the Blueprint after construction.
	HeldItemFP->AttachToComponent(GetFirstPersonMesh(), FAttachmentTransformRules::SnapToTargetNotIncludingScale, FirstPersonHandSocket);
	HeldItemTP->AttachToComponent(GetMesh(), FAttachmentTransformRules::SnapToTargetNotIncludingScale, ThirdPersonHandSocket);
	SetupBodyVisual();
	SetupFPArmsVisual();
	if (Inventory)
	{
		Inventory->OnHeldItemChanged.AddDynamic(this, &ASHCharacter::HandleHeldItemChanged);
		HandleHeldItemChanged(Inventory->GetHeldItem());
		Inventory->OnInventoryChanged.AddDynamic(this, &ASHCharacter::HandleInventoryChanged);
		Inventory->OnItemUsed.AddDynamic(this, &ASHCharacter::HandleItemUsed);
		Inventory->OnSelectedSlotChanged.AddDynamic(this, &ASHCharacter::HandleSelectedSlotChanged);
	}
	if (USHCraftingComponent* Crafting = FindComponentByClass<USHCraftingComponent>())
	{
		Crafting->OnCraftQueueChanged.AddDynamic(this, &ASHCharacter::HandleCraftQueueChanged);
	}
	if (USHCharacterMovementComponent* Move = GetSHMovement())
	{
		Move->OnSwimStroke.AddDynamic(this, &ASHCharacter::HandleSwimStroke);
		Move->OnSwimmingChanged.AddDynamic(this, &ASHCharacter::HandleSwimmingChanged);
		Move->OnHeadUnderwaterChanged.AddDynamic(this, &ASHCharacter::HandleHeadUnderwaterChanged);
	}
	LastControlRot = GetControlRotation();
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

	UpdateFootsteps(DeltaSeconds);
	if (!IsLocallyControlled())
	{
		return;
	}
	UpdateViewFeel(DeltaSeconds);
	UpdateFPArmsMode();
	UpdateActionSounds();
	USHCharacterMovementComponent* Move = GetSHMovement();
	if (!Move)
	{
		return;
	}
	UpdateSeaCurrent(DeltaSeconds, Move->IsSwimmingInWater());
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
	MulticastToolSwing(HookItem, false, Start, Surf_None);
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
	if (Inventory->IsHeldToolBroken())
	{
		if (ASaltHorizonPlayerController* PC = Cast<ASaltHorizonPlayerController>(GetController()))
		{
			PC->ShowToast(FText::Format(NSLOCTEXT("SaltHorizonHUD", "ToolBroken", "{0} сломан — почините: Tab, выберите его и нажмите R"), Row->DisplayName));
		}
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
		MulticastToolSwing(Item, false, GetActorLocation(), Surf_None);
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
	if (bHit && Inventory->WearHeldTool())
	{
		if (ASaltHorizonPlayerController* PC = Cast<ASaltHorizonPlayerController>(GetController()))
		{
			PC->ShowToast(FText::Format(NSLOCTEXT("SaltHorizonHUD", "ToolJustBroke", "{0} сломался"), Row->DisplayName));
		}
	}
	MulticastToolSwing(Item, bHit, bHit ? FVector(Hit.ImpactPoint) : Eyes + Rot.Vector() * Reach, bHit ? ClassifySurface(Hit, GrassMinZ) : uint8(Surf_None));
}

void ASHCharacter::MulticastToolSwing_Implementation(FName Item, bool bHit, FVector_NetQuantize HitLocation, uint8 HitSurface)
{
	PlayArmsMontage(StrikeMontage, false);
	if (USHFPArmsAnimInstance* Arms = GetFPArms())
	{
		if (IsLocallyControlled())
		{
			Arms->PlayStrike(Item);
		}
	}
	else
	{
		PlayFPOneShot(StrikeAnimFP);
	}
	if (ToolSwingSound)
	{
		UGameplayStatics::PlaySoundAtLocation(this, ToolSwingSound, GetPawnViewLocation());
	}
	if (bHit)
	{
		if (USoundBase* HitSound = GetSurfaceSound(HitSurface, false))
		{
			// The blade lands a moment after the swing starts.
			FTimerHandle Unused;
			TWeakObjectPtr<ASHCharacter> Self(this);
			const FVector At = HitLocation;
			GetWorldTimerManager().SetTimer(Unused, [Self, HitSound, At]()
			{
				if (Self.IsValid())
				{
					PlayFeedbackAt(Self.Get(), HitSound, At);
				}
			}, 0.16f, false);
		}
	}
	BP_OnToolSwing(Item, bHit, HitLocation);
}

// ---------------------------------------------------------------- first person feel (T62/T63)

void ASHCharacter::PlayArmsMontage(UAnimMontage* Montage, bool bOnlyIfIdle)
{
	if (!Montage)
	{
		return;
	}
	// Third person body (ABP_Unarmed has DefaultSlot).
	UAnimInstance* Anim = GetMesh() ? GetMesh()->GetAnimInstance() : nullptr;
	if (Anim && !(bOnlyIfIdle && Anim->Montage_IsPlaying(nullptr)))
	{
		Anim->Montage_Play(Montage, 1.f);
	}
}

void ASHCharacter::PlayFPOneShot(UAnimSequence* AnimSeq)
{
	USkeletalMeshComponent* FP = GetFirstPersonMesh();
	if (!AnimSeq || !FP || !IsLocallyControlled())
	{
		return;
	}
	if (USHFPArmsAnimInstance* Arms = GetFPArms())
	{
		Arms->PlayAction(AnimSeq);   // T67 arms blend it themselves; never swap them out for a single node
		return;
	}
	bFPOneShot = true;
	bFPSwimLoop = false;
	FP->PlayAnimation(AnimSeq, false);
	GetWorldTimerManager().SetTimer(FPOneShotTimer, this, &ASHCharacter::RestoreFPAnimBlueprint, FMath::Max(AnimSeq->GetPlayLength() - 0.05f, 0.1f), false);
}

void ASHCharacter::RestoreFPAnimBlueprint()
{
	bFPOneShot = false;
	bFPSwimLoop = false;
	if (USkeletalMeshComponent* FP = GetFirstPersonMesh())
	{
		FP->SetAnimationMode(EAnimationMode::AnimationBlueprint);
	}
	UpdateFPArmsMode();
}

USHFPArmsAnimInstance* ASHCharacter::GetFPArms() const
{
	USkeletalMeshComponent* FP = GetFirstPersonMesh();
	return FP ? Cast<USHFPArmsAnimInstance>(FP->GetAnimInstance()) : nullptr;
}

void ASHCharacter::UpdateFPArmsMode()
{
	USkeletalMeshComponent* FP = GetFirstPersonMesh();
	USHCharacterMovementComponent* Move = GetSHMovement();
	if (GetFPArms())
	{
		return; // T67: swimming, walking, jumping are blended by USHFPArmsAnimInstance
	}
	if (!FP || !Move || bFPOneShot || !SwimAnimFP)
	{
		return;
	}
	const bool bSwim = Move->IsSwimmingInWater();
	if (bSwim && !bFPSwimLoop)
	{
		bFPSwimLoop = true;
		FP->PlayAnimation(SwimAnimFP, true);
	}
	else if (!bSwim && bFPSwimLoop)
	{
		bFPSwimLoop = false;
		FP->SetAnimationMode(EAnimationMode::AnimationBlueprint);
	}
	if (bFPSwimLoop)
	{
		// Slow treading when floating, full strokes when swimming at speed.
		const float Rel = GetVelocity().Size() / FMath::Max(Move->MaxSwimSpeed, 1.f);
		FP->SetPlayRate(FMath::Lerp(0.35f, 1.15f, FMath::Clamp(Rel, 0.f, 1.f)));
	}
}

void ASHCharacter::HandleSwimStroke()
{
	PlayArmsMontage(SwimStrokeMontage, true);
	if (SwimStrokeSound)
	{
		UGameplayStatics::PlaySoundAtLocation(this, SwimStrokeSound, GetActorLocation(), 0.8f);
	}
}

void ASHCharacter::HandleSwimmingChanged(bool bSwimming)
{
	if (WaterSplashSound && GetWorld() && GetWorld()->GetTimeSeconds() > 2.f)
	{
		UGameplayStatics::PlaySoundAtLocation(this, WaterSplashSound, GetActorLocation(), bSwimming ? 1.f : 0.6f);
	}
	if (!bSwimming && SwimStrokeMontage)
	{
		for (USkeletalMeshComponent* SkelMesh : { GetFirstPersonMesh(), GetMesh() })
		{
			if (UAnimInstance* Anim = SkelMesh ? SkelMesh->GetAnimInstance() : nullptr)
			{
				Anim->Montage_Stop(0.2f, SwimStrokeMontage);
			}
		}
	}
	StepAccumCm = 0.f;
}

void ASHCharacter::HandleHeadUnderwaterChanged(bool bUnderwater)
{
	if (!IsLocallyControlled())
	{
		return;
	}
	const float Now = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.f;
	if (bUnderwater)
	{
		HeadUnderSince = Now;
		if (DiveUnderSound && Now > 2.f)
		{
			PlayFeedback2D(this, DiveUnderSound);
		}
	}
	else
	{
		if (SurfaceGaspSound && HeadUnderSince >= 0.f && Now - HeadUnderSince > 3.f)
		{
			PlayFeedback2D(this, SurfaceGaspSound);
		}
		HeadUnderSince = -1.f;
	}
	if (!UnderwaterAmbienceSound)
	{
		return;
	}
	if (bUnderwater)
	{
		if (!UnderwaterAudio)
		{
			UnderwaterAudio = UGameplayStatics::SpawnSound2D(this, UnderwaterAmbienceSound, 1.f, 1.f, 0.f, nullptr, false, false);
		}
		if (UnderwaterAudio)
		{
			UnderwaterAudio->FadeIn(0.35f, 1.f);
		}
	}
	else if (UnderwaterAudio)
	{
		UnderwaterAudio->FadeOut(0.5f, 0.f);
	}
}

void ASHCharacter::Landed(const FHitResult& Hit)
{
	Super::Landed(Hit);
	const float FallSpeed = FMath::Abs(GetVelocity().Z);
	LandDipCm = FMath::Clamp(FallSpeed / 120.f, 0.f, 6.f);
	USoundBase* LandSound = GetSurfaceSound(ClassifySurface(Hit, GrassMinZ), true);
	if (LandSound && FallSpeed > 250.f)
	{
		UGameplayStatics::PlaySoundAtLocation(this, LandSound, Hit.ImpactPoint, 1.2f, 0.9f);
	}
}

void ASHCharacter::UpdateFootsteps(float DeltaSeconds)
{
	USHCharacterMovementComponent* Move = GetSHMovement();
	if (!Move || !Move->IsMovingOnGround() || (Survival && Survival->IsDead()))
	{
		StepAccumCm = 0.f;
		return;
	}
	const float Speed = GetVelocity().Size2D();
	if (Speed < 60.f)
	{
		StepAccumCm = FMath::Min(StepAccumCm, StepLengthCm * 0.5f);
		return;
	}
	// Running strides are longer, but come faster.
	const float Stride = StepLengthCm * (Speed > 450.f ? 1.25f : 1.f);
	StepAccumCm += Speed * DeltaSeconds;
	if (StepAccumCm < Stride)
	{
		return;
	}
	StepAccumCm -= Stride;
	const bool bWet = Move->GetImmersionDepth() > 6.f;
	USoundBase* Sound = nullptr;
	if (bWet && FootstepWaterSound)
	{
		Sound = FootstepWaterSound;
	}
	else
	{
		Sound = GetSurfaceSound(ClassifySurface(Move->CurrentFloor.HitResult, GrassMinZ), true);
	}
	if (Sound)
	{
		const FVector Feet = GetActorLocation() - FVector(0.f, 0.f, GetCapsuleComponent()->GetScaledCapsuleHalfHeight());
		const float Volume = FMath::GetMappedRangeValueClamped(FVector2D(100.f, 600.f), FVector2D(0.45f, 0.95f), Speed);
		PlayFeedbackAt(this, Sound, Feet, Volume);
	}
}

void ASHCharacter::UpdateViewFeel(float DeltaSeconds)
{
	UCameraComponent* Cam = GetFirstPersonCameraComponent();
	USHCharacterMovementComponent* Move = GetSHMovement();
	if (!Cam || !Move || DeltaSeconds <= 0.f)
	{
		return;
	}
	const float Time = GetWorld()->GetTimeSeconds();

	// Arms trail the look direction: the view leads a little, the arms (attached to the body) follow.
	const FRotator Control = GetControlRotation();
	const FRotator Delta = (Control - LastControlRot).GetNormalized();
	LastControlRot = Control;
	const FVector2D Rate(Delta.Yaw / DeltaSeconds, Delta.Pitch / DeltaSeconds);
	const FVector2D Target(FMath::Clamp(Rate.X / 360.f, -1.f, 1.f) * LookSwayDeg, FMath::Clamp(Rate.Y / 360.f, -1.f, 1.f) * LookSwayDeg * 0.6f);
	SwayDeg = FMath::Vector2DInterpTo(SwayDeg, Target, DeltaSeconds, 7.f);

	// Walk bob (two dips per stride), stronger when sprinting; gentle float while swimming.
	const float Speed = GetVelocity().Size2D();
	const bool bWalking = Move->IsMovingOnGround() && Speed > 60.f;
	BobBlend = FMath::FInterpTo(BobBlend, bWalking ? 1.f : 0.f, DeltaSeconds, 6.f);
	if (bWalking)
	{
		BobPhase += Speed * DeltaSeconds / FMath::Max(StepLengthCm, 1.f) * PI;
	}
	const float Sprint = Speed > 450.f ? 1.7f : 1.f;
	float Z = (FMath::Cos(2.f * BobPhase) - 1.f) * 0.5f * WalkBobCm * Sprint * BobBlend;
	float Y = FMath::Sin(BobPhase) * WalkBobCm * 0.55f * Sprint * BobBlend;
	float Roll = FMath::Sin(BobPhase) * 0.25f * Sprint * BobBlend;
	if (Move->IsSwimmingInWater() && !Move->IsHeadUnderwater())
	{
		Z += FMath::Sin(Time * 1.7f) * 1.6f;
		Roll += FMath::Sin(Time * 0.9f) * 0.7f;
	}
	else
	{
		Z += FMath::Sin(Time * 1.6f) * 0.15f; // breathing
	}
	LandDipCm = FMath::FInterpTo(LandDipCm, 0.f, DeltaSeconds, 7.f);
	Z -= LandDipCm;

	Cam->ClearAdditiveOffset();
	Cam->AddAdditiveOffset(FTransform(FRotator(SwayDeg.Y, SwayDeg.X, Roll), FVector(0.f, Y, Z)), 0.f);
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
	if (USHFPArmsAnimInstance* Arms = GetFPArms())
	{
		Arms->SetHeldItem(Item);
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

// ---------------------------------------------------------------- action sounds (T63)

USoundBase* ASHCharacter::GetSurfaceSound(uint8 Surface, bool bStep) const
{
	switch (Surface)
	{
	case Surf_Grass:  return bStep ? FootstepGrassSound.Get() : HitLeavesSound.Get();
	case Surf_Wood:   return bStep ? FootstepWoodSound.Get() : HitWoodSound.Get();
	case Surf_Rock:   return bStep ? FootstepRockSound.Get() : HitStoneSound.Get();
	case Surf_Leaves: return bStep ? FootstepGrassSound.Get() : HitLeavesSound.Get();
	case Surf_Sand:   return bStep ? FootstepSound.Get() : HitLeavesSound.Get();
	default:          return bStep ? FootstepSound.Get() : nullptr;
	}
}

int32 ASHCharacter::CountAllItems() const
{
	int32 Total = 0;
	if (Inventory)
	{
		for (const FSHItemStack& Stack : Inventory->GetSlots())
		{
			Total += Stack.IsEmpty() ? 0 : Stack.Count;
		}
	}
	return Total;
}

int32 ASHCharacter::CountCraftQueue() const
{
	const USHCraftingComponent* Crafting = FindComponentByClass<USHCraftingComponent>();
	return Crafting ? Crafting->GetCraftQueue().Num() : 0;
}

void ASHCharacter::HandleInventoryChanged()
{
	bInventoryDirty = true;
}

void ASHCharacter::HandleCraftQueueChanged()
{
	bInventoryDirty = true;
}

void ASHCharacter::UpdateSeaCurrent(float DeltaSeconds, bool bSwimming)
{
	UWorld* World = GetWorld();
	const USHWeatherSubsystem* Weather = World ? World->GetSubsystem<USHWeatherSubsystem>() : nullptr;
	if (!bSwimming || !Weather)
	{
		CurrentPush = FVector::ZeroVector;
		SeaDepthProbeTimer = 0.f;
		return;
	}
	SeaDepthProbeTimer -= DeltaSeconds;
	if (SeaDepthProbeTimer <= 0.f)
	{
		SeaDepthProbeTimer = 0.5f;
		const USHWaterSubsystem* Water = World->GetSubsystem<USHWaterSubsystem>();
		const float SurfaceZ = Water ? Water->GetWaterSurfaceZ(GetActorLocation()) : GetActorLocation().Z;
		float FloorZ = 0.f;
		SeaDepthCm = USHWeatherSubsystem::TraceGround(World, GetActorLocation(), FloorZ) ? SurfaceZ - FloorZ : 5000.f;
	}
	CurrentPush = Weather->GetCurrent(GetActorLocation(), SeaDepthCm);
	if (!CurrentPush.IsNearlyZero())
	{
		AddActorWorldOffset(CurrentPush * DeltaSeconds, true);
	}
}

void ASHCharacter::ReadBottleNote()
{
	const FText Note = USHWeatherSubsystem::BottleNoteText(NotesRead);
	++NotesRead;
	if (ASaltHorizonPlayerController* PC = Cast<ASaltHorizonPlayerController>(GetController()))
	{
		PC->ShowToast(FText::Format(NSLOCTEXT("SaltHorizonUI", "BottleNote", "Записка из бутылки:\n{0}"), Note), 16.f);
	}
}

void ASHCharacter::HandleItemUsed(FName Item)
{
	if (!IsLocallyControlled() || !Inventory)
	{
		return;
	}
	if (Item == FName(TEXT("bottle_note")))
	{
		ReadBottleNote();
	}
	FSHItemRow Row;
	if (!Inventory->GetItemData(Item, Row))
	{
		return;
	}
	USoundBase* Sound = Row.Water > Row.Food ? DrinkSound.Get() : (Row.Food > 0.f || Row.Health > 0.f ? EatSound.Get() : nullptr);
	if (USHFPArmsAnimInstance* Arms = GetFPArms())
	{
		if (Row.Water > Row.Food)
		{
			Arms->PlayDrink();
		}
		else if (Row.Food > 0.f || Row.Health > 0.f)
		{
			Arms->PlayEat();
		}
	}
	if (Sound)
	{
		PlayFeedback2D(this, Sound);
	}
}

void ASHCharacter::HandleSelectedSlotChanged(int32 SlotIndex)
{
	if (IsLocallyControlled() && HotbarSelectSound && GetWorld() && GetWorld()->GetTimeSeconds() > 1.f)
	{
		PlayFeedback2D(this, HotbarSelectSound);
	}
}

void ASHCharacter::UpdateActionSounds()
{
	if (!Inventory)
	{
		return;
	}
	if (LastItemTotal < 0)
	{
		LastItemTotal = CountAllItems();
		LastQueueLen = CountCraftQueue();
		bInventoryDirty = false;
		return;
	}
	if (!bInventoryDirty)
	{
		return;
	}
	bInventoryDirty = false;
	const int32 Total = CountAllItems();
	const int32 QueueLen = CountCraftQueue();
	const int32 Before = LastItemTotal;
	const int32 QueueBefore = LastQueueLen;
	LastItemTotal = Total;
	LastQueueLen = QueueLen;
	if (!GetWorld() || GetWorld()->GetTimeSeconds() < 1.f || FMath::Abs(Total - Before) > 20)
	{
		return; // start of play or a save being loaded: no sound
	}
	const float Now = GetWorld()->GetTimeSeconds();
	if (QueueLen < QueueBefore && Total > Before - 1)
	{
		// A craft finished (the output went into the bag).
		if (CraftDoneSound)
		{
			PlayFeedback2D(this, CraftDoneSound);
		}
		return;
	}
	if (QueueLen > QueueBefore)
	{
		return; // queued a craft: the cost left the bag
	}
	if (Total > Before && PickupSound && Now - LastPickupSoundTime > 0.12f)
	{
		LastPickupSoundTime = Now;
		PlayFeedback2D(this, PickupSound);
		if (USHFPArmsAnimInstance* Arms = GetFPArms())
		{
			if (!Arms->IsPlayingAction())
			{
				Arms->PlayPickUp();
			}
		}
	}
	else if (Total < Before && Build && Build->IsBuilding() && BuildPlaceSound)
	{
		PlayFeedbackAt(this, BuildPlaceSound, GetActorLocation() + GetActorForwardVector() * 150.f);
	}
}

// ---------------------------------------------------------------- MetaHuman body

void ASHCharacter::SetupBodyVisual()
{
	USkeletalMeshComponent* Driver = GetMesh();
	if (!BodyVisual || !Driver || BodyVisualClass.IsNull())
	{
		return;
	}
	UClass* Cls = BodyVisualClass.LoadSynchronous();
	if (!Cls)
	{
		return;
	}
	BodyVisual->SetChildActorClass(Cls);
	BodyVisual->CreateChildActor();
	AActor* Visual = BodyVisual->GetChildActor();
	if (!Visual)
	{
		return;
	}
	// child actors get no owner by default; OwnerNoSee needs the pawn in the owner chain
	Visual->SetOwner(this);
	// The mannequin keeps animating (anim BP, montages, sockets for held items) but is no longer drawn.
	Driver->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
	Driver->SetRenderInMainPass(false);
	Driver->SetRenderInDepthPass(false);
	Driver->SetCastShadow(false);
	TArray<UPrimitiveComponent*> Prims;
	Visual->GetComponents<UPrimitiveComponent>(Prims);
	for (UPrimitiveComponent* P : Prims)
	{
		P->SetOwnerNoSee(true);
		P->bCastHiddenShadow = true;
		P->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		if (P->GetClass()->GetName().Contains(TEXT("Groom")))
		{
			// own hair strands are never seen in first person, but their interpolation and hair shadows cost
			// ~1.5-2 ms of GPU at 1440p even when hidden: take them out of the scene (DebugOutsideView puts them back)
			P->SetVisibility(false);
			P->UnregisterComponent();
			continue;
		}
		if (USkeletalMeshComponent* Sk = Cast<USkeletalMeshComponent>(P))
		{
			// a follower draws the leader's component-space pose in its own space, so the spaces must match
			Sk->SetWorldTransform(Driver->GetComponentTransform());
			const USkeletalMesh* SkMesh = Sk->GetSkeletalMeshAsset();
			if (SkMesh && SkMesh->GetName().Contains(TEXT("FaceMesh")))
			{
				// The face keeps its own anim instance: it copies the body pose like the MetaHuman ABP_Face
				// and adds expression curves for RigLogic (pain, hunger, holding breath, blinking ...).
				Sk->SetAnimInstanceClass(USHFaceAnimInstance::StaticClass());
				if (USHFaceAnimInstance* Face = Cast<USHFaceAnimInstance>(Sk->GetAnimInstance()))
				{
					Face->SetCharacter(this);
				}
				continue;
			}
			Sk->SetLeaderPoseComponent(Driver, true);
		}
	}
}

void ASHCharacter::DebugOutsideView(bool bOn, FVector Eye, FVector Target)
{
	APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC || !GetWorld())
	{
		return;
	}
	if (AActor* Visual = BodyVisual ? BodyVisual->GetChildActor() : nullptr)
	{
		TArray<UPrimitiveComponent*> Prims;
		Visual->GetComponents<UPrimitiveComponent>(Prims);
		for (UPrimitiveComponent* P : Prims)
		{
			P->SetOwnerNoSee(!bOn);
			if (P->GetClass()->GetName().Contains(TEXT("Groom")))
			{
				P->SetVisibility(bOn);
				if (bOn && !P->IsRegistered())
				{
					P->RegisterComponent();
				}
				else if (!bOn && P->IsRegistered())
				{
					P->UnregisterComponent();
				}
			}
		}
	}
	for (USkeletalMeshComponent* V : { FPArmsVisual.Get(), FPSleevesVisual.Get() })
	{
		if (V)
		{
			V->SetVisibility(!bOn);
		}
	}
	if (HeldItemFP)
	{
		HeldItemFP->SetVisibility(!bOn);
	}
	if (!bOn)
	{
		PC->SetViewTarget(this);
		return;
	}
	if (!DebugCamera)
	{
		DebugCamera = GetWorld()->SpawnActor<ACameraActor>(Eye, FRotator::ZeroRotator);
	}
	DebugCamera->SetActorLocationAndRotation(Eye, (Target - Eye).Rotation());
	PC->SetViewTarget(DebugCamera);
}

void ASHCharacter::SetupFPArmsVisual()
{
	// SK_MH_FPArms (the survivor's forearms and hands cut from the MetaHuman body, on the mannequin skeleton) follows
	// SK_FPArms by leader pose. SK_FPArms keeps animating (clips, camera on its head bone, HandGrip_R socket) but
	// is no longer drawn.
	USkeletalMeshComponent* Driver = GetFirstPersonMesh();
	USkeletalMesh* Arms = FPArmsVisualMesh.IsNull() ? nullptr : FPArmsVisualMesh.LoadSynchronous();
	if (!Driver || !Arms || !FPArmsVisual)
	{
		return;
	}
	FPArmsVisual->SetSkeletalMeshAsset(Arms);
	Driver->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
	// followers draw nothing while the leader is invisible, so keep it visible but out of every pass
	Driver->SetRenderInMainPass(false);
	Driver->SetRenderInDepthPass(false);
	Driver->SetCastShadow(false);
	FPArmsVisual->SetWorldTransform(Driver->GetComponentTransform());
	FPArmsVisual->SetLeaderPoseComponent(Driver, true);
	// the follower uses the leader's bounds, which sit below the camera: without slack the hands get culled
	FPArmsVisual->SetBoundsScale(4.f);
}
