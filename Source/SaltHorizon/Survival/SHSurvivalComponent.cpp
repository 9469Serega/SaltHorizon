#include "Survival/SHSurvivalComponent.h"
#include "SaltHorizon.h"
#include "Player/SHCharacterMovementComponent.h"
#include "GameFramework/Character.h"
#include "Net/UnrealNetwork.h"
#include "World/SHEnvironmentSubsystem.h"
#include "Engine/World.h"

const FName USHSurvivalComponent::CauseStarvation(TEXT("Starvation"));
const FName USHSurvivalComponent::CauseThirst(TEXT("Thirst"));
const FName USHSurvivalComponent::CauseDrowned(TEXT("Drowned"));
const FName USHSurvivalComponent::CausePoison(TEXT("Poison"));
const FName USHSurvivalComponent::CauseBarracuda(TEXT("Barracuda"));
const FName USHSurvivalComponent::CauseShark(TEXT("Shark"));
const FName USHSurvivalComponent::CauseCrab(TEXT("Crab"));
const FName USHSurvivalComponent::CauseOctopus(TEXT("Octopus"));
const FName USHSurvivalComponent::CauseHypothermia(TEXT("Hypothermia"));
const FName USHSurvivalComponent::CauseHeatstroke(TEXT("Heatstroke"));
const FName USHSurvivalComponent::CauseBleeding(TEXT("Bleeding"));

float USHSurvivalComponent::TargetBodyTemp(const FSHVitals& V, const FSHSurvivalContext& Ctx)
{
	const float Wet = FMath::Clamp(V.Wetness / 100.f, 0.f, 1.f);
	float Target = 36.9f;
	Target += 2.4f * FMath::Clamp(Ctx.Sun, 0.f, 1.f) * (1.f - 0.6f * Wet); // sun heats a dry body most
	Target -= 1.6f * FMath::Clamp(Ctx.Night, 0.f, 1.f);
	Target -= 1.2f * Wet;
	Target -= Ctx.bSwimming ? 0.9f : 0.f;
	Target -= 0.8f * FMath::Clamp(Ctx.Rain, 0.f, 1.f);
	Target += Ctx.bNearFire ? 2.2f : 0.f;
	return FMath::Clamp(Target, 33.f, 40.f);
}

USHSurvivalComponent::USHSurvivalComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickInterval = 0.1f;
	SetIsReplicatedByDefault(true);
}

void USHSurvivalComponent::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(USHSurvivalComponent, Vitals);
	DOREPLIFETIME(USHSurvivalComponent, bDead);
	DOREPLIFETIME(USHSurvivalComponent, DeathCause);
}

float USHSurvivalComponent::StepVitals(FSHVitals& V, const FSHSurvivalTuning& T, float Dt, const FSHSurvivalContext& Ctx, FName& OutCause)
{
	OutCause = NAME_None;
	if (Dt <= 0.f)
	{
		return 0.f;
	}

	// R1: wetness and body temperature (skipped without an environment, e.g. pure unit tests).
	if (Ctx.bHasEnvironment)
	{
		if (Ctx.bSwimming)
		{
			V.Wetness = 100.f;
		}
		else
		{
			const float Dry = T.DryPerSecond * (1.f + 2.5f * FMath::Clamp(Ctx.Sun, 0.f, 1.f) + (Ctx.bNearFire ? 6.f : 0.f));
			V.Wetness = FMath::Clamp(V.Wetness + Dt * (6.f * FMath::Clamp(Ctx.Rain, 0.f, 1.f) - Dry), 0.f, 100.f);
		}
		const float Target = TargetBodyTemp(V, Ctx);
		const float Alpha = 1.f - FMath::Exp(-Dt / FMath::Max(T.BodyTempSeconds, 1.f));
		V.BodyTemp = FMath::Lerp(V.BodyTemp, Target, Alpha);
	}

	V.Food = FMath::Max(V.Food - Dt * 100.f / T.FoodSeconds, 0.f);
	const float ThirstRate = (Ctx.bSwimming ? T.SwimThirstMultiplier : 1.f) * (V.IsOverheated() ? T.OverheatThirstMultiplier : 1.f);
	V.Water = FMath::Max(V.Water - Dt * 100.f / T.WaterSeconds * ThirstRate, 0.f);

	if (Ctx.bHeadUnderwater)
	{
		V.Oxygen = FMath::Max(V.Oxygen - Dt * 100.f / T.AirSeconds, 0.f);
	}
	else
	{
		V.Oxygen = FMath::Min(V.Oxygen + Dt * T.OxygenRefillPerSecond, 100.f);
	}

	float EnergyRate = 1.f;
	if (Ctx.bSprinting)
	{
		EnergyRate = T.SprintEnergyMultiplier;
	}
	else if (Ctx.bSwimming)
	{
		EnergyRate = T.SwimEnergyMultiplier;
	}
	if (V.IsHypothermic())
	{
		EnergyRate *= T.ColdEnergyMultiplier;
	}
	V.Energy = FMath::Max(V.Energy - Dt * 100.f / T.EnergySeconds * EnergyRate, 0.f);

	// Damage: the worst source names the cause.
	float Damage = 0.f;
	float Worst = 0.f;
	auto AddDamage = [&](float Dps, FName Cause)
	{
		const float D = Dps * Dt;
		Damage += D;
		if (D > Worst)
		{
			Worst = D;
			OutCause = Cause;
		}
	};
	if (V.Food <= 0.f)
	{
		AddDamage(T.StarveDamagePerSecond, CauseStarvation);
	}
	if (V.Water <= 0.f)
	{
		AddDamage(T.ThirstDamagePerSecond, CauseThirst);
	}
	if (V.Oxygen <= 0.f)
	{
		AddDamage(T.DrownDamagePerSecond, CauseDrowned);
	}
	if (V.PoisonSeconds > 0.f)
	{
		V.PoisonSeconds = FMath::Max(V.PoisonSeconds - Dt, 0.f);
		AddDamage(T.PoisonDamagePerSecond, CausePoison);
	}

	if (V.BleedSeconds > 0.f)
	{
		V.BleedSeconds = FMath::Max(V.BleedSeconds - Dt, 0.f);
		AddDamage(T.BleedDamagePerSecond, CauseBleeding);
	}
	if (V.BodyTemp < 34.5f)
	{
		AddDamage(T.HypothermiaDamagePerSecond, CauseHypothermia);
	}
	if (V.BodyTemp > 39.2f)
	{
		AddDamage(T.HeatstrokeDamagePerSecond, CauseHeatstroke);
	}

	const bool bUnwell = V.IsHypothermic() || V.IsOverheated();
	if (Damage > 0.f)
	{
		V.Health = FMath::Max(V.Health - Damage, 0.f);
	}
	else if (!bUnwell && V.Food > T.RegenThreshold && V.Water > T.RegenThreshold && V.Health < 100.f)
	{
		V.Health = FMath::Min(V.Health + Dt * T.RegenPerSecond, 100.f);
	}
	return Damage;
}

FSHSurvivalContext USHSurvivalComponent::GatherContext() const
{
	FSHSurvivalContext Ctx;
	if (const ACharacter* Character = Cast<ACharacter>(GetOwner()))
	{
		if (const USHCharacterMovementComponent* Move = Cast<USHCharacterMovementComponent>(Character->GetCharacterMovement()))
		{
			Ctx.bSwimming = Move->IsSwimmingInWater();
			Ctx.bHeadUnderwater = Move->IsHeadUnderwater();
			Ctx.bSprinting = Move->IsSprintMoving();
		}
	}
	Ctx.bHasEnvironment = CachedEnvironment.bHasEnvironment;
	Ctx.Sun = CachedEnvironment.Sun;
	Ctx.Night = CachedEnvironment.Night;
	Ctx.Rain = CachedEnvironment.Rain;
	Ctx.bNearFire = CachedEnvironment.bNearFire;
	return Ctx;
}

void USHSurvivalComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	if (bDead || !GetOwner() || !GetOwner()->HasAuthority())
	{
		return;
	}

	EnvironmentAge += DeltaTime;
	if (EnvironmentAge >= 1.f)
	{
		EnvironmentAge = 0.f;
		const USHEnvironmentSubsystem* Env = GetWorld() ? GetWorld()->GetSubsystem<USHEnvironmentSubsystem>() : nullptr;
		CachedEnvironment.bHasEnvironment = Env != nullptr;
		if (Env)
		{
			const FVector At = GetOwner()->GetActorLocation();
			const bool bCovered = Env->IsCovered(At, GetOwner());
			const float Daylight = Env->GetDaylight();
			CachedEnvironment.Sun = bCovered ? 0.f : Daylight;
			CachedEnvironment.Night = 1.f - Daylight;
			CachedEnvironment.Rain = bCovered ? 0.f : Env->GetRain();
			CachedEnvironment.bNearFire = Env->IsNearFire(At);
		}
	}

	FName Cause;
	StepVitals(Vitals, Tuning, DeltaTime, GatherContext(), Cause);
	OnVitalsChanged.Broadcast(Vitals);
	if (Vitals.Health <= 0.f)
	{
		Die(Cause);
	}
}

void USHSurvivalComponent::AddBleeding(float Seconds)
{
	if (bDead || Seconds <= 0.f)
	{
		return;
	}
	Vitals.BleedSeconds = FMath::Min(Vitals.BleedSeconds + Seconds, Tuning.BleedMaxSeconds);
	OnVitalsChanged.Broadcast(Vitals);
}

void USHSurvivalComponent::ApplyDamage(float Amount, FName Cause)
{
	if (bDead || Amount <= 0.f || !GetOwner() || !GetOwner()->HasAuthority())
	{
		return;
	}
	// R1: bites open a wound.
	if (Cause == CauseShark || Cause == CauseBarracuda)
	{
		Vitals.BleedSeconds = FMath::Min(Vitals.BleedSeconds + Tuning.BiteBleedSeconds, Tuning.BleedMaxSeconds);
	}
	Vitals.Health = FMath::Max(Vitals.Health - Amount, 0.f);
	UE_LOG(LogSaltHorizon, Display, TEXT("SHDAMAGE %.1f from %s, health %.1f"), Amount, *Cause.ToString(), Vitals.Health);
	OnVitalsChanged.Broadcast(Vitals);
	if (Vitals.Health <= 0.f)
	{
		Die(Cause);
	}
}

float USHSurvivalComponent::ApplyConsumableToVitals(FSHVitals& V, const FSHItemRow& Item, const FSHSurvivalTuning& T, float PoisonRoll)
{
	static const FName CurePoison(TEXT("poison"));

	V.Food = FMath::Clamp(V.Food + Item.Food, 0.f, 100.f);
	V.Water = FMath::Clamp(V.Water + Item.Water, 0.f, 100.f);
	V.Energy = FMath::Clamp(V.Energy + Item.Energy, 0.f, 100.f);
	static const FName CureBleeding(TEXT("bleeding"));
	static const FName CureCold(TEXT("cold"));
	if (Item.Cures.Contains(CurePoison))
	{
		V.PoisonSeconds = 0.f;
	}
	if (Item.Cures.Contains(CureBleeding))
	{
		V.BleedSeconds = 0.f;
	}
	if (Item.Cures.Contains(CureCold))
	{
		V.BodyTemp = FMath::Max(V.BodyTemp, 36.6f); // hot drink
	}
	if (Item.PoisonChance > 0.f && PoisonRoll < Item.PoisonChance)
	{
		V.PoisonSeconds += T.FoodPoisonSeconds;
	}
	if (Item.Health < 0.f)
	{
		return -Item.Health;
	}
	V.Health = FMath::Min(V.Health + Item.Health, 100.f);
	return 0.f;
}

void USHSurvivalComponent::ApplyConsumable(const FSHItemRow& Item)
{
	if (bDead || !GetOwner() || !GetOwner()->HasAuthority())
	{
		return;
	}
	const float Damage = ApplyConsumableToVitals(Vitals, Item, Tuning, FMath::FRand());
	OnVitalsChanged.Broadcast(Vitals);
	if (Damage > 0.f)
	{
		ApplyDamage(Damage, CausePoison);
	}
}

void USHSurvivalComponent::Revive()
{
	if (!GetOwner() || !GetOwner()->HasAuthority())
	{
		return;
	}
	Vitals.Health = 60.f;
	Vitals.Food = FMath::Max(Vitals.Food, 40.f);
	Vitals.Water = FMath::Max(Vitals.Water, 40.f);
	Vitals.Oxygen = 100.f;
	Vitals.Energy = FMath::Max(Vitals.Energy, 60.f);
	Vitals.PoisonSeconds = 0.f;
	Vitals.BleedSeconds = 0.f;
	Vitals.BodyTemp = 37.f;
	Vitals.Wetness = 0.f;
	const bool bWasDead = bDead;
	bDead = false;
	DeathCause = NAME_None;
	OnVitalsChanged.Broadcast(Vitals);
	if (bWasDead)
	{
		OnRevived.Broadcast();
	}
}

void USHSurvivalComponent::SetVitals(const FSHVitals& NewVitals)
{
	if (!GetOwner() || !GetOwner()->HasAuthority())
	{
		return;
	}
	Vitals = NewVitals;
	OnVitalsChanged.Broadcast(Vitals);
}

void USHSurvivalComponent::Die(FName Cause)
{
	if (bDead)
	{
		return;
	}
	bDead = true;
	DeathCause = Cause;
	OnDied.Broadcast(Cause);
}

void USHSurvivalComponent::OnRep_Vitals()
{
	OnVitalsChanged.Broadcast(Vitals);
}

void USHSurvivalComponent::OnRep_Dead()
{
	if (bDead)
	{
		OnDied.Broadcast(DeathCause);
	}
	else
	{
		OnRevived.Broadcast();
	}
}
