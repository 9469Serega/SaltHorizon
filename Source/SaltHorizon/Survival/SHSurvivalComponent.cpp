#include "Survival/SHSurvivalComponent.h"
#include "Player/SHCharacterMovementComponent.h"
#include "GameFramework/Character.h"
#include "Net/UnrealNetwork.h"

const FName USHSurvivalComponent::CauseStarvation(TEXT("Starvation"));
const FName USHSurvivalComponent::CauseThirst(TEXT("Thirst"));
const FName USHSurvivalComponent::CauseDrowned(TEXT("Drowned"));
const FName USHSurvivalComponent::CausePoison(TEXT("Poison"));
const FName USHSurvivalComponent::CauseBarracuda(TEXT("Barracuda"));
const FName USHSurvivalComponent::CauseShark(TEXT("Shark"));
const FName USHSurvivalComponent::CauseCrab(TEXT("Crab"));
const FName USHSurvivalComponent::CauseOctopus(TEXT("Octopus"));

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

	V.Food = FMath::Max(V.Food - Dt * 100.f / T.FoodSeconds, 0.f);
	V.Water = FMath::Max(V.Water - Dt * 100.f / T.WaterSeconds * (Ctx.bSwimming ? T.SwimThirstMultiplier : 1.f), 0.f);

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

	if (Damage > 0.f)
	{
		V.Health = FMath::Max(V.Health - Damage, 0.f);
	}
	else if (V.Food > T.RegenThreshold && V.Water > T.RegenThreshold && V.Health < 100.f)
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
	return Ctx;
}

void USHSurvivalComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	if (bDead || !GetOwner() || !GetOwner()->HasAuthority())
	{
		return;
	}

	FName Cause;
	StepVitals(Vitals, Tuning, DeltaTime, GatherContext(), Cause);
	OnVitalsChanged.Broadcast(Vitals);
	if (Vitals.Health <= 0.f)
	{
		Die(Cause);
	}
}

void USHSurvivalComponent::ApplyDamage(float Amount, FName Cause)
{
	if (bDead || Amount <= 0.f || !GetOwner() || !GetOwner()->HasAuthority())
	{
		return;
	}
	Vitals.Health = FMath::Max(Vitals.Health - Amount, 0.f);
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
	if (Item.Cures.Contains(CurePoison))
	{
		V.PoisonSeconds = 0.f;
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
