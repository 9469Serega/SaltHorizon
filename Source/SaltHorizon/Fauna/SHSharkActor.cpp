#include "Fauna/SHSharkActor.h"

#include "Fauna/SHBarracudaRules.h"
#include "Fauna/SHSharkRules.h"
#include "World/SHWeatherSubsystem.h"
#include "Fauna/SHFXPuffs.h"
#include "Interaction/SHPickupActor.h"
#include "Player/SHCharacter.h"
#include "Player/SHCharacterMovementComponent.h"
#include "Survival/SHSurvivalComponent.h"
#include "World/SHWaterSubsystem.h"
#include "Animation/AnimSequenceBase.h"
#include "Components/BoxComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInterface.h"
#include "Sound/SoundBase.h"
#include "TimerManager.h"
#include "HAL/IConsoleManager.h"

static TAutoConsoleVariable<int32> CVarSHDebugShark(TEXT("sh.Debug.Shark"), 0, TEXT("Log shark hunting decisions."));
#include "UObject/ConstructorHelpers.h"

namespace
{
	const TCHAR* SharkDir = TEXT("/Game/SaltHorizon/Fauna/Shark_Hammerhead/");

	template <typename T>
	T* FindAsset(const FString& Path)
	{
		ConstructorHelpers::FObjectFinder<T> Finder(*Path);
		return Finder.Succeeded() ? Finder.Object : nullptr;
	}

	USHFXPuffs* MakePuffs(AActor* Owner, USceneComponent* Parent, const TCHAR* Name, const TCHAR* MeshPath, const TCHAR* MaterialPath, int32 Pool)
	{
		USHFXPuffs* Puffs = Owner->CreateDefaultSubobject<USHFXPuffs>(Name);
		Puffs->SetupAttachment(Parent);
		Puffs->PoolSize = Pool;
		if (UStaticMesh* Mesh = FindAsset<UStaticMesh>(MeshPath))
		{
			Puffs->SetStaticMesh(Mesh);
		}
		if (UMaterialInterface* Material = FindAsset<UMaterialInterface>(MaterialPath))
		{
			Puffs->SetMaterial(0, Material);
		}
		return Puffs;
	}
}

ASHSharkActor::ASHSharkActor()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates = true;
	SetReplicatingMovement(true);
	SetNetCullDistanceSquared(FMath::Square(30000.f));

	Collision = CreateDefaultSubobject<UBoxComponent>(TEXT("Collision"));
	Collision->SetBoxExtent(FVector(165.f, 42.f, 45.f));
	Collision->SetCollisionProfileName(TEXT("OverlapAllDynamic"));
	Collision->SetCollisionResponseToChannel(ECC_Visibility, ECR_Block);
	Collision->SetGenerateOverlapEvents(false);
	RootComponent = Collision;

	Body = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Body"));
	Body->SetupAttachment(Collision);
	Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Body->SetAnimationMode(EAnimationMode::AnimationSingleNode);
	Body->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
	Body->bCastDynamicShadow = true;
	BiteSound = FindAsset<USoundBase>(TEXT("/Game/SaltHorizon/Audio/Underwater/SC_Barracuda_Bite"));

	Bubbles = MakePuffs(this, Collision, TEXT("Bubbles"), TEXT("/Engine/BasicShapes/Sphere"), TEXT("/Game/SaltHorizon/Materials/M_FX_Bubble"), 64);
	Bubbles->Buoyancy = 140.f;
	Bubbles->Drag = 2.5f;
	Bubbles->Wobble = 18.f;
	Blood = MakePuffs(this, Collision, TEXT("Blood"), TEXT("/Engine/BasicShapes/Sphere"), TEXT("/Game/SaltHorizon/Materials/M_FX_Blood"), 40);
	Blood->Buoyancy = 4.f;
	Blood->Drag = 1.2f;
	Wake = MakePuffs(this, Collision, TEXT("Wake"), TEXT("/Engine/BasicShapes/Plane"), TEXT("/Game/SaltHorizon/Materials/M_FX_Wake"), 24);
	Wake->Drag = 0.6f;
	Wake->bFlat = true;
}

void ASHSharkActor::LoadDefaultAssets()
{
	// Loaded at runtime (not in the constructor), so the shark assets are never rooted by the CDO and the
	// import script can replace them while the editor module is loaded. The folder is always cooked.
	const FString Dir(SharkDir);
	auto Load = [&Dir](auto*& Slot, const TCHAR* Name)
	{
		using T = std::remove_pointer_t<std::remove_reference_t<decltype(Slot)>>;
		if (!Slot)
		{
			Slot = LoadObject<T>(nullptr, *(Dir + Name + TEXT(".") + Name));
		}
	};
	if (Body && !Body->GetSkeletalMeshAsset())
	{
		USkeletalMesh* Mesh = nullptr;
		Load(Mesh, TEXT("SK_Shark_Hammerhead"));
		Body->SetSkeletalMeshAsset(Mesh);
	}
	UAnimSequenceBase* A = SwimAnim; Load(A, TEXT("A_Shark_Hammerhead_Swim")); SwimAnim = A;
	A = SwimFastAnim; Load(A, TEXT("A_Shark_Hammerhead_SwimFast")); SwimFastAnim = A;
	A = BiteAnim; Load(A, TEXT("A_Shark_Hammerhead_Bite")); BiteAnim = A;
	A = HitAnim; Load(A, TEXT("A_Shark_Hammerhead_Hit")); HitAnim = A;
	A = DeathAnim; Load(A, TEXT("A_Shark_Hammerhead_Death")); DeathAnim = A;
}

void ASHSharkActor::BeginPlay()
{
	Super::BeginPlay();
	LoadDefaultAssets();

	MaxHealth = FMath::Max(1.f, Health);
	HomeLocation = GetActorLocation();
	LastLocation = HomeLocation;
	Velocity = GetActorForwardVector() * CruiseSpeed;
	MaxDepth = FMath::Max(MaxDepth, MinDepth + 1.f);
	AttackRadius = FMath::Clamp(AttackRadius, 40.f, DetectionRadius);
	PlayLoop(SwimAnim, 1.f);
	PickWanderTarget();
	if (HasAuthority())
	{
		GetWorldTimerManager().SetTimer(ThinkTimer, this, &ASHSharkActor::ServerThink, 0.3f, true, FMath::FRand() * 0.3f);
	}
}

void ASHSharkActor::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	GetWorldTimerManager().ClearAllTimersForObject(this);
	Super::EndPlay(EndPlayReason);
}

float ASHSharkActor::SurfaceZAt(const FVector& Location) const
{
	const UWorld* World = GetWorld();
	const USHWaterSubsystem* Water = World ? World->GetSubsystem<USHWaterSubsystem>() : nullptr;
	return Water && Water->HasSea() ? Water->GetWaterSurfaceZ(Location) : 0.f;
}

FVector ASHSharkActor::ClampToWater(const FVector& Location) const
{
	const float SurfaceZ = SurfaceZAt(Location);
	return FVector(Location.X, Location.Y, FMath::Clamp(Location.Z, SurfaceZ - MaxDepth, SurfaceZ - MinDepth));
}

void ASHSharkActor::PickWanderTarget()
{
	const FVector2D Offset = FMath::RandPointInCircle(PatrolRadius);
	WanderTarget = ClampToWater(HomeLocation + FVector(Offset.X, Offset.Y, FMath::FRandRange(-300.f, 300.f)));
	WanderTargetEndTime = GetWorld() ? GetWorld()->GetTimeSeconds() + FMath::FRandRange(6.f, 12.f) : 0.f;
}

ASHCharacter* ASHSharkActor::FindNearestSwimmer() const
{
	ASHCharacter* Nearest = nullptr;
	float Best = TNumericLimits<float>::Max();
	const USHWeatherSubsystem* Weather = GetWorld()->GetSubsystem<USHWeatherSubsystem>();
	const float Storm = Weather ? Weather->GetStormAmount() : 0.f;
	for (TActorIterator<ASHCharacter> It(GetWorld()); It; ++It)
	{
		ASHCharacter* Candidate = *It;
		if (!IsValid(Candidate) || !Candidate->GetSurvival() || Candidate->GetSurvival()->IsDead())
		{
			continue;
		}
		const USHCharacterMovementComponent* Movement = Candidate->GetSHMovement();
		if (!Movement || !Movement->IsSwimmingInWater())
		{
			continue;
		}
		const float D2 = FVector::DistSquared(GetActorLocation(), Candidate->GetActorLocation());
		const bool bBleeding = Candidate->GetSurvival()->GetVitals().BleedSeconds > 0.f;
		const bool bSplashing = Candidate->GetVelocity().Size2D() > SHSharkRules::SplashSpeed;
		const bool bAlreadyHunted = CurrentTarget.Get() == Candidate;
		const float Radius = SHSharkRules::SenseRadius(DetectionRadius, bBleeding, Storm, bSplashing) * (bAlreadyHunted ? 1.3f : 1.f);
		if (SHBarracudaRules::CanAcquireTarget(true, true, D2, Radius) && D2 < Best)
		{
			Nearest = Candidate;
			Best = D2;
		}
	}
	return Nearest;
}

void ASHSharkActor::ServerThink()
{
	UWorld* World = GetWorld();
	if (!World || State == ESHSharkState::Dead || State == ESHSharkState::Bite)
	{
		return;
	}
	const float Now = World->GetTimeSeconds();
	if (State == ESHSharkState::Recover && Now < RecoverUntil)
	{
		return;
	}
	CurrentTarget = FindNearestSwimmer();
	if (!CurrentTarget.IsValid())
	{
		State = ESHSharkState::Patrol;
		if (Now >= WanderTargetEndTime || FVector::DistSquared(GetActorLocation(), WanderTarget) < FMath::Square(150.f))
		{
			PickWanderTarget();
		}
		return;
	}
	State = ESHSharkState::Chase;
	if (CircledTarget.Get() != CurrentTarget.Get())
	{
		// A new swimmer: circle first, unless it smells blood or was struck.
		CircledTarget = CurrentTarget;
		const bool bBleeding = CurrentTarget->GetSurvival() && CurrentTarget->GetSurvival()->GetVitals().BleedSeconds > 0.f;
		FirstBiteTime = Now + SHSharkRules::CircleSeconds(bBleeding, bProvoked);
		OrbitSign = FMath::RandBool() ? 1.f : -1.f;
	}
	else if (CurrentTarget->GetSurvival() && CurrentTarget->GetSurvival()->GetVitals().BleedSeconds > 0.f)
	{
		// Fresh blood while it circles: it closes in sooner.
		FirstBiteTime = FMath::Min(FirstBiteTime, Now + SHSharkRules::CircleSeconds(true, false));
	}
	static IConsoleVariable* DebugShark = IConsoleManager::Get().FindConsoleVariable(TEXT("sh.Debug.Shark"));
	if (DebugShark && DebugShark->GetInt() > 0)
	{
		UE_LOG(LogTemp, Display, TEXT("SHSHARK %s target %s dist %.0f circle %.1f s vel %s"), *GetName(), *CurrentTarget->GetName(),
			FVector::Dist(GetActorLocation(), CurrentTarget->GetActorLocation()), FirstBiteTime - Now, *Velocity.ToCompactString());
	}
	if (Now < FirstBiteTime)
	{
		return;
	}
	// Bite from the hammer: measure from the head, not the body centre.
	const FVector Head = GetActorLocation() + GetActorForwardVector() * 150.f;
	const float D2 = FVector::DistSquared(Head, CurrentTarget->GetActorLocation());
	if (SHBarracudaRules::CanAttack(true, true, D2, AttackRadius, Now, NextAttackTime) && AttackDamage > 0.f)
	{
		StartBite();
	}
}

ASHSharkActor* ASHSharkActor::SpawnShark(const UObject* WorldContextObject, FVector Location, FRotator Rotation)
{
	UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(WorldContextObject, EGetWorldErrorMode::ReturnNull) : nullptr;
	if (!World)
	{
		return nullptr;
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	return World->SpawnActor<ASHSharkActor>(ASHSharkActor::StaticClass(), Location, Rotation, Params);
}

void ASHSharkActor::DebugBite()
{
	if (HasAuthority() && State != ESHSharkState::Dead)
	{
		StartBite();
	}
}

void ASHSharkActor::StartBite()
{
	UWorld* World = GetWorld();
	State = ESHSharkState::Bite;
	++BitesStarted;
	NextAttackTime = World->GetTimeSeconds() + AttackInterval;
	MulticastBiteStart();
	World->GetTimerManager().SetTimer(BiteTimer, this, &ASHSharkActor::BiteSnap, BiteHitTime, false);
	const float Length = BiteAnim ? BiteAnim->GetPlayLength() : 1.4f;
	World->GetTimerManager().SetTimer(BiteEndTimer, this, &ASHSharkActor::EndBite, FMath::Max(Length - 0.15f, BiteHitTime + 0.1f), false);
}

void ASHSharkActor::BiteSnap()
{
	if (State != ESHSharkState::Bite)
	{
		return;
	}
	ASHCharacter* Target = CurrentTarget.Get();
	const FVector Jaw = BoneOr(TEXT("jaw"), GetActorLocation() + GetActorForwardVector() * 170.f);
	if (!IsValid(Target))
	{
		return;
	}
	USHSurvivalComponent* Survival = Target->GetSurvival();
	const USHCharacterMovementComponent* Movement = Target->GetSHMovement();
	// The jaw closes where the target is now: a swimmer who dodged in time takes no damage.
	const float Reach = AttackRadius * 1.35f;
	if (Survival && !Survival->IsDead() && Movement && Movement->IsSwimmingInWater()
		&& FVector::DistSquared(Jaw, Target->GetActorLocation()) <= FMath::Square(Reach))
	{
		Survival->ApplyDamage(AttackDamage, USHSurvivalComponent::CauseShark);
		MulticastBlood(FMath::Lerp(Jaw, Target->GetActorLocation(), 0.5f), 14);
	}
}

void ASHSharkActor::EndBite()
{
	if (State != ESHSharkState::Bite)
	{
		return;
	}
	// Swim off after a bite, then come round again.
	State = ESHSharkState::Recover;
	RecoverUntil = GetWorld()->GetTimeSeconds() + 2.5f;
	WanderTarget = ClampToWater(GetActorLocation() + GetActorForwardVector() * 1200.f + FVector(FMath::FRandRange(-600.f, 600.f), FMath::FRandRange(-600.f, 600.f), 0.f));
}

void ASHSharkActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (DeltaSeconds <= 0.f)
	{
		return;
	}
	UWorld* World = GetWorld();
	const float Now = World ? World->GetTimeSeconds() : 0.f;

	// Animation (every machine): loops follow the measured speed; one-shots keep playing until they end.
	const FVector Loc = GetActorLocation();
	const float Speed = (Loc - LastLocation).Size() / DeltaSeconds;
	LastLocation = Loc;
	if (State != ESHSharkState::Dead && Now >= LocalOneShotUntil)
	{
		const bool bFast = Speed > (CruiseSpeed + ChaseSpeed) * 0.5f;
		UAnimSequenceBase* Want = bFast && SwimFastAnim ? SwimFastAnim.Get() : SwimAnim.Get();
		const float Base = bFast ? ChaseSpeed : CruiseSpeed;
		PlayLoop(Want, FMath::Clamp(Speed / FMath::Max(Base, 1.f), 0.6f, 1.6f));
	}
	TickEffects(DeltaSeconds);

	if (!HasAuthority())
	{
		return;
	}
	if (State == ESHSharkState::Dead)
	{
		// Belly-up corpse sinks slowly until it rests on something.
		if (Now - DeathTime > 0.8f)
		{
			FHitResult Hit;
			AddActorWorldOffset(FVector(0.f, 0.f, -35.f * DeltaSeconds), true, &Hit);
		}
		return;
	}

	const bool bChasing = CurrentTarget.IsValid() && (State == ESHSharkState::Chase || State == ESHSharkState::Bite);
	FVector Destination = WanderTarget;
	float WantSpeed = State == ESHSharkState::Recover ? (CruiseSpeed + ChaseSpeed) * 0.5f : CruiseSpeed;
	if (bChasing)
	{
		Destination = CurrentTarget->GetActorLocation();
		WantSpeed = State == ESHSharkState::Bite ? ChaseSpeed * 0.45f : ChaseSpeed;
		if (State == ESHSharkState::Chase && Now < FirstBiteTime)
		{
			Destination = SHSharkRules::OrbitPoint(Loc, CurrentTarget->GetActorLocation(), SHSharkRules::CircleRadius, OrbitSign);
			WantSpeed = CruiseSpeed * 1.8f;
		}
	}
	float Turn = State == ESHSharkState::Bite ? TurnRate * 1.8f : TurnRate;
	if (bChasing && Now >= FirstBiteTime && FVector::DistSquared2D(Loc, Destination) < FMath::Square(900.f))
	{
		// Closing in for the bite: a tight turn, or it would circle outside its own bite reach forever.
		Turn *= 2.5f;
	}
	// Turn in the horizontal plane (a turn through pitch would be cut off by the surface and the shark could
	// never come about); depth follows the destination separately.
	const FVector Flat(1.f, 1.f, 0.f);
	FVector Desired = SHBarracudaRules::SteerToward(Velocity * Flat, Loc * Flat, Destination * Flat, WantSpeed, Turn, DeltaSeconds);
	Desired.Z = FMath::Clamp((Destination.Z - Loc.Z) * 1.5f, -0.4f * WantSpeed, 0.4f * WantSpeed);
	// Big body: speed changes take a moment. The heading follows the steering at once (it already turns at
	// TurnRate); smoothing the vector as well made the shark turn ~25x slower than TurnRate and never come about.
	const float NewSpeed = FMath::FInterpTo(Velocity.Size(), WantSpeed, DeltaSeconds, 2.5f);
	if (!Desired.IsNearlyZero())
	{
		Velocity = Desired.GetSafeNormal() * NewSpeed;
	}

	FHitResult Hit;
	SetActorLocation(ClampToWater(Loc + Velocity * DeltaSeconds), true, &Hit);
	if (Hit.bBlockingHit && !bChasing)
	{
		PickWanderTarget();
	}
	if (!Velocity.IsNearlyZero())
	{
		FRotator Want = Velocity.Rotation();
		Want.Pitch = FMath::Clamp(Want.Pitch, -25.f, 25.f);
		const float YawDelta = FMath::FindDeltaAngleDegrees(GetActorRotation().Yaw, Want.Yaw);
		Want.Roll = FMath::Clamp(YawDelta * 0.6f, -20.f, 20.f);
		SetActorRotation(FMath::RInterpTo(GetActorRotation(), Want, DeltaSeconds, 2.5f));
	}
}

FVector ASHSharkActor::BoneOr(FName Bone, const FVector& Fallback) const
{
	if (Body && Body->GetSkeletalMeshAsset() && Body->GetBoneIndex(Bone) != INDEX_NONE)
	{
		return Body->GetBoneLocation(Bone);
	}
	return Fallback;
}

void ASHSharkActor::TickEffects(float DeltaSeconds)
{
	if (GetNetMode() == NM_DedicatedServer)
	{
		return;
	}
	const FVector Loc = GetActorLocation();
	const float SurfaceZ = SurfaceZAt(Loc);
	Bubbles->KillAboveZ = SurfaceZ - 2.f;
	if (State == ESHSharkState::Dead)
	{
		return;
	}
	// A few bubbles from the gill slits now and then.
	GillTimer -= DeltaSeconds;
	if (GillTimer <= 0.f)
	{
		GillTimer = FMath::FRandRange(0.5f, 1.4f);
		const FVector Head = BoneOr(TEXT("head"), Loc + GetActorForwardVector() * 120.f);
		const FVector Side = GetActorRightVector() * (FMath::RandBool() ? 30.f : -30.f);
		Bubbles->Emit(Head + Side - GetActorForwardVector() * 25.f, FMath::RandRange(1, 3), 6.f, 25.f, FVector::ZeroVector, FVector2D(0.012f, 0.03f), 1.4f, 3.5f);
	}
	// Wake: rings on the surface over the dorsal fin when the shark cruises near the top.
	const FVector Fin = BoneOr(TEXT("spine_02"), Loc);
	const float Depth = SurfaceZ - Fin.Z;
	WakeTimer -= DeltaSeconds;
	if (Depth < 140.f && WakeTimer <= 0.f && !Velocity.IsNearlyZero(10.f))
	{
		WakeTimer = 0.22f;
		const FVector OnSurface(Fin.X, Fin.Y, SurfaceZ + 1.5f);
		Wake->Emit(OnSurface, 1, 10.f, 4.f, FVector::ZeroVector, FVector2D(0.5f, 0.7f), 4.5f, 2.2f);
		Bubbles->KillAboveZ = SurfaceZ - 2.f;
	}
}

void ASHSharkActor::PlayLoop(UAnimSequenceBase* Anim, float Rate)
{
	if (!Body || !Anim)
	{
		return;
	}
	if (CurrentLoop != Anim)
	{
		CurrentLoop = Anim;
		Body->PlayAnimation(Anim, true);
	}
	Body->SetPlayRate(Rate);
}

void ASHSharkActor::PlayOnce(UAnimSequenceBase* Anim)
{
	if (!Body || !Anim)
	{
		return;
	}
	CurrentLoop = nullptr;
	Body->PlayAnimation(Anim, false);
	Body->SetPlayRate(1.f);
	LocalOneShotUntil = (GetWorld() ? GetWorld()->GetTimeSeconds() : 0.f) + Anim->GetPlayLength();
}

void ASHSharkActor::MulticastBiteStart_Implementation()
{
	PlayOnce(BiteAnim);
	if (GetNetMode() != NM_DedicatedServer)
	{
		const FVector Jaw = BoneOr(TEXT("jaw"), GetActorLocation() + GetActorForwardVector() * 170.f);
		Bubbles->Emit(Jaw, 10, 18.f, 70.f, GetActorForwardVector() * 60.f, FVector2D(0.015f, 0.045f), 1.3f, 2.5f);
		if (BiteSound)
		{
			UGameplayStatics::PlaySoundAtLocation(this, BiteSound, Jaw, 1.f, 0.7f);
		}
	}
}

void ASHSharkActor::MulticastBlood_Implementation(FVector_NetQuantize Where, uint8 Amount)
{
	if (GetNetMode() != NM_DedicatedServer)
	{
		Blood->Emit(FVector(Where), Amount, 25.f, 35.f, FVector::ZeroVector, FVector2D(0.18f, 0.35f), 3.2f, 7.f);
	}
}

void ASHSharkActor::MulticastHit_Implementation()
{
	if (State != ESHSharkState::Dead)
	{
		PlayOnce(HitAnim);
	}
}

void ASHSharkActor::MulticastDeath_Implementation()
{
	State = ESHSharkState::Dead;
	DeathTime = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.f;
	PlayOnce(DeathAnim);
	if (GetNetMode() != NM_DedicatedServer)
	{
		Blood->Emit(GetActorLocation(), 18, 80.f, 30.f, FVector::ZeroVector, FVector2D(0.25f, 0.45f), 3.5f, 9.f);
	}
}

float ASHSharkActor::TakeDamage(float DamageAmount, FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser)
{
	if (!HasAuthority() || State == ESHSharkState::Dead || !FMath::IsFinite(DamageAmount) || DamageAmount <= 0.f)
	{
		return 0.f;
	}
	Super::TakeDamage(DamageAmount, DamageEvent, EventInstigator, DamageCauser);
	const float Before = Health;
	Health = FMath::Max(0.f, Health - DamageAmount);

	// Blood where it was struck: the attacker's side of the body.
	FVector Wound = GetActorLocation();
	if (DamageCauser)
	{
		Wound = FMath::Lerp(GetActorLocation(), DamageCauser->GetActorLocation(), 0.25f);
	}
	MulticastBlood(Wound, 8);

	if (Health > 0.f)
	{
		if (State != ESHSharkState::Bite)
		{
			MulticastHit();
		}
		ASHCharacter* Attacker = Cast<ASHCharacter>(DamageCauser ? DamageCauser : (EventInstigator ? EventInstigator->GetPawn() : nullptr));
		if (SHSharkRules::ShouldFlee(Before - Health, Health, MaxHealth) && State != ESHSharkState::Bite)
		{
			// Badly hurt: it bolts away from the attacker and calms down before hunting again.
			const FVector Away = Attacker ? (GetActorLocation() - Attacker->GetActorLocation()).GetSafeNormal2D() : GetActorForwardVector();
			WanderTarget = ClampToWater(GetActorLocation() + Away * 2500.f);
			WanderTargetEndTime = GetWorld()->GetTimeSeconds() + 10.f;
			State = ESHSharkState::Recover;
			RecoverUntil = GetWorld()->GetTimeSeconds() + 10.f;
			CurrentTarget = nullptr;
			CircledTarget = nullptr;
			bProvoked = false;
			return Before - Health;
		}
		// A hurt shark turns on whoever hurt it, at once.
		if (Attacker)
		{
			CurrentTarget = Attacker;
			CircledTarget = Attacker;
			bProvoked = true;
			FirstBiteTime = GetWorld()->GetTimeSeconds();
		}
		return Before - Health;
	}

	GetWorldTimerManager().ClearTimer(ThinkTimer);
	GetWorldTimerManager().ClearTimer(BiteTimer);
	GetWorldTimerManager().ClearTimer(BiteEndTimer);
	CurrentTarget.Reset();
	Velocity = FVector::ZeroVector;
	MulticastDeath();
	if (UWorld* World = GetWorld(); World && DropItem != NAME_None && DropCount > 0)
	{
		FActorSpawnParameters Params;
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		for (int32 Index = 0; Index < DropCount; ++Index)
		{
			const FVector At = GetActorLocation() + FVector(FMath::FRandRange(-80.f, 80.f), FMath::FRandRange(-60.f, 60.f), 40.f);
			if (ASHPickupActor* Meat = World->SpawnActor<ASHPickupActor>(ASHPickupActor::StaticClass(), FTransform(At), Params))
			{
				Meat->SetItem(DropItem, 1);
			}
		}
	}
	SetLifeSpan(90.f);
	return Before;
}
