#include "Building/SHBuildable.h"
#include "Building/SHBuildRules.h"
#include "Building/SHStationRules.h"
#include "Inventory/SHInventoryComponent.h"
#include "Player/SHCharacter.h"
#include "SaltHorizonPlayerController.h"
#include "Survival/SHSurvivalComponent.h"
#include "World/SHEnvironmentSubsystem.h"
#include "World/SHWaterSubsystem.h"
#include "World/SHWeatherSubsystem.h"
#include "Engine/World.h"
#include "Save/SHBuildableSaveRules.h"
#include "Components/BoxComponent.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "CollisionQueryParams.h"
#include "Engine/DataTable.h"
#include "Engine/StaticMesh.h"
#include "GameFramework/Controller.h"
#include "GameFramework/Pawn.h"
#include "Items/SHItemVisuals.h"
#include "Net/UnrealNetwork.h"

namespace
{
	const FName BuildableDoorFlag(TEXT("door"));
	const FName BuildableFreeFlag(TEXT("free"));
	const FName BuildableNoCollideFlag(TEXT("no_collide"));
}

ASHBuildable::ASHBuildable()
{
	bReplicates = true;
	SetReplicatingMovement(true);

	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	CollisionRoot = CreateDefaultSubobject<UBoxComponent>(TEXT("Collision"));
	CollisionRoot->SetupAttachment(RootComponent);
	CollisionRoot->SetCollisionProfileName(TEXT("BlockAll"));

	PieceMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("PieceMesh"));
	PieceMesh->SetupAttachment(RootComponent);
	PieceMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	PieceMesh->SetCanEverAffectNavigation(false);

	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickInterval = 1.f;
}

void ASHBuildable::BeginPlay()
{
	Super::BeginPlay();
	RefreshBuildable();
}

void ASHBuildable::InitialiseBuildable(FName InPiece, UDataTable* InPieceTable, USHItemVisuals* InVisuals)
{
	if (!HasAuthority())
	{
		return;
	}

	Piece = InPiece;
	PieceTable = InPieceTable;
	Visuals = InVisuals;
	const FSHBuildPieceRow* Row = GetPieceRow();
	Health = SHBuildRules::InitialHealth(Row ? Row->MaxHealth : 100.f);
	RefreshBuildable();
	ForceNetUpdate();
}

bool ASHBuildable::RestoreSavedState(FName InPiece, float SavedHealth, bool bSavedDoorOpen, UDataTable* InPieceTable, USHItemVisuals* InVisuals)
{
	if (!HasAuthority() || InPiece.IsNone() || !InPieceTable)
	{
		return false;
	}

	const FSHBuildPieceRow* Row = InPieceTable->FindRow<FSHBuildPieceRow>(InPiece, TEXT("SHBuildableSave"), false);
	float NormalizedHealth = 0.f;
	if (!Row || !Row->Flags.Contains(BuildableFreeFlag)
		|| !FSHBuildableSaveRules::NormalizeHealth(SavedHealth, Row->MaxHealth, NormalizedHealth))
	{
		return false;
	}

	Piece = InPiece;
	PieceTable = InPieceTable;
	Visuals = InVisuals;
	Health = NormalizedHealth;
	bDoorOpen = FSHBuildableSaveRules::NormalizeDoorState(bSavedDoorOpen, Row->Flags.Contains(BuildableDoorFlag));
	RefreshBuildable();
	ForceNetUpdate();
	return true;
}

const FSHBuildPieceRow* ASHBuildable::GetPieceRow() const
{
	return PieceTable ? PieceTable->FindRow<FSHBuildPieceRow>(Piece, TEXT("SHBuildable"), false) : nullptr;
}

void ASHBuildable::RefreshBuildable()
{
	const FSHBuildPieceRow* Row = GetPieceRow();
	if (!Row || !CollisionRoot || !PieceMesh)
	{
		return;
	}

	const FVector Size = Row->SizeCm.IsNearlyZero() ? FVector(100.f, 100.f, 100.f) : Row->SizeCm;
	CollisionRoot->SetBoxExtent(Size * 0.5f);
	CollisionRoot->SetRelativeLocation(FVector(0.f, 0.f, Row->OffsetZCm));

	const bool bIsDoor = Row->Flags.Contains(BuildableDoorFlag);
	const bool bNoCollision = Row->Flags.Contains(BuildableNoCollideFlag);
	if (bNoCollision)
	{
		CollisionRoot->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	}
	else if (bIsDoor && bDoorOpen)
	{
		CollisionRoot->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
		CollisionRoot->SetCollisionResponseToAllChannels(ECR_Ignore);
		CollisionRoot->SetCollisionResponseToChannel(ECC_Visibility, ECR_Block);
	}
	else
	{
		CollisionRoot->SetCollisionProfileName(TEXT("BlockAll"));
		CollisionRoot->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	}

	UStaticMesh* Mesh = Visuals ? Visuals->LoadMesh(Piece) : nullptr;
	if (!Mesh || !(Visuals && Visuals->Find(Piece)))
	{
		Mesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
		PieceMesh->SetRelativeLocation(FVector(0.f, 0.f, Row->OffsetZCm));
		PieceMesh->SetRelativeScale3D(Size / 100.f);
	}
	else if (const FSHItemVisual* Visual = Visuals->Find(Piece))
	{
		PieceMesh->SetRelativeTransform(Visual->HandOffset);
	}
	PieceMesh->SetStaticMesh(Mesh);
	OnBuildableChanged.Broadcast(Health, bDoorOpen);
}

void ASHBuildable::OnRep_BuildableState()
{
	RefreshBuildable();
}

void ASHBuildable::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(ASHBuildable, Piece);
	DOREPLIFETIME(ASHBuildable, Health);
	DOREPLIFETIME(ASHBuildable, bDoorOpen);
	DOREPLIFETIME(ASHBuildable, PieceTable);
	DOREPLIFETIME(ASHBuildable, Visuals);
}

float ASHBuildable::TakeDamage(float DamageAmount, FDamageEvent const&, AController*, AActor*)
{
	if (!HasAuthority() || DamageAmount <= 0.f || !GetPieceRow())
	{
		return 0.f;
	}

	if (Health <= 0.f)
	{
		Health = SHBuildRules::InitialHealth(GetPieceRow()->MaxHealth);
	}
	const float PreviousHealth = Health;
	Health = SHBuildRules::ApplyDamage(Health, DamageAmount);
	if (Health <= 0.f)
	{
		Destroy();
		return PreviousHealth;
	}

	ForceNetUpdate();
	OnBuildableChanged.Broadcast(Health, bDoorOpen);
	return PreviousHealth - Health;
}

FText ASHBuildable::GetInteractionPrompt_Implementation(AActor* Interactor) const
{
	const FSHBuildPieceRow* Row = GetPieceRow();
	if (IsStation())
	{
		if (Piece == SHStationRules::SignalFire)
		{
			return LitSeconds > 0.f
				? FText::Format(NSLOCTEXT("SaltHorizon", "SignalFireLit", "Сигнальный костёр горит ещё {0} мин"), FText::AsNumber(FMath::CeilToInt(LitSeconds / 60.f)))
				: FText::Format(NSLOCTEXT("SaltHorizon", "SignalFireLight", "E — разжечь сигнальный костёр (дерево ×{0})"), FText::AsNumber(SHStationRules::SignalFireWood));
		}
		if (Piece == SHStationRules::RainCatcher)
		{
			return Stored > 0
				? FText::Format(NSLOCTEXT("SaltHorizon", "RainCatcherTake", "E — набрать дождевую воду ({0})"), FText::AsNumber(Stored))
				: NSLOCTEXT("SaltHorizon", "RainCatcherEmpty", "Воды пока нет — нужен дождь");
		}
		FSHStationRule Rule;
		SHStationRules::Find(Piece, Rule);
		if (Stored > 0)
		{
			FText ItemName = FText::FromName(Rule.Output);
			const ASHCharacter* Survivor = Cast<ASHCharacter>(Interactor);
			FSHItemRow ItemRow;
			if (Survivor && Survivor->GetInventory() && Survivor->GetInventory()->GetItemData(Rule.Output, ItemRow))
			{
				ItemName = ItemRow.DisplayName;
			}
			return FText::Format(NSLOCTEXT("SaltHorizon", "StationTake", "E — забрать: {0} ×{1}"), ItemName, FText::AsNumber(Stored));
		}
		const bool bWorking = SHStationRules::RateFor(Piece, 0.f, 1.f, CachedWaterDepth) > 0.f || Piece == SHStationRules::SaltPan;
		if (Piece == SHStationRules::FishTrap && !bWorking)
		{
			return NSLOCTEXT("SaltHorizon", "FishTrapDry", "Ловушке нужна вода поглубже");
		}
		if (Piece == SHStationRules::CrabTrap && !bWorking)
		{
			return NSLOCTEXT("SaltHorizon", "CrabTrapDry", "Крабовую ловушку ставят у самой воды");
		}
		if (Piece == SHStationRules::SaltPan)
		{
			return NSLOCTEXT("SaltHorizon", "SaltPanWait", "Соль выпаривается на солнце");
		}
		return NSLOCTEXT("SaltHorizon", "TrapWait", "Пусто — ловушка работает");
	}
	if (!Row || !Row->Flags.Contains(BuildableDoorFlag))
	{
		return FText::GetEmpty();
	}
	return bDoorOpen
		? NSLOCTEXT("SaltHorizon", "CloseBuildableDoor", "E — закрыть дверь")
		: NSLOCTEXT("SaltHorizon", "OpenBuildableDoor", "E — открыть дверь");
}

bool ASHBuildable::CanInteract_Implementation(AActor* Interactor) const
{
	const FSHBuildPieceRow* Row = GetPieceRow();
	const APawn* Pawn = Cast<APawn>(Interactor);
	if (!Pawn || !Row || !(Row->Flags.Contains(BuildableDoorFlag) || IsStation()))
	{
		return false;
	}
	return LookedAtBy(Pawn);
}

bool ASHBuildable::LookedAtBy(const APawn* Pawn) const
{
	if (!Pawn)
	{
		return false;
	}
	const AActor* Interactor = Pawn;

	FVector Eyes;
	FRotator Rotation;
	if (const AController* ViewController = Pawn->GetController())
	{
		ViewController->GetPlayerViewPoint(Eyes, Rotation);
	}
	else
	{
		Eyes = Pawn->GetPawnViewLocation();
		Rotation = Pawn->GetViewRotation();
	}

	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHBuildableDoor), false, Interactor);
	return GetWorld()->LineTraceSingleByChannel(Hit, Eyes, Eyes + Rotation.Vector() * 350.f, ECC_Visibility, Params)
		&& Hit.GetActor() == this;
}

void ASHBuildable::Interact_Implementation(AActor* Interactor)
{
	if (!HasAuthority() || !CanInteract_Implementation(Interactor))
	{
		return;
	}
	if (IsStation())
	{
		UseStation(Cast<ASHCharacter>(Interactor));
		return;
	}
	bDoorOpen = !bDoorOpen;
	RefreshBuildable();
	ForceNetUpdate();
}

// ---------------------------------------------------------------- R3 working stations

bool ASHBuildable::IsStation() const
{
	FSHStationRule Rule;
	return Piece == SHStationRules::SignalFire || SHStationRules::Find(Piece, Rule);
}

bool ASHBuildable::IsWarmFire() const
{
	return Piece == SHStationRules::Campfire || (Piece == SHStationRules::SignalFire && LitSeconds > 0.f);
}

void ASHBuildable::SetStationState(int32 InStored, float InProgress, float InLitSeconds)
{
	FSHStationRule Rule;
	const int32 Max = SHStationRules::Find(Piece, Rule) ? Rule.MaxStored : 0;
	Stored = FMath::Clamp(InStored, 0, Max);
	StationProgress = FMath::IsFinite(InProgress) ? FMath::Clamp(InProgress, 0.f, Rule.SecondsPerUnit) : 0.f;
	LitSeconds = (Piece == SHStationRules::SignalFire && FMath::IsFinite(InLitSeconds)) ? FMath::Clamp(InLitSeconds, 0.f, SHStationRules::SignalFireSeconds) : 0.f;
	UpdateFireFX();
}

float ASHBuildable::WaterDepthHere() const
{
	// Depth of water at the station's base: positive in water, negative above the water line.
	const UWorld* World = GetWorld();
	const USHWaterSubsystem* Water = World ? World->GetSubsystem<USHWaterSubsystem>() : nullptr;
	if (!Water || !Water->HasSea())
	{
		return -1000.f;
	}
	const FVector Base = GetActorLocation();
	float Ground = static_cast<float>(Base.Z);
	USHWeatherSubsystem::TraceGround(const_cast<UWorld*>(World), Base + FVector(0.f, 0.f, 50.f), Ground);
	return Water->GetWaterSurfaceZ(Base) - Ground;
}

void ASHBuildable::StepStation(float Seconds)
{
	if (Piece == SHStationRules::SignalFire)
	{
		if (LitSeconds > 0.f)
		{
			LitSeconds = FMath::Max(0.f, LitSeconds - Seconds);
			if (LitSeconds <= 0.f)
			{
				UpdateFireFX();
			}
		}
		return;
	}
	FSHStationRule Rule;
	if (!SHStationRules::Find(Piece, Rule))
	{
		return;
	}
	UWorld* World = GetWorld();
	const USHEnvironmentSubsystem* Env = World ? World->GetSubsystem<USHEnvironmentSubsystem>() : nullptr;
	WaterProbeAge += Seconds;
	if (WaterProbeAge >= 10.f)
	{
		WaterProbeAge = 0.f;
		CachedWaterDepth = WaterDepthHere();
	}
	const float Rain = Env ? Env->GetRain() : 0.f;
	const float Daylight = Env ? Env->GetDaylight() : 1.f;
	Stored = SHStationRules::Produce(Rule, Stored, StationProgress, Seconds, SHStationRules::RateFor(Piece, Rain, Daylight, CachedWaterDepth));
}

void ASHBuildable::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (HasAuthority() && IsStation())
	{
		StepStation(DeltaSeconds);
	}
}

void ASHBuildable::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (FireFX)
	{
		FireFX->Destroy();
		FireFX = nullptr;
	}
	Super::EndPlay(EndPlayReason);
}

void ASHBuildable::UpdateFireFX()
{
	const bool bBurning = Piece == SHStationRules::SignalFire && LitSeconds > 0.f;
	if (!bBurning)
	{
		if (FireFX)
		{
			FireFX->Destroy();
			FireFX = nullptr;
		}
		return;
	}
	if (FireFX || !GetWorld())
	{
		return;
	}
	UClass* FXClass = LoadClass<AActor>(nullptr, TEXT("/Game/SaltHorizon/Blueprints/BP_CampfireFX.BP_CampfireFX_C"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!FXClass)
	{
		return;
	}
	FActorSpawnParameters Params;
	Params.Owner = this;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	FireFX = GetWorld()->SpawnActor<AActor>(FXClass, FTransform(FRotator::ZeroRotator, GetActorLocation() + FVector(0.f, 0.f, 10.f), FVector(1.4f)), Params);
	if (FireFX)
	{
		FireFX->AttachToActor(this, FAttachmentTransformRules::KeepWorldTransform);
	}
}

void ASHBuildable::UseStation(ASHCharacter* Survivor)
{
	USHInventoryComponent* Inventory = Survivor ? Survivor->GetInventory() : nullptr;
	ASaltHorizonPlayerController* PC = Survivor ? Cast<ASaltHorizonPlayerController>(Survivor->GetController()) : nullptr;
	if (!Inventory)
	{
		return;
	}
	auto Toast = [PC](const FText& Message)
	{
		if (PC)
		{
			PC->ShowToast(Message);
		}
	};

	if (Piece == SHStationRules::SignalFire)
	{
		if (LitSeconds > 0.f)
		{
			return;
		}
		const FName Wood(TEXT("wood"));
		if (Inventory->CountItem(Wood) < SHStationRules::SignalFireWood)
		{
			Toast(FText::Format(NSLOCTEXT("SaltHorizon", "SignalFireNoWood", "Нужно дерево ×{0}"), FText::AsNumber(SHStationRules::SignalFireWood)));
			return;
		}
		Inventory->RemoveItem(Wood, SHStationRules::SignalFireWood);
		LitSeconds = SHStationRules::SignalFireSeconds;
		UpdateFireFX();
		Toast(NSLOCTEXT("SaltHorizon", "SignalFireLitToast", "Сигнальный костёр горит: дым виден издалека"));
		return;
	}
	if (Stored <= 0)
	{
		return;
	}

	if (Piece == SHStationRules::RainCatcher)
	{
		// Fill a canister (3 units), then cups, then drink what is left.
		const FName Jerrycan(TEXT("jerrycan")), JerrycanFresh(TEXT("jerrycan_fresh")), Cup(TEXT("cup")), CupFresh(TEXT("cup_fresh"));
		int32 Filled = 0;
		if (Stored >= 3 && Inventory->CountItem(Jerrycan) > 0 && Inventory->RemoveItem(Jerrycan, 1))
		{
			if (Inventory->AddItem(JerrycanFresh, 1) > 0)
			{
				Inventory->SpawnPickup(JerrycanFresh, 1);
			}
			Stored -= 3;
			++Filled;
		}
		while (Stored > 0 && Inventory->CountItem(Cup) > 0 && Inventory->RemoveItem(Cup, 1))
		{
			if (Inventory->AddItem(CupFresh, 1) > 0)
			{
				Inventory->SpawnPickup(CupFresh, 1);
			}
			--Stored;
			++Filled;
		}
		if (Stored > 0 && Survivor->GetSurvival())
		{
			FSHItemRow Drink;
			Drink.Kind = ESHItemKind::Drink;
			Drink.Water = SHStationRules::RainWaterPerUnit * Stored;
			Survivor->GetSurvival()->ApplyConsumable(Drink);
			Stored = 0;
			Toast(Filled > 0 ? NSLOCTEXT("SaltHorizon", "RainFilledDrank", "Набрали воды и напились") : NSLOCTEXT("SaltHorizon", "RainDrank", "Напились дождевой воды"));
		}
		else if (Filled > 0)
		{
			Toast(NSLOCTEXT("SaltHorizon", "RainFilled", "Набрали дождевой воды"));
		}
		return;
	}

	FSHStationRule Rule;
	if (!SHStationRules::Find(Piece, Rule) || Rule.Output.IsNone())
	{
		return;
	}
	const int32 Taken = Stored;
	const int32 Left = Inventory->AddItem(Rule.Output, Taken);
	if (Left > 0)
	{
		Inventory->SpawnPickup(Rule.Output, Left);
	}
	Stored = 0;
	FSHItemRow ItemRow;
	const FText ItemName = Inventory->GetItemData(Rule.Output, ItemRow) ? ItemRow.DisplayName : FText::FromName(Rule.Output);
	Toast(FText::Format(NSLOCTEXT("SaltHorizon", "StationTook", "+{0} {1}"), FText::AsNumber(Taken), ItemName));
}
