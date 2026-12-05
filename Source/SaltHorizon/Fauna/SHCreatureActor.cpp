#include "Fauna/SHCreatureActor.h"

#include "Fauna/SHFXPuffs.h"
#include "Interaction/SHPickupActor.h"
#include "Player/SHCharacter.h"
#include "Player/SHCharacterMovementComponent.h"
#include "Survival/SHSurvivalComponent.h"
#include "World/SHWaterSubsystem.h"
#include "Animation/AnimSequenceBase.h"
#include "Components/BoxComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/Engine.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Materials/MaterialInterface.h"
#include "Net/UnrealNetwork.h"
#include "TimerManager.h"
#include "UObject/ConstructorHelpers.h"

namespace
{
	template <typename T>
	T* FindCreatureAsset(const TCHAR* Path)
	{
		ConstructorHelpers::FObjectFinder<T> Finder(Path);
		return Finder.Succeeded() ? Finder.Object : nullptr;
	}

	const FName ClipHit(TEXT("Hit"));
	const FName ClipDeath(TEXT("Death"));
}

ASHCreatureActor::ASHCreatureActor()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	SetReplicatingMovement(true);
	SetNetCullDistanceSquared(FMath::Square(15000.f));

	Collision = CreateDefaultSubobject<UBoxComponent>(TEXT("Collision"));
	Collision->SetBoxExtent(FVector(20.f, 20.f, 10.f));
	Collision->SetCollisionProfileName(TEXT("OverlapAllDynamic"));
	// Traces (tools, spears) hit it; nothing is pushed by it.
	Collision->SetCollisionResponseToChannel(ECC_Visibility, ECR_Block);
	Collision->SetGenerateOverlapEvents(false);
	RootComponent = Collision;

	Body = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Body"));
	Body->SetupAttachment(Collision);
	Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Body->SetAnimationMode(EAnimationMode::AnimationSingleNode);
	Body->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;

	UStaticMesh* Sphere = FindCreatureAsset<UStaticMesh>(TEXT("/Engine/BasicShapes/Sphere"));
	Bubbles = CreateDefaultSubobject<USHFXPuffs>(TEXT("Bubbles"));
	Bubbles->SetupAttachment(Collision);
	Bubbles->PoolSize = 32;
	Bubbles->Buoyancy = 140.f;
	Bubbles->Drag = 2.5f;
	Bubbles->Wobble = 18.f;
	if (Sphere)
	{
		Bubbles->SetStaticMesh(Sphere);
	}
	if (UMaterialInterface* M = FindCreatureAsset<UMaterialInterface>(TEXT("/Game/SaltHorizon/Materials/M_FX_Bubble")))
	{
		Bubbles->SetMaterial(0, M);
	}
	Cloud = CreateDefaultSubobject<USHFXPuffs>(TEXT("Cloud"));
	Cloud->SetupAttachment(Collision);
	Cloud->PoolSize = 40;
	Cloud->Buoyancy = 4.f;
	Cloud->Drag = 1.2f;
	if (Sphere)
	{
		Cloud->SetStaticMesh(Sphere);
	}
	SetCloudMaterial(TEXT("/Game/SaltHorizon/Materials/M_FX_Blood"));
	ClipNames = {ClipHit, ClipDeath};
}

void ASHCreatureActor::SetCloudMaterial(const TCHAR* MaterialPath)
{
	if (UMaterialInterface* M = FindCreatureAsset<UMaterialInterface>(MaterialPath))
	{
		Cloud->SetMaterial(0, M);
	}
}

void ASHCreatureActor::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(ASHCreatureActor, Mode);
}

void ASHCreatureActor::LoadAssets()
{
	// Loaded at runtime, not in the constructor: the CDO must not root assets that the import script replaces.
	// The Fauna folders are always cooked (DefaultGame.ini).
	const FString Dir = FString::Printf(TEXT("/Game/SaltHorizon/Fauna/%s/"), *AssetName);
	if (Body && !Body->GetSkeletalMeshAsset())
	{
		const FString Name = TEXT("SK_") + AssetName;
		Body->SetSkeletalMeshAsset(LoadObject<USkeletalMesh>(nullptr, *(Dir + Name + TEXT(".") + Name)));
	}
	for (const FName& Clip : ClipNames)
	{
		if (!Clips.Contains(Clip))
		{
			const FString Name = FString::Printf(TEXT("A_%s_%s"), *AssetName, *Clip.ToString());
			if (UAnimSequenceBase* Anim = LoadObject<UAnimSequenceBase>(nullptr, *(Dir + Name + TEXT(".") + Name)))
			{
				Clips.Add(Clip, Anim);
			}
		}
	}
}

void ASHCreatureActor::BeginPlay()
{
	Super::BeginPlay();
	LoadAssets();
	HomeLocation = GetActorLocation();
	LastLocation = HomeLocation;
	if (HasAuthority())
	{
		GetWorldTimerManager().SetTimer(ThinkTimer, this, &ASHCreatureActor::ThinkTick, ThinkInterval, true, FMath::FRand() * ThinkInterval);
	}
}

void ASHCreatureActor::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	GetWorldTimerManager().ClearAllTimersForObject(this);
	Super::EndPlay(EndPlayReason);
}

void ASHCreatureActor::ThinkTick()
{
	if (!bDead)
	{
		ServerThink();
	}
}

ASHCreatureActor* ASHCreatureActor::SpawnCreature(const UObject* WorldContextObject, TSubclassOf<ASHCreatureActor> Class, FVector Location, FRotator Rotation)
{
	UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::ReturnNull) : nullptr;
	if (!World || !Class || Class->HasAnyClassFlags(CLASS_Abstract))
	{
		return nullptr;
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	return World->SpawnActor<ASHCreatureActor>(Class, Location, Rotation, Params);
}

float ASHCreatureActor::Now() const
{
	return GetWorld() ? GetWorld()->GetTimeSeconds() : 0.f;
}

bool ASHCreatureActor::HasSea() const
{
	const UWorld* World = GetWorld();
	const USHWaterSubsystem* Water = World ? World->GetSubsystem<USHWaterSubsystem>() : nullptr;
	return Water && Water->HasSea();
}

float ASHCreatureActor::SurfaceZAt(const FVector& Location) const
{
	const UWorld* World = GetWorld();
	const USHWaterSubsystem* Water = World ? World->GetSubsystem<USHWaterSubsystem>() : nullptr;
	return Water && Water->HasSea() ? Water->GetWaterSurfaceZ(Location) : 0.f;
}

bool ASHCreatureActor::GroundZAt(const FVector& Location, float& OutZ, float Up, float Down) const
{
	const UWorld* World = GetWorld();
	if (!World)
	{
		return false;
	}
	// World geometry only. The ocean water body has a WorldStatic collision box at the surface: skip it, the
	// ground is what lies under the water.
	TArray<FHitResult> Hits;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHCreatureGround), false, this);
	FCollisionObjectQueryParams Objects;
	Objects.AddObjectTypesToQuery(ECC_WorldStatic);
	World->LineTraceMultiByObjectType(Hits, Location + FVector(0.f, 0.f, Up), Location - FVector(0.f, 0.f, Down), Objects, Params);
	for (const FHitResult& Hit : Hits)
	{
		const AActor* HitActor = Hit.GetActor();
		if (HitActor && HitActor->GetClass()->GetName().Contains(TEXT("WaterBody")))
		{
			continue;
		}
		OutZ = Hit.ImpactPoint.Z;
		return true;
	}
	return false;
}

ASHCharacter* ASHCreatureActor::FindNearestPlayer(float Radius, bool bSwimmingOnly) const
{
	ASHCharacter* Nearest = nullptr;
	float Best = FMath::Square(Radius);
	for (TActorIterator<ASHCharacter> It(GetWorld()); It; ++It)
	{
		ASHCharacter* Candidate = *It;
		if (!IsValid(Candidate) || !Candidate->GetSurvival() || Candidate->GetSurvival()->IsDead())
		{
			continue;
		}
		if (bSwimmingOnly)
		{
			const USHCharacterMovementComponent* Movement = Candidate->GetSHMovement();
			if (!Movement || !Movement->IsSwimmingInWater())
			{
				continue;
			}
		}
		const float D2 = FVector::DistSquared(GetActorLocation(), Candidate->GetActorLocation());
		if (D2 < Best)
		{
			Nearest = Candidate;
			Best = D2;
		}
	}
	return Nearest;
}

FVector ASHCreatureActor::BoneOr(FName Bone, const FVector& Fallback) const
{
	if (Body && Body->GetSkeletalMeshAsset() && Body->GetBoneIndex(Bone) != INDEX_NONE)
	{
		return Body->GetBoneLocation(Bone);
	}
	return Fallback;
}

void ASHCreatureActor::TurnToward(float TargetYaw, float RateDeg, float DeltaSeconds)
{
	FRotator R = GetActorRotation();
	const float Delta = FMath::FindDeltaAngleDegrees(R.Yaw, TargetYaw);
	const float Step = FMath::Clamp(Delta, -RateDeg * DeltaSeconds, RateDeg * DeltaSeconds);
	R.Yaw += Step;
	SetActorRotation(R);
}

UAnimSequenceBase* ASHCreatureActor::GetClip(FName Clip) const
{
	const TObjectPtr<UAnimSequenceBase>* Found = Clips.Find(Clip);
	return Found ? Found->Get() : nullptr;
}

float ASHCreatureActor::ClipLength(FName Clip, float Fallback) const
{
	const UAnimSequenceBase* Anim = GetClip(Clip);
	return Anim ? Anim->GetPlayLength() : Fallback;
}

bool ASHCreatureActor::IsOneShotPlaying() const
{
	return Now() < OneShotUntil;
}

void ASHCreatureActor::SetMode(uint8 NewMode)
{
	if (Mode != NewMode)
	{
		Mode = NewMode;
		ForceNetUpdate();
	}
}

void ASHCreatureActor::PlayLoop(FName Clip, float Rate)
{
	UAnimSequenceBase* Anim = GetClip(Clip);
	if (!Body || !Anim)
	{
		return;
	}
	if (CurrentLoop != Clip)
	{
		CurrentLoop = Clip;
		Body->PlayAnimation(Anim, true);
	}
	Body->SetPlayRate(Rate);
}

float ASHCreatureActor::ServerOneShot(FName Clip)
{
	MulticastOneShot(Clip);
	return ClipLength(Clip, 0.f);
}

void ASHCreatureActor::MulticastOneShot_Implementation(FName Clip)
{
	if (UAnimSequenceBase* Anim = GetClip(Clip); Anim && Body)
	{
		CurrentLoop = NAME_None;
		Body->PlayAnimation(Anim, false);
		Body->SetPlayRate(1.f);
		OneShotUntil = Now() + Anim->GetPlayLength();
	}
	if (GetNetMode() != NM_DedicatedServer)
	{
		OnOneShotFX(Clip);
	}
}

void ASHCreatureActor::MulticastCloud_Implementation(FVector_NetQuantize Where, uint8 Amount, float Size)
{
	if (GetNetMode() != NM_DedicatedServer)
	{
		Cloud->Emit(FVector(Where), Amount, 25.f * Size, 35.f * Size, FVector::ZeroVector, FVector2D(0.15f, 0.3f) * Size, 3.f, 6.f);
	}
}

void ASHCreatureActor::MulticastBubbles_Implementation(FVector_NetQuantize Where, uint8 Amount)
{
	if (GetNetMode() != NM_DedicatedServer)
	{
		Bubbles->KillAboveZ = SurfaceZAt(FVector(Where)) - 2.f;
		Bubbles->Emit(FVector(Where), Amount, 8.f, 30.f, FVector::ZeroVector, FVector2D(0.01f, 0.03f), 1.4f, 3.f);
	}
}

void ASHCreatureActor::MulticastDeath_Implementation()
{
	bDead = true;
	DeathTime = Now();
	if (UAnimSequenceBase* Anim = GetClip(ClipDeath); Anim && Body)
	{
		CurrentLoop = NAME_None;
		Body->PlayAnimation(Anim, false);
		Body->SetPlayRate(1.f);
		OneShotUntil = Now() + Anim->GetPlayLength();
	}
	if (GetNetMode() != NM_DedicatedServer)
	{
		OnDeathFX();
	}
}

void ASHCreatureActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (DeltaSeconds <= 0.f)
	{
		return;
	}
	const FVector Loc = GetActorLocation();
	const float Speed = (Loc - LastLocation).Size() / DeltaSeconds;
	LastLocation = Loc;
	if (!bDead && !IsOneShotPlaying())
	{
		ChooseLoop(Speed);
	}
	if (!HasAuthority())
	{
		return;
	}
	if (bDead)
	{
		if (CorpseSinkSpeed > 0.f && Now() - DeathTime > 1.f)
		{
			FHitResult Hit;
			AddActorWorldOffset(FVector(0.f, 0.f, -CorpseSinkSpeed * DeltaSeconds), true, &Hit);
		}
		return;
	}
	ServerMove(DeltaSeconds);
}

void ASHCreatureActor::SpawnDrops(FName Item, int32 Count)
{
	UWorld* World = GetWorld();
	if (!World || Item.IsNone() || Count <= 0)
	{
		return;
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	for (int32 Index = 0; Index < Count; ++Index)
	{
		const FVector At = GetActorLocation() + FVector(FMath::FRandRange(-40.f, 40.f), FMath::FRandRange(-40.f, 40.f), 30.f);
		if (ASHPickupActor* Pickup = World->SpawnActor<ASHPickupActor>(ASHPickupActor::StaticClass(), FTransform(At), Params))
		{
			Pickup->SetItem(Item, 1);
		}
	}
}

float ASHCreatureActor::TakeDamage(float DamageAmount, FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser)
{
	if (!HasAuthority() || bDead || !FMath::IsFinite(DamageAmount) || DamageAmount <= 0.f)
	{
		return 0.f;
	}
	Super::TakeDamage(DamageAmount, DamageEvent, EventInstigator, DamageCauser);
	const float Before = Health;
	Health = FMath::Max(0.f, Health - DamageAmount);
	AActor* Attacker = DamageCauser ? DamageCauser : (EventInstigator ? EventInstigator->GetPawn() : nullptr);
	if (Health > 0.f)
	{
		if (!IsOneShotPlaying())
		{
			ServerOneShot(ClipHit);
		}
		OnHurt(Attacker);
		return Before - Health;
	}
	GetWorldTimerManager().ClearAllTimersForObject(this);
	Velocity = FVector::ZeroVector;
	MulticastDeath();
	SpawnDrops(DropItem, DropCount);
	SpawnDrops(ExtraDropItem, ExtraDropCount);
	SetLifeSpan(CorpseLife);
	return Before;
}
