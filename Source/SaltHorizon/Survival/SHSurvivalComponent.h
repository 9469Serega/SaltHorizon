// Salt Horizon — survival stats: health, food, water, air, energy.
// Server-authoritative; values replicate to every client (bars, other players' state).
// Rates follow the Godot version (player.gd _survival): food lasts 25 min, water 15 min,
// air 30 s under water.

#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "Items/SHItemTypes.h"
#include "SHSurvivalComponent.generated.h"


USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHVitals
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Vitals")
	float Health = 100.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Vitals")
	float Food = 100.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Vitals")
	float Water = 100.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Vitals")
	float Oxygen = 100.f;

	/** Rest: 100 rested .. 0 exhausted (no sprint). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Vitals")
	float Energy = 100.f;

	/** Seconds of poisoning left (raw or spoiled food, venom); hurts and blocks regeneration. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Vitals")
	float PoisonSeconds = 0.f;

	/** R1: body temperature, °C. 36–38 is fine; below 35 hypothermia, above 38.5 overheating. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Vitals")
	float BodyTemp = 37.f;

	/** R1: 0 dry .. 100 soaked (sea, rain); dries in the sun and by the fire. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Vitals")
	float Wetness = 0.f;

	/** R1: seconds of bleeding left (bites); hurts and blocks regeneration; a bandage stops it. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Vitals")
	float BleedSeconds = 0.f;

	bool IsCold() const { return BodyTemp < 35.5f; }
	bool IsHypothermic() const { return BodyTemp < 35.f; }
	bool IsOverheated() const { return BodyTemp > 38.5f; }
};

USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHSurvivalTuning
{
	GENERATED_BODY()

	/** Seconds for food to drop from 100 to 0. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float FoodSeconds = 1500.f;

	/** Seconds for water to drop from 100 to 0. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float WaterSeconds = 900.f;

	/** Thirst multiplier while swimming (salt water). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float SwimThirstMultiplier = 1.5f;

	/** Seconds of air with the head under water. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float AirSeconds = 30.f;

	/** Air refill per second at the surface. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float OxygenRefillPerSecond = 40.f;

	/** Seconds for energy to drop from 100 to 0 when idle; sprint and swim drain faster. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float EnergySeconds = 2400.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float SprintEnergyMultiplier = 6.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float SwimEnergyMultiplier = 2.f;

	/** Damage per second at 0 food / 0 water / 0 air. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float StarveDamagePerSecond = 0.8f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float ThirstDamagePerSecond = 1.2f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float DrownDamagePerSecond = 8.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float PoisonDamagePerSecond = 0.9f;

	/** Poisoning added when food with PoisonChance makes you sick. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float FoodPoisonSeconds = 20.f;

	/** Health regenerates when food and water are both above this. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float RegenThreshold = 60.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float RegenPerSecond = 0.4f;

	/** R1: seconds for the body temperature to cover ~63% of the way to its target. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float BodyTempSeconds = 120.f;

	/** R1: wetness lost per second at night in the shade; sun and fire dry faster. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float DryPerSecond = 0.35f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float HypothermiaDamagePerSecond = 0.25f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float HeatstrokeDamagePerSecond = 0.15f;

	/** Thirst multiplier while overheated. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float OverheatThirstMultiplier = 1.8f;

	/** Energy drain multiplier while hypothermic (shivering). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float ColdEnergyMultiplier = 2.5f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float BleedDamagePerSecond = 0.3f;

	/** Bleeding added by a bite (shark, barracuda, eel), capped at BleedMaxSeconds. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float BiteBleedSeconds = 45.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	float BleedMaxSeconds = 180.f;
};

/** What the character is doing this tick, as far as survival cares. */
USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHSurvivalContext
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadWrite, Category = "Survival")
	bool bSwimming = false;

	UPROPERTY(BlueprintReadWrite, Category = "Survival")
	bool bHeadUnderwater = false;

	UPROPERTY(BlueprintReadWrite, Category = "Survival")
	bool bSprinting = false;

	/** R1: false in unit tests that only check food/water/air: temperature and wetness stay put. */
	UPROPERTY(BlueprintReadWrite, Category = "Survival")
	bool bHasEnvironment = false;

	/** 0 night .. 1 high sun, already reduced to 0 in the shade. */
	UPROPERTY(BlueprintReadWrite, Category = "Survival")
	float Sun = 0.f;

	/** 0 day .. 1 deep night. */
	UPROPERTY(BlueprintReadWrite, Category = "Survival")
	float Night = 0.f;

	/** 0..1 rain falling on the survivor (0 under a roof). */
	UPROPERTY(BlueprintReadWrite, Category = "Survival")
	float Rain = 0.f;

	UPROPERTY(BlueprintReadWrite, Category = "Survival")
	bool bNearFire = false;
};

DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FSHOnVitalsChanged, const FSHVitals&, Vitals);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FSHOnDied, FName, Cause);
DECLARE_DYNAMIC_MULTICAST_DELEGATE(FSHOnRevived);

UCLASS(ClassGroup = (SaltHorizon), meta = (BlueprintSpawnableComponent))
class SALTHORIZON_API USHSurvivalComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	USHSurvivalComponent();

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Survival")
	FSHSurvivalTuning Tuning;

	UPROPERTY(BlueprintAssignable, Category = "Survival")
	FSHOnVitalsChanged OnVitalsChanged;

	/** Fires on the server and on every client. */
	UPROPERTY(BlueprintAssignable, Category = "Survival")
	FSHOnDied OnDied;

	/** Fires on the server and on every client. */
	UPROPERTY(BlueprintAssignable, Category = "Survival")
	FSHOnRevived OnRevived;

	UFUNCTION(BlueprintPure, Category = "Survival")
	FSHVitals GetVitals() const { return Vitals; }

	UFUNCTION(BlueprintPure, Category = "Survival")
	bool IsDead() const { return bDead; }

	UFUNCTION(BlueprintPure, Category = "Survival")
	FName GetDeathCause() const { return DeathCause; }

	/** Server: lose health. Cause names the source for the death screen (Starvation, Thirst, Drowned, Shark...). */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Survival")
	void ApplyDamage(float Amount, FName Cause);

	/** Server: eat or drink an item row (food, water, health, energy; negative health poisons). */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Survival")
	void ApplyConsumable(const FSHItemRow& Item);

	/** Server: back to life (respawn rules of the Godot version: 60 health, at least 40 food and water). */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Survival")
	void Revive();

	/** Server: overwrite all values (loading a save). */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Survival")
	void SetVitals(const FSHVitals& NewVitals);

	/**
	 * One simulation step, no side effects outside the arguments (unit-tested).
	 * Returns damage dealt to health this step; OutCause names the worst source.
	 */
	static float StepVitals(FSHVitals& V, const FSHSurvivalTuning& T, float DeltaSeconds, const FSHSurvivalContext& Context, FName& OutCause);

	/**
	 * Eat or drink: food, water, energy, health, cures, food poisoning (PoisonRoll in 0..1 against PoisonChance).
	 * Returns the instant damage (negative Health) that the caller applies; unit-tested.
	 */
	static float ApplyConsumableToVitals(FSHVitals& V, const FSHItemRow& Item, const FSHSurvivalTuning& T, float PoisonRoll);

	static const FName CauseStarvation;
	static const FName CauseThirst;
	static const FName CauseDrowned;
	static const FName CausePoison;
	static const FName CauseBarracuda;
	static const FName CauseShark;
	static const FName CauseCrab;
	static const FName CauseOctopus;
	static const FName CauseHypothermia;
	static const FName CauseHeatstroke;
	static const FName CauseBleeding;

	/** R1: the body temperature the conditions push towards; unit-tested. */
	static float TargetBodyTemp(const FSHVitals& V, const FSHSurvivalContext& Context);

	/** Server: a bite opens a wound (adds bleeding). */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Survival")
	void AddBleeding(float Seconds);

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

protected:
	/** Reads swimming / underwater / sprint from the owner (USHCharacterMovementComponent). */
	FSHSurvivalContext GatherContext() const;

	void Die(FName Cause);

	/** Environment part of the context, probed once a second (traces and actor scans). */
	FSHSurvivalContext CachedEnvironment;
	float EnvironmentAge = 10.f;

	UFUNCTION()
	void OnRep_Vitals();

	UFUNCTION()
	void OnRep_Dead();

	UPROPERTY(ReplicatedUsing = OnRep_Vitals, VisibleInstanceOnly, Category = "Survival")
	FSHVitals Vitals;

	UPROPERTY(ReplicatedUsing = OnRep_Dead, VisibleInstanceOnly, Category = "Survival")
	bool bDead = false;

	UPROPERTY(Replicated, VisibleInstanceOnly, Category = "Survival")
	FName DeathCause;
};
