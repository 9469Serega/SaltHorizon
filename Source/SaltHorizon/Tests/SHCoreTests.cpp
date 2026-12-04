// Salt Horizon — unit tests for the core logic (no world needed).
// Run: Session Frontend > Automation > SaltHorizon, or
//   UnrealEditor-Cmd SaltHorizon.uproject -ExecCmds="Automation RunTests SaltHorizon; Quit" -unattended -nullrhi

#include "Misc/AutomationTest.h"
#include "Survival/SHSurvivalComponent.h"
#include "Inventory/SHInventoryComponent.h"
#include "World/SHBuoyancyComponent.h"
#include "Fauna/SHFishActor.h"

#if WITH_DEV_AUTOMATION_TESTS

namespace SHTests
{
	constexpr EAutomationTestFlags Flags = EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter;

	/** Runs StepVitals for Seconds in 0.1 s steps; returns total damage. */
	float Simulate(FSHVitals& V, const FSHSurvivalTuning& T, float Seconds, const FSHSurvivalContext& Ctx, FName& LastCause)
	{
		float Damage = 0.f;
		const int32 Steps = FMath::RoundToInt(Seconds / 0.1f);
		for (int32 i = 0; i < Steps; ++i)
		{
			FName Cause;
			Damage += USHSurvivalComponent::StepVitals(V, T, 0.1f, Ctx, Cause);
			if (!Cause.IsNone())
			{
				LastCause = Cause;
			}
		}
		return Damage;
	}

	const auto MaxStack5 = [](FName) { return 5; };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHSurvivalDrainTest, "SaltHorizon.Survival.Drain", SHTests::Flags)
bool FSHSurvivalDrainTest::RunTest(const FString& Parameters)
{
	FSHSurvivalTuning T;
	FSHVitals V;
	FName Cause;
	SHTests::Simulate(V, T, 150.f, FSHSurvivalContext(), Cause);
	TestNearlyEqual(TEXT("food after 150 s"), V.Food, 90.f, 0.05f);
	TestNearlyEqual(TEXT("water after 150 s"), V.Water, 100.f - 150.f * 100.f / 900.f, 0.05f);
	TestNearlyEqual(TEXT("health untouched"), V.Health, 100.f, 0.001f);
	TestNearlyEqual(TEXT("oxygen full on land"), V.Oxygen, 100.f, 0.001f);

	FSHVitals Swim;
	FSHSurvivalContext SwimCtx;
	SwimCtx.bSwimming = true;
	SHTests::Simulate(Swim, T, 150.f, SwimCtx, Cause);
	TestTrue(TEXT("swimming makes you thirstier"), Swim.Water < V.Water);
	TestTrue(TEXT("swimming tires more"), Swim.Energy < V.Energy);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHSurvivalDrownTest, "SaltHorizon.Survival.Drown", SHTests::Flags)
bool FSHSurvivalDrownTest::RunTest(const FString& Parameters)
{
	FSHSurvivalTuning T;
	FSHVitals V;
	FSHSurvivalContext Under;
	Under.bSwimming = true;
	Under.bHeadUnderwater = true;
	FName Cause;

	float Damage = SHTests::Simulate(V, T, 29.f, Under, Cause);
	TestTrue(TEXT("air left after 29 s"), V.Oxygen > 0.f);
	TestEqual(TEXT("no damage while air lasts"), Damage, 0.f);

	Damage = SHTests::Simulate(V, T, 5.f, Under, Cause);
	TestNearlyEqual(TEXT("air gone"), V.Oxygen, 0.f, 0.001f);
	TestTrue(TEXT("drowning hurts"), Damage > 20.f);
	TestTrue(TEXT("cause"), Cause == USHSurvivalComponent::CauseDrowned);

	SHTests::Simulate(V, T, 3.f, FSHSurvivalContext(), Cause);
	TestNearlyEqual(TEXT("air back after 3 s at the surface"), V.Oxygen, 100.f, 0.001f);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHSurvivalStarveRegenTest, "SaltHorizon.Survival.StarveAndRegen", SHTests::Flags)
bool FSHSurvivalStarveRegenTest::RunTest(const FString& Parameters)
{
	FSHSurvivalTuning T;
	FName Cause;

	FSHVitals Starving;
	Starving.Food = 0.f;
	const float Damage = SHTests::Simulate(Starving, T, 10.f, FSHSurvivalContext(), Cause);
	TestNearlyEqual(TEXT("starving 10 s"), Damage, 8.f, 0.05f);
	TestTrue(TEXT("cause"), Cause == USHSurvivalComponent::CauseStarvation);

	FSHVitals Fed;
	Fed.Health = 50.f;
	SHTests::Simulate(Fed, T, 10.f, FSHSurvivalContext(), Cause);
	TestNearlyEqual(TEXT("regen 0.4/s when fed"), Fed.Health, 54.f, 0.05f);

	FSHVitals Hungry;
	Hungry.Health = 50.f;
	Hungry.Food = 50.f;
	SHTests::Simulate(Hungry, T, 10.f, FSHSurvivalContext(), Cause);
	TestNearlyEqual(TEXT("no regen when hungry"), Hungry.Health, 50.f, 0.001f);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHInventoryAddRemoveTest, "SaltHorizon.Inventory.AddRemove", SHTests::Flags)
bool FSHInventoryAddRemoveTest::RunTest(const FString& Parameters)
{
	const FName Rock(TEXT("rock"));
	const FName Stick(TEXT("stick"));
	TArray<FSHItemStack> Slots;
	Slots.SetNum(3);

	TestEqual(TEXT("7 rocks fit"), USHInventoryComponent::AddToSlots(Slots, Rock, 7, SHTests::MaxStack5), 0);
	TestEqual(TEXT("slot 0 full"), Slots[0].Count, 5);
	TestEqual(TEXT("slot 1 rest"), Slots[1].Count, 2);

	TestEqual(TEXT("stick into the last slot"), USHInventoryComponent::AddToSlots(Slots, Stick, 1, SHTests::MaxStack5), 0);
	TestEqual(TEXT("4 more rocks: 3 fit, 1 left"), USHInventoryComponent::AddToSlots(Slots, Rock, 4, SHTests::MaxStack5), 1);
	TestEqual(TEXT("count rocks"), USHInventoryComponent::CountInSlots(Slots, Rock), 10);

	TestEqual(TEXT("remove 6"), USHInventoryComponent::RemoveFromSlots(Slots, Rock, 6), 6);
	TestEqual(TEXT("4 left"), USHInventoryComponent::CountInSlots(Slots, Rock), 4);
	TestEqual(TEXT("remove more than there is"), USHInventoryComponent::RemoveFromSlots(Slots, Rock, 9), 4);
	TestTrue(TEXT("slot emptied"), Slots[0].IsEmpty() && Slots[1].IsEmpty());
	TestEqual(TEXT("stick untouched"), USHInventoryComponent::CountInSlots(Slots, Stick), 1);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHInventoryMoveTest, "SaltHorizon.Inventory.Move", SHTests::Flags)
bool FSHInventoryMoveTest::RunTest(const FString& Parameters)
{
	const FName Rock(TEXT("rock"));
	const FName Stick(TEXT("stick"));
	TArray<FSHItemStack> Slots;
	Slots.SetNum(4);
	Slots[0] = FSHItemStack(Rock, 4);
	Slots[1] = FSHItemStack(Rock, 3);
	Slots[2] = FSHItemStack(Stick, 2);

	TestTrue(TEXT("merge"), USHInventoryComponent::MoveInSlots(Slots, 1, 0, SHTests::MaxStack5));
	TestEqual(TEXT("merged to max"), Slots[0].Count, 5);
	TestEqual(TEXT("rest stays"), Slots[1].Count, 2);

	TestFalse(TEXT("full stack takes no more"), USHInventoryComponent::MoveInSlots(Slots, 1, 0, SHTests::MaxStack5));

	TestTrue(TEXT("swap"), USHInventoryComponent::MoveInSlots(Slots, 2, 0, SHTests::MaxStack5));
	TestTrue(TEXT("stick now first"), Slots[0] == FSHItemStack(Stick, 2));
	TestTrue(TEXT("rocks moved"), Slots[2] == FSHItemStack(Rock, 5));

	TestTrue(TEXT("move to empty"), USHInventoryComponent::MoveInSlots(Slots, 0, 3, SHTests::MaxStack5));
	TestTrue(TEXT("source empty"), Slots[0].IsEmpty());
	TestFalse(TEXT("moving an empty slot does nothing"), USHInventoryComponent::MoveInSlots(Slots, 0, 1, SHTests::MaxStack5));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHSurvivalConsumeTest, "SaltHorizon.Survival.Consume", SHTests::Flags)
bool FSHSurvivalConsumeTest::RunTest(const FString& Parameters)
{
	FSHSurvivalTuning T;

	FSHItemRow CoconutOpen;
	CoconutOpen.Food = 6.f;
	CoconutOpen.Water = 22.f;
	FSHVitals V;
	V.Food = 50.f;
	V.Water = 90.f;
	TestEqual(TEXT("no damage from coconut"), USHSurvivalComponent::ApplyConsumableToVitals(V, CoconutOpen, T, 0.5f), 0.f);
	TestNearlyEqual(TEXT("food +6"), V.Food, 56.f, 0.001f);
	TestNearlyEqual(TEXT("water capped at 100"), V.Water, 100.f, 0.001f);

	FSHItemRow RawFish;
	RawFish.Food = 6.f;
	RawFish.Health = -4.f;
	FSHVitals Fish;
	TestNearlyEqual(TEXT("raw fish hurts 4"), USHSurvivalComponent::ApplyConsumableToVitals(Fish, RawFish, T, 0.5f), 4.f, 0.001f);

	FSHItemRow Spoiled;
	Spoiled.PoisonChance = 0.65f;
	FSHVitals Lucky;
	USHSurvivalComponent::ApplyConsumableToVitals(Lucky, Spoiled, T, 0.9f);
	TestNearlyEqual(TEXT("roll above chance: not poisoned"), Lucky.PoisonSeconds, 0.f, 0.001f);
	FSHVitals Sick;
	USHSurvivalComponent::ApplyConsumableToVitals(Sick, Spoiled, T, 0.1f);
	TestNearlyEqual(TEXT("roll below chance: poisoned"), Sick.PoisonSeconds, T.FoodPoisonSeconds, 0.001f);

	FName Cause;
	const float Damage = SHTests::Simulate(Sick, T, 5.f, FSHSurvivalContext(), Cause);
	TestNearlyEqual(TEXT("poison 0.9/s"), Damage, 4.5f, 0.05f);
	TestTrue(TEXT("cause poison"), Cause == USHSurvivalComponent::CausePoison);

	FSHItemRow Tea;
	Tea.Water = 30.f;
	Tea.Cures.Add(TEXT("poison"));
	USHSurvivalComponent::ApplyConsumableToVitals(Sick, Tea, T, 0.5f);
	TestNearlyEqual(TEXT("herbal tea cures"), Sick.PoisonSeconds, 0.f, 0.001f);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHBuoyancyFractionTest, "SaltHorizon.World.BuoyancyFraction", SHTests::Flags)
bool FSHBuoyancyFractionTest::RunTest(const FString& Parameters)
{
	TestNearlyEqual(TEXT("above water"), USHBuoyancyComponent::SubmergedFraction(-20.f, 10.f), 0.f, 0.001f);
	TestNearlyEqual(TEXT("half under"), USHBuoyancyComponent::SubmergedFraction(0.f, 10.f), 0.5f, 0.001f);
	TestNearlyEqual(TEXT("deep under"), USHBuoyancyComponent::SubmergedFraction(30.f, 10.f), 1.f, 0.001f);
	TestNearlyEqual(TEXT("quarter"), USHBuoyancyComponent::SubmergedFraction(-5.f, 10.f), 0.25f, 0.001f);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHFishSteerTest, "SaltHorizon.Fauna.FishSteer", SHTests::Flags)
bool FSHFishSteerTest::RunTest(const FString& Parameters)
{
	// Heading +X, target straight +Y: a 1.5 rad/s turn over 0.1 s turns 0.15 rad, speed kept.
	const FVector V = ASHFishActor::SteerToward(FVector(100, 0, 0), FVector::ZeroVector, FVector(0, 1000, 0), 70.f, 1.5f, 0.1f);
	TestNearlyEqual(TEXT("speed"), (float)V.Size(), 70.f, 0.01f);
	TestNearlyEqual(TEXT("turned 0.15 rad"), (float)FMath::Atan2(V.Y, V.X), 0.15f, 0.001f);
	// Fast turn reaches the target direction exactly.
	const FVector W = ASHFishActor::SteerToward(FVector(100, 0, 0), FVector::ZeroVector, FVector(0, 1000, 0), 70.f, 100.f, 0.1f);
	TestNearlyEqual(TEXT("faces target"), (float)W.GetSafeNormal().Y, 1.f, 0.001f);
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS
