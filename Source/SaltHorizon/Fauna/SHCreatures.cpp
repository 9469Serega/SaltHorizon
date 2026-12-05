#include "Fauna/SHCreatures.h"

#include "Fauna/SHBarracudaRules.h"
#include "Fauna/SHFXPuffs.h"
#include "Player/SHCharacter.h"
#include "Survival/SHSurvivalComponent.h"
#include "Components/BoxComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/World.h"
#include "TimerManager.h"

namespace
{
	const FName CIdle(TEXT("Idle"));
	const FName CWalk(TEXT("Walk"));
	const FName CRun(TEXT("Run"));
	const FName CAttack(TEXT("Attack"));
	const FName CBurrow(TEXT("Burrow"));
	const FName CSwim(TEXT("Swim"));
	const FName CSwimFast(TEXT("SwimFast"));
	const FName CGlide(TEXT("Glide"));
	const FName CTurnL(TEXT("TurnL"));
	const FName CTurnR(TEXT("TurnR"));
	const FName CBreathe(TEXT("Breathe"));
	const FName CCrawl(TEXT("Crawl"));
	const FName CInk(TEXT("Ink"));
	const FName CGrab(TEXT("Grab"));
	const FName CHitClip(TEXT("Hit"));
	const FName CDeathClip(TEXT("Death"));

	FVector Flat(const FVector& V)
	{
		return FVector(V.X, V.Y, 0.f);
	}

	void HurtPlayer(AActor* Target, float Damage, FName Cause)
	{
		if (ASHCharacter* Character = Cast<ASHCharacter>(Target))
		{
			if (USHSurvivalComponent* Survival = Character->GetSurvival(); Survival && !Survival->IsDead())
			{
				Survival->ApplyDamage(Damage, Cause);
			}
		}
	}
}

// ============================================================ crab

ASHCrabActor::ASHCrabActor()
{
	AssetName = TEXT("Crab_Mud");
	ClipNames = {CIdle, CWalk, CRun, CAttack, CBurrow, CHitClip, CDeathClip};
	Health = 25.f;
	DropItem = FName("crab_meat");
	DropCount = 2;
	CorpseLife = 60.f;
	// Origin of the mesh is on the ground under the body; the box sits on top of it.
	Collision->SetBoxExtent(FVector(13.f, 16.f, 6.f));
	Body->SetRelativeLocation(FVector(0.f, 0.f, -6.f));
	SetCloudMaterial(TEXT("/Game/SaltHorizon/Materials/M_FX_Sand"));
	Cloud->Buoyancy = 0.f;
	Cloud->Drag = 2.5f;
}

void ASHCrabActor::BeginPlay()
{
	Super::BeginPlay();
	float G = 0.f;
	if (HasAuthority() && GroundZAt(GetActorLocation(), G, 200.f, 600.f))
	{
		SetActorLocation(FVector(GetActorLocation().X, GetActorLocation().Y, G + 6.f));
		HomeLocation = GetActorLocation();
	}
	NextWanderTime = Now() + FMath::FRandRange(0.5f, 3.f);
}

void ASHCrabActor::SetFleeFrom(const FVector& From)
{
	FVector Away = Flat(GetActorLocation() - From).GetSafeNormal();
	if (Away.IsNearlyZero())
	{
		Away = GetActorRightVector();
	}
	// Run off to one side a little, the way crabs do.
	Away = Away.RotateAngleAxis(FMath::FRandRange(-35.f, 35.f), FVector::UpVector);
	MoveTarget = GetActorLocation() + Away * 500.f;
}

void ASHCrabActor::ServerThink()
{
	const float T = Now();
	if (Mode == (uint8)ESHCrabMode::Busy)
	{
		if (T < BusyUntil)
		{
			return;
		}
		SetMode((uint8)ESHCrabMode::Idle);
	}
	ASHCharacter* Player = FindNearestPlayer(FearRadius * 2.f, false);
	const float D = Player ? FVector::Dist(GetActorLocation(), Player->GetActorLocation()) : 1.e9f;
	if (Player)
	{
		Threat = Player;
	}

	if (Mode == (uint8)ESHCrabMode::Burrowed)
	{
		if (D < FearRadius * 1.6f)
		{
			CalmSince = T;
		}
		else if (T - CalmSince > 6.f)
		{
			// Dig out: the idle loop snaps the body back up; a little sand flies.
			SetMode((uint8)ESHCrabMode::Idle);
			MulticastCloud(GetActorLocation(), 6, 0.6f);
			NextWanderTime = T + 2.f;
		}
		return;
	}
	if (D < PinchRadius && T >= NextPinchTime)
	{
		StartPinch();
		return;
	}
	if (D < FearRadius)
	{
		SetFleeFrom(Player->GetActorLocation());
		SetMode((uint8)ESHCrabMode::Run);
		FleeTime += ThinkInterval;
		if (FleeTime > 3.5f)
		{
			StartBurrow();
		}
		return;
	}
	FleeTime = FMath::Max(0.f, FleeTime - ThinkInterval * 0.5f);
	if (Mode == (uint8)ESHCrabMode::Run)
	{
		if (FVector::Dist2D(GetActorLocation(), MoveTarget) > 40.f && FleeTime > 0.f)
		{
			return;
		}
		SetMode((uint8)ESHCrabMode::Idle);
		NextWanderTime = T + FMath::FRandRange(1.f, 3.f);
	}
	if (Mode == (uint8)ESHCrabMode::Walk && FVector::Dist2D(GetActorLocation(), MoveTarget) < 20.f)
	{
		SetMode((uint8)ESHCrabMode::Idle);
		NextWanderTime = T + FMath::FRandRange(2.f, 5.f);
	}
	if (T >= NextWanderTime)
	{
		if (Mode == (uint8)ESHCrabMode::Idle)
		{
			const FVector2D O = FMath::RandPointInCircle(WanderRadius);
			MoveTarget = HomeLocation + FVector(O.X, O.Y, 0.f);
			SetMode((uint8)ESHCrabMode::Walk);
			NextWanderTime = T + FMath::FRandRange(3.f, 6.f);
		}
		else
		{
			SetMode((uint8)ESHCrabMode::Idle);
			NextWanderTime = T + FMath::FRandRange(2.f, 5.f);
		}
	}
}

void ASHCrabActor::ServerMove(float DeltaSeconds)
{
	const bool bRun = Mode == (uint8)ESHCrabMode::Run;
	if (Mode == (uint8)ESHCrabMode::Busy)
	{
		if (AActor* Target = Threat.Get(); Target && IsOneShotPlaying())
		{
			TurnToward(Flat(Target->GetActorLocation() - GetActorLocation()).Rotation().Yaw, 300.f, DeltaSeconds);
		}
		return;
	}
	if (!bRun && Mode != (uint8)ESHCrabMode::Walk)
	{
		return;
	}
	const FVector Loc = GetActorLocation();
	const FVector Dir = Flat(MoveTarget - Loc).GetSafeNormal();
	if (Dir.IsNearlyZero())
	{
		return;
	}
	// Crabs walk sideways: turn so the right (or left) side leads, whichever is the smaller turn.
	const float DirYaw = Dir.Rotation().Yaw;
	const float YawRight = DirYaw - 90.f;
	const float YawLeft = DirYaw + 90.f;
	const float Cur = GetActorRotation().Yaw;
	SideSign = FMath::Abs(FMath::FindDeltaAngleDegrees(Cur, YawRight)) <= FMath::Abs(FMath::FindDeltaAngleDegrees(Cur, YawLeft)) ? 1.f : -1.f;
	TurnToward(SideSign > 0.f ? YawRight : YawLeft, bRun ? 360.f : 120.f, DeltaSeconds);

	const float Speed = bRun ? RunSpeed : WalkSpeed;
	FVector Next = Loc + Dir * Speed * DeltaSeconds;
	float G = 0.f;
	if (!GroundZAt(Next, G, 60.f, 200.f) || FMath::Abs(G + 6.f - Loc.Z) > 35.f
		|| (HasSea() && SurfaceZAt(Next) - G > 120.f))
	{
		// Cliff, hole or deep water: stop and try elsewhere.
		MoveTarget = Loc - Dir * 150.f;
		return;
	}
	Next.Z = G + 6.f;
	SetActorLocation(Next);
}

void ASHCrabActor::ChooseLoop(float Speed)
{
	switch ((ESHCrabMode)Mode)
	{
	case ESHCrabMode::Walk:
		PlayLoop(CWalk, FMath::Clamp(Speed / FMath::Max(WalkSpeed, 1.f), 0.5f, 1.6f));
		break;
	case ESHCrabMode::Run:
		PlayLoop(CRun, FMath::Clamp(Speed / FMath::Max(RunSpeed, 1.f), 0.6f, 1.5f));
		break;
	case ESHCrabMode::Burrowed:
		break; // hold the last frame of Burrow
	default:
		PlayLoop(CIdle, 1.f);
		break;
	}
}

void ASHCrabActor::StartPinch()
{
	SetMode((uint8)ESHCrabMode::Busy);
	const float Len = ServerOneShot(CAttack);
	BusyUntil = Now() + FMath::Max(Len, PinchTime + 0.2f);
	NextPinchTime = BusyUntil + 1.5f;
	GetWorldTimerManager().SetTimer(PinchTimer, this, &ASHCrabActor::Pinch, PinchTime, false);
}

void ASHCrabActor::Pinch()
{
	AActor* Target = Threat.Get();
	if (!bDead && Target && FVector::Dist(GetActorLocation(), Target->GetActorLocation()) <= PinchRadius * 1.4f)
	{
		HurtPlayer(Target, PinchDamage, USHSurvivalComponent::CauseCrab);
	}
}

void ASHCrabActor::StartBurrow()
{
	SetMode((uint8)ESHCrabMode::Busy);
	FleeTime = 0.f;
	const float Len = ServerOneShot(CBurrow);
	BusyUntil = Now() + Len + 0.1f;
	GetWorldTimerManager().SetTimer(BurrowTimer, this, &ASHCrabActor::FinishBurrow, FMath::Max(Len, 0.1f), false);
}

void ASHCrabActor::FinishBurrow()
{
	if (!bDead)
	{
		SetMode((uint8)ESHCrabMode::Burrowed);
		CalmSince = Now();
	}
}

void ASHCrabActor::OnHurt(AActor* Attacker)
{
	Threat = Attacker;
	if (Mode == (uint8)ESHCrabMode::Burrowed)
	{
		SetMode((uint8)ESHCrabMode::Idle);
	}
	if (Attacker && FVector::Dist(GetActorLocation(), Attacker->GetActorLocation()) < PinchRadius * 1.3f && Now() >= NextPinchTime)
	{
		StartPinch();
		return;
	}
	if (Mode != (uint8)ESHCrabMode::Busy && Attacker)
	{
		SetFleeFrom(Attacker->GetActorLocation());
		SetMode((uint8)ESHCrabMode::Run);
		FleeTime = 1.f;
	}
}

void ASHCrabActor::DebugScare()
{
	if (HasAuthority() && !bDead)
	{
		SetFleeFrom(GetActorLocation() + GetActorForwardVector() * 100.f);
		SetMode((uint8)ESHCrabMode::Run);
		FleeTime = 3.5f;
		GetWorldTimerManager().SetTimer(BurrowTimer, this, &ASHCrabActor::StartBurrow, 1.5f, false);
	}
}

void ASHCrabActor::OnOneShotFX(FName Clip)
{
	if (Clip == CBurrow)
	{
		// Sand kicked up around the shell while it digs in.
		Cloud->Emit(GetActorLocation() - FVector(0.f, 0.f, 4.f), 10, 14.f, 30.f, FVector(0.f, 0.f, 20.f), FVector2D(0.06f, 0.12f), 2.2f, 1.6f);
	}
}

// ============================================================ turtle

ASHTurtleActor::ASHTurtleActor()
{
	AssetName = TEXT("Turtle_Green");
	ClipNames = {CSwim, CSwimFast, CGlide, CTurnL, CTurnR, CBreathe, CCrawl, CHitClip, CDeathClip};
	Health = 120.f;
	DropItem = FName("turtle_shell");
	DropCount = 1;
	ExtraDropItem = FName("raw_meat");
	ExtraDropCount = 2;
	CorpseLife = 90.f;
	CorpseSinkSpeed = 22.f;
	ThinkInterval = 0.3f;
	Collision->SetBoxExtent(FVector(55.f, 45.f, 15.f));
}

void ASHTurtleActor::BeginPlay()
{
	Super::BeginPlay();
	Velocity = GetActorForwardVector() * CruiseSpeed;
	LastYaw = GetActorRotation().Yaw;
	NextBreath = Now() + FMath::FRandRange(BreathInterval.X, BreathInterval.Y) * 0.4f;
	PickWanderTarget();
}

FVector ASHTurtleActor::ClampToWater(const FVector& Location) const
{
	const float SurfaceZ = SurfaceZAt(Location);
	const float Top = SurfaceZ - (bGoingUp || Mode == (uint8)ESHTurtleMode::Breathe ? 16.f : MinDepth);
	float Z = FMath::Clamp(Location.Z, SurfaceZ - MaxDepth, Top);
	float G = 0.f;
	if (GroundZAt(FVector(Location.X, Location.Y, Z), G, 50.f, 3000.f))
	{
		Z = FMath::Max(Z, FMath::Min(G + 45.f, Top));
	}
	return FVector(Location.X, Location.Y, Z);
}

void ASHTurtleActor::PickWanderTarget()
{
	const FVector2D O = FMath::RandPointInCircle(PatrolRadius);
	WanderTarget = ClampToWater(HomeLocation + FVector(O.X, O.Y, FMath::FRandRange(-250.f, 150.f)));
	WanderUntil = Now() + FMath::FRandRange(8.f, 15.f);
}

void ASHTurtleActor::Flee(const FVector& From)
{
	FVector Away = Flat(GetActorLocation() - From).GetSafeNormal();
	if (Away.IsNearlyZero())
	{
		Away = GetActorForwardVector();
	}
	WanderTarget = ClampToWater(GetActorLocation() + Away * 1500.f - FVector(0.f, 0.f, 200.f));
	FleeUntil = Now() + 5.f;
	bGoingUp = false;
	SetMode((uint8)ESHTurtleMode::Fast);
}

void ASHTurtleActor::ServerThink()
{
	const float T = Now();
	if (Mode == (uint8)ESHTurtleMode::Breathe)
	{
		if (T >= BreatheUntil)
		{
			bGoingUp = false;
			NextBreath = T + FMath::FRandRange(BreathInterval.X, BreathInterval.Y);
			SetMode((uint8)ESHTurtleMode::Swim);
			WanderTarget = ClampToWater(GetActorLocation() + Flat(GetActorForwardVector()) * 900.f - FVector(0.f, 0.f, FMath::FRandRange(250.f, 500.f)));
			WanderUntil = T + 8.f;
		}
		return;
	}
	if (T < FleeUntil)
	{
		return;
	}
	if (ASHCharacter* Swimmer = FindNearestPlayer(260.f, true))
	{
		Flee(Swimmer->GetActorLocation());
		FleeUntil = T + 3.f;
		return;
	}
	if (Mode == (uint8)ESHTurtleMode::Fast)
	{
		SetMode((uint8)ESHTurtleMode::Swim);
		PickWanderTarget();
	}
	if (!bGoingUp && T >= NextBreath)
	{
		bGoingUp = true;
	}
	if (bGoingUp)
	{
		const FVector Loc = GetActorLocation();
		const float SurfaceZ = SurfaceZAt(Loc);
		WanderTarget = FVector(Loc.X, Loc.Y, SurfaceZ) + Flat(GetActorForwardVector()) * 250.f;
		WanderTarget.Z = SurfaceZ - 16.f;
		if (Loc.Z > SurfaceZ - 40.f)
		{
			SetMode((uint8)ESHTurtleMode::Breathe);
			BreatheUntil = T + FMath::Max(ServerOneShot(CBreathe), 1.f) + 0.5f;
		}
		return;
	}
	if (Mode == (uint8)ESHTurtleMode::Swim && T > GlideUntil && FMath::FRand() < 0.06f)
	{
		SetMode((uint8)ESHTurtleMode::Glide);
		GlideUntil = T + FMath::FRandRange(4.f, 8.f);
	}
	else if (Mode == (uint8)ESHTurtleMode::Glide && T > GlideUntil)
	{
		SetMode((uint8)ESHTurtleMode::Swim);
		GlideUntil = T + 6.f;
	}
	if (T >= WanderUntil || FVector::DistSquared(GetActorLocation(), WanderTarget) < FMath::Square(150.f))
	{
		PickWanderTarget();
	}
}

void ASHTurtleActor::ServerMove(float DeltaSeconds)
{
	const FVector Loc = GetActorLocation();
	float WantSpeed = CruiseSpeed;
	float Turn = 0.9f;
	switch ((ESHTurtleMode)Mode)
	{
	case ESHTurtleMode::Glide: WantSpeed = CruiseSpeed * 0.8f; break;
	case ESHTurtleMode::Fast: WantSpeed = FleeSpeed; Turn = 1.8f; break;
	case ESHTurtleMode::Breathe: WantSpeed = 12.f; break;
	default: break;
	}
	const FVector Desired = SHBarracudaRules::SteerToward(Velocity, Loc, WanderTarget, WantSpeed, Turn, DeltaSeconds);
	Velocity = FMath::VInterpTo(Velocity, Desired, DeltaSeconds, 1.5f);
	if (Mode == (uint8)ESHTurtleMode::Breathe)
	{
		Velocity.Z = 0.f;
	}
	else if (bGoingUp)
	{
		// Out of air: head for the top at a steady climb whatever the steering says.
		Velocity.Z = FMath::Max(Velocity.Z, 55.f);
	}
	SetActorLocation(ClampToWater(Loc + Velocity * DeltaSeconds));
	if (!Velocity.IsNearlyZero(1.f))
	{
		FRotator Want = Velocity.Rotation();
		Want.Pitch = Mode == (uint8)ESHTurtleMode::Breathe ? 8.f : FMath::Clamp(Want.Pitch, -30.f, 30.f);
		const float YawDelta = FMath::FindDeltaAngleDegrees(GetActorRotation().Yaw, Want.Yaw);
		Want.Roll = FMath::Clamp(YawDelta * 0.4f, -15.f, 15.f);
		SetActorRotation(FMath::RInterpTo(GetActorRotation(), Want, DeltaSeconds, 1.6f));
	}
}

void ASHTurtleActor::ChooseLoop(float Speed)
{
	const float Dt = GetWorld() ? FMath::Max(GetWorld()->GetDeltaSeconds(), 1.e-3f) : 0.016f;
	const float Yaw = GetActorRotation().Yaw;
	YawRate = FMath::FInterpTo(YawRate, FMath::FindDeltaAngleDegrees(LastYaw, Yaw) / Dt, Dt, 4.f);
	LastYaw = Yaw;
	switch ((ESHTurtleMode)Mode)
	{
	case ESHTurtleMode::Fast:
		PlayLoop(CSwimFast, FMath::Clamp(Speed / FMath::Max(FleeSpeed, 1.f), 0.7f, 1.4f));
		break;
	case ESHTurtleMode::Glide:
	case ESHTurtleMode::Breathe:
		PlayLoop(CGlide, 1.f);
		break;
	default:
		if (FMath::Abs(YawRate) > 18.f)
		{
			PlayLoop(YawRate > 0.f ? CTurnR : CTurnL, 1.f);
		}
		else
		{
			PlayLoop(CSwim, FMath::Clamp(Speed / FMath::Max(CruiseSpeed, 1.f), 0.6f, 1.5f));
		}
		break;
	}
}

void ASHTurtleActor::OnHurt(AActor* Attacker)
{
	MulticastCloud(GetActorLocation(), 6, 0.8f);
	Flee(Attacker ? Attacker->GetActorLocation() : GetActorLocation() + GetActorForwardVector() * 100.f);
	FleeUntil = Now() + 6.f;
}

void ASHTurtleActor::OnOneShotFX(FName Clip)
{
	if (Clip == CBreathe)
	{
		// Breath out just before the breath in: a few bubbles at the snout.
		Bubbles->KillAboveZ = SurfaceZAt(GetActorLocation()) - 1.f;
		const FVector Head = BoneOr(TEXT("head"), GetActorLocation() + GetActorForwardVector() * 70.f);
		Bubbles->Emit(Head, 6, 5.f, 30.f, FVector::ZeroVector, FVector2D(0.01f, 0.025f), 1.3f, 1.2f);
	}
}

void ASHTurtleActor::OnDeathFX()
{
	Cloud->Emit(GetActorLocation(), 12, 40.f, 25.f, FVector::ZeroVector, FVector2D(0.2f, 0.35f), 3.f, 8.f);
}

void ASHTurtleActor::DebugScare()
{
	if (HasAuthority() && !bDead)
	{
		Flee(GetActorLocation() + GetActorForwardVector() * 200.f);
	}
}

void ASHTurtleActor::DebugBreathe()
{
	if (HasAuthority() && !bDead)
	{
		NextBreath = Now();
		FleeUntil = 0.f;
	}
}

// ============================================================ octopus

ASHOctopusActor::ASHOctopusActor()
{
	AssetName = TEXT("Octopus_Day");
	ClipNames = {CIdle, CCrawl, CSwim, CInk, CGrab, CHitClip, CDeathClip};
	Health = 60.f;
	DropItem = FName("octopus_ink");
	DropCount = 1;
	CorpseLife = 60.f;
	// "Giant octopus" ink: the day octopus model (130 cm span) scaled up x1.8.
	Collision->SetBoxExtent(FVector(60.f, 60.f, 18.f));
	Body->SetRelativeLocation(FVector(0.f, 0.f, -18.f));
	Body->SetRelativeScale3D(FVector(1.8f));
	SetCloudMaterial(TEXT("/Game/SaltHorizon/Materials/M_FX_Ink"));
	Cloud->PoolSize = 60;
	Cloud->Buoyancy = 2.f;
	Cloud->Drag = 0.9f;
}

void ASHOctopusActor::BeginPlay()
{
	Super::BeginPlay();
	float G = 0.f;
	if (HasAuthority() && GroundZAt(GetActorLocation(), G, 300.f, 3000.f))
	{
		SetActorLocation(FVector(GetActorLocation().X, GetActorLocation().Y, G + 18.f));
		HomeLocation = GetActorLocation();
	}
	NextWanderTime = Now() + FMath::FRandRange(2.f, 6.f);
}

void ASHOctopusActor::ServerThink()
{
	const float T = Now();
	if (Mode == (uint8)ESHOctopusMode::Busy)
	{
		if (T < BusyUntil)
		{
			return;
		}
		SetMode((uint8)ESHOctopusMode::Idle);
	}
	if (Mode == (uint8)ESHOctopusMode::Jet)
	{
		if (T < JetUntil)
		{
			return;
		}
		SetMode((uint8)ESHOctopusMode::Idle);
		NextWanderTime = T + FMath::FRandRange(2.f, 4.f);
	}
	if (ASHCharacter* Swimmer = FindNearestPlayer(FearRadius, true))
	{
		Threat = Swimmer;
		const float D = FVector::Dist(GetActorLocation(), Swimmer->GetActorLocation());
		if (D < GrabRadius && T >= NextGrab && (T < NextInk || FMath::FRand() < 0.4f))
		{
			StartGrab(Swimmer);
		}
		else if (T >= NextInk)
		{
			StartInk(Swimmer->GetActorLocation());
		}
		else
		{
			MoveTarget = GetActorLocation() + Flat(GetActorLocation() - Swimmer->GetActorLocation()).GetSafeNormal() * 300.f;
			SetMode((uint8)ESHOctopusMode::Crawl);
		}
		return;
	}
	if (Mode == (uint8)ESHOctopusMode::Crawl && FVector::Dist2D(GetActorLocation(), MoveTarget) < 25.f)
	{
		SetMode((uint8)ESHOctopusMode::Idle);
		NextWanderTime = T + FMath::FRandRange(3.f, 8.f);
	}
	if (T >= NextWanderTime)
	{
		if (Mode == (uint8)ESHOctopusMode::Idle)
		{
			const FVector2D O = FMath::RandPointInCircle(WanderRadius);
			MoveTarget = HomeLocation + FVector(O.X, O.Y, 0.f);
			SetMode((uint8)ESHOctopusMode::Crawl);
			NextWanderTime = T + FMath::FRandRange(5.f, 10.f);
		}
		else
		{
			SetMode((uint8)ESHOctopusMode::Idle);
			NextWanderTime = T + FMath::FRandRange(3.f, 8.f);
		}
	}
}

void ASHOctopusActor::ServerMove(float DeltaSeconds)
{
	const float T = Now();
	const FVector Loc = GetActorLocation();
	float G = Loc.Z - 18.f;
	const bool bGround = GroundZAt(Loc, G, 60.f, 3000.f);
	const float SurfaceZ = SurfaceZAt(Loc);

	if (Mode == (uint8)ESHOctopusMode::Jet)
	{
		// Jet: mantle first (the body's -X), fast at first, slowing as the water drags.
		const float Left = FMath::Clamp((JetUntil - T) / 2.2f, 0.f, 1.f);
		FVector Next = Loc + JetDir * FMath::Max(JetSpeed * Left, 40.f) * DeltaSeconds;
		Next.Z = FMath::Min(Next.Z, SurfaceZ - 50.f);
		if (bGround)
		{
			Next.Z = FMath::Max(Next.Z, G + 18.f);
		}
		SetActorLocation(Next);
		TurnToward(JetDir.Rotation().Yaw + 180.f, 360.f, DeltaSeconds);
		return;
	}
	// Settle back onto the floor after a jet.
	FVector Next = Loc;
	if (bGround)
	{
		Next.Z = FMath::FInterpConstantTo(Loc.Z, G + 18.f, DeltaSeconds, 70.f);
	}
	if (Mode == (uint8)ESHOctopusMode::Busy)
	{
		if (AActor* Target = Threat.Get(); Target && IsOneShotPlaying())
		{
			TurnToward(Flat(Target->GetActorLocation() - Loc).Rotation().Yaw, 240.f, DeltaSeconds);
		}
	}
	else if (Mode == (uint8)ESHOctopusMode::Crawl)
	{
		const FVector Dir = Flat(MoveTarget - Loc).GetSafeNormal();
		if (!Dir.IsNearlyZero())
		{
			TurnToward(Dir.Rotation().Yaw, 90.f, DeltaSeconds);
			FVector Step = Next + Dir * CrawlSpeed * DeltaSeconds;
			float G2 = 0.f;
			if (GroundZAt(Step, G2, 80.f, 400.f) && SurfaceZAt(Step) - G2 > 80.f && FMath::Abs(G2 - G) < 40.f)
			{
				Step.Z = FMath::FInterpConstantTo(Loc.Z, G2 + 18.f, DeltaSeconds, 70.f);
				Next = Step;
			}
			else
			{
				MoveTarget = Loc - Dir * 200.f;
			}
		}
	}
	SetActorLocation(Next);
}

void ASHOctopusActor::ChooseLoop(float Speed)
{
	switch ((ESHOctopusMode)Mode)
	{
	case ESHOctopusMode::Jet:
		PlayLoop(CSwim, 1.2f);
		break;
	case ESHOctopusMode::Crawl:
		PlayLoop(CCrawl, FMath::Clamp(Speed / FMath::Max(CrawlSpeed, 1.f), 0.5f, 1.5f));
		break;
	default:
		PlayLoop(CIdle, 1.f);
		break;
	}
}

void ASHOctopusActor::StartInk(const FVector& From)
{
	const float T = Now();
	SetMode((uint8)ESHOctopusMode::Busy);
	NextInk = T + InkCooldown;
	FVector Away = Flat(GetActorLocation() - From).GetSafeNormal();
	if (Away.IsNearlyZero())
	{
		Away = -GetActorForwardVector();
	}
	// Face the threat: the siphon squirts toward it and the jet then drives the mantle away.
	SetActorRotation(FRotator(0.f, (-Away).Rotation().Yaw, 0.f));
	JetDir = (Away + FVector(0.f, 0.f, 0.35f)).GetSafeNormal();
	ServerOneShot(CInk);
	BusyUntil = T + InkTime + 0.05f;
	GetWorldTimerManager().SetTimer(InkTimer, this, &ASHOctopusActor::ReleaseInk, InkTime, false);
}

void ASHOctopusActor::ReleaseInk()
{
	if (bDead)
	{
		return;
	}
	const FVector Siphon = GetActorLocation() + FVector(0.f, 0.f, 25.f) - JetDir * 30.f;
	MulticastCloud(Siphon, 34, 3.2f);
	MulticastBubbles(Siphon, 8);
	SetMode((uint8)ESHOctopusMode::Jet);
	JetUntil = Now() + 2.2f;
}

void ASHOctopusActor::StartGrab(AActor* Target)
{
	SetMode((uint8)ESHOctopusMode::Busy);
	Threat = Target;
	const float Len = ServerOneShot(CGrab);
	BusyUntil = Now() + FMath::Max(Len, GrabTime + 0.2f);
	NextGrab = BusyUntil + 2.5f;
	GetWorldTimerManager().SetTimer(GrabTimer, this, &ASHOctopusActor::GrabHit, GrabTime, false);
}

void ASHOctopusActor::GrabHit()
{
	AActor* Target = Threat.Get();
	if (!bDead && Target && FVector::Dist(GetActorLocation(), Target->GetActorLocation()) <= GrabRadius * 1.5f)
	{
		HurtPlayer(Target, GrabDamage, USHSurvivalComponent::CauseOctopus);
	}
}

void ASHOctopusActor::OnHurt(AActor* Attacker)
{
	Threat = Attacker;
	if (Mode == (uint8)ESHOctopusMode::Jet || Mode == (uint8)ESHOctopusMode::Busy)
	{
		return;
	}
	const FVector From = Attacker ? Attacker->GetActorLocation() : GetActorLocation() + GetActorForwardVector() * 100.f;
	if (Now() >= NextInk)
	{
		StartInk(From);
	}
	else if (Attacker && Now() >= NextGrab && FVector::Dist(GetActorLocation(), From) < GrabRadius * 1.3f)
	{
		StartGrab(Attacker);
	}
}

void ASHOctopusActor::DebugScare()
{
	if (HasAuthority() && !bDead)
	{
		NextInk = 0.f;
		StartInk(GetActorLocation() + GetActorForwardVector() * 150.f);
	}
}
