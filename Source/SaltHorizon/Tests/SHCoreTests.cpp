// Salt Horizon — unit tests for the core logic (no world needed).
// Run: Session Frontend > Automation > SaltHorizon, or
//   UnrealEditor-Cmd SaltHorizon.uproject -ExecCmds="Automation RunTests SaltHorizon; Quit" -unattended -nullrhi

#include "Misc/AutomationTest.h"
#include "Survival/SHSurvivalComponent.h"
#include "Inventory/SHInventoryComponent.h"
#include "Inventory/SHCraftingRules.h"
#include "World/SHBuoyancyComponent.h"
#include "Fauna/SHFishActor.h"
#include "Building/SHRaft.h"
#include "Building/SHBuildRules.h"
#include "World/SHDebrisActor.h"
#include "World/SHDebrisSpawner.h"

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

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHDebrisPickTest, "SaltHorizon.World.DebrisPick", SHTests::Flags)
bool FSHDebrisPickTest::RunTest(const FString& Parameters)
{
	const TArray<int32> W = { 1, 3, 0, 6 }; // total 10
	TestEqual(TEXT("roll 0 -> first"), ASHDebrisSpawner::PickWeighted(W, 0.f), 0);
	TestEqual(TEXT("roll 0.05 -> first"), ASHDebrisSpawner::PickWeighted(W, 0.05f), 0);
	TestEqual(TEXT("roll 0.2 -> second"), ASHDebrisSpawner::PickWeighted(W, 0.2f), 1);
	TestEqual(TEXT("zero weight skipped"), ASHDebrisSpawner::PickWeighted(W, 0.4f), 3);
	TestEqual(TEXT("roll 1 -> last"), ASHDebrisSpawner::PickWeighted(W, 1.f), 3);
	TestEqual(TEXT("no weights"), ASHDebrisSpawner::PickWeighted(TArray<int32>{ 0, 0 }, 0.5f), (int32)INDEX_NONE);

	TArray<FSHLootEntry> Loot;
	FSHLootEntry Wood;
	Wood.Item = TEXT("wood");
	Wood.Min = 1;
	Wood.Max = 3;
	FSHLootEntry Maybe;
	Maybe.Item = TEXT("rope");
	Maybe.Min = 0;
	Maybe.Max = 1;
	Loot.Add(Wood);
	Loot.Add(Maybe);
	FRandomStream Rng(1337);
	bool bSawNoRope = false;
	bool bSawRope = false;
	for (int32 i = 0; i < 200; ++i)
	{
		const TArray<FSHItemStack> Got = ASHDebrisActor::RollLoot(Loot, Rng);
		bool bWoodOk = false;
		bool bRope = false;
		for (const FSHItemStack& S : Got)
		{
			if (S.Item == Wood.Item)
			{
				bWoodOk = S.Count >= 1 && S.Count <= 3;
			}
			if (S.Item == Maybe.Item)
			{
				bRope = true;
				TestEqual(TEXT("rope count"), S.Count, 1);
			}
		}
		if (!bWoodOk)
		{
			AddError(TEXT("wood missing or out of 1..3"));
			break;
		}
		bSawRope |= bRope;
		bSawNoRope |= !bRope;
	}
	TestTrue(TEXT("0..1 entry sometimes drops"), bSawRope);
	TestTrue(TEXT("0..1 entry sometimes skipped"), bSawNoRope);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHRaftRulesTest, "SaltHorizon.Building.RaftRules", SHTests::Flags)
bool FSHRaftRulesTest::RunTest(const FString& Parameters)
{
	auto Info = [](FName P) -> FSHPieceInfo
	{
		FSHPieceInfo I;
		if (P == TEXT("foundation"))
		{
			I.Slot = ESHBuildSlot::Floor;
			I.bHull = true;
		}
		else if (P == TEXT("floor"))
		{
			I.Slot = ESHBuildSlot::Floor;
		}
		else if (P == TEXT("wall"))
		{
			I.Slot = ESHBuildSlot::Edge;
		}
		else if (P == TEXT("stairs"))
		{
			I.Slot = ESHBuildSlot::Object;
			I.bStairs = true;
		}
		else
		{
			I.Slot = ESHBuildSlot::Object;
		}
		return I;
	};
	auto Piece = [](const TCHAR* Name, int32 X, int32 Y, int32 Z, uint8 Side = 0)
	{
		FSHRaftPiece P;
		P.Piece = Name;
		P.Cell = FIntVector(X, Y, Z);
		P.Side = Side;
		return P;
	};

	TArray<FSHRaftPiece> Raft;
	TestTrue(TEXT("first foundation anywhere"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("foundation"), 0, 0, 0), Info));
	TestFalse(TEXT("plain floor not on water"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("floor"), 0, 0, 0), Info));
	Raft.Add(Piece(TEXT("foundation"), 0, 0, 0));
	TestFalse(TEXT("cell taken"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("foundation"), 0, 0, 0), Info));
	TestTrue(TEXT("next to it"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("foundation"), 1, 0, 0), Info));
	TestFalse(TEXT("diagonal is not joined"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("foundation"), 1, 1, 0), Info));
	TestFalse(TEXT("far away"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("foundation"), 3, 0, 0), Info));

	// Walls: +X side of (0,0) and the same edge seen as -X side of (1,0).
	TestTrue(TEXT("wall on the edge"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("wall"), 0, 0, 0, 0), Info));
	Raft.Add(Piece(TEXT("wall"), 0, 0, 0, 0));
	TestFalse(TEXT("same edge from the other cell"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("wall"), 1, 0, 0, 2), Info));
	TestFalse(TEXT("wall with no floor"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("wall"), 5, 5, 0, 1), Info));
	TestFalse(TEXT("invalid edge orientation is rejected"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("wall"), 0, 0, 0, 255), Info));

	// Upper floor on top of the wall; a second one next to it.
	TestFalse(TEXT("floating floor"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("floor"), 4, 4, 1), Info));
	TestTrue(TEXT("floor on a wall"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("floor"), 0, 0, 1), Info));
	Raft.Add(Piece(TEXT("floor"), 0, 0, 1));
	TestTrue(TEXT("floor next to a floor"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("floor"), 0, 1, 1), Info));
	Raft.Add(Piece(TEXT("floor"), 0, 1, 1));

	// Stairs connect a lower floor to the upper floor in their facing direction.
	TestTrue(TEXT("stairs connect the upper floor"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("stairs"), 0, 0, 0, 1), Info));
	TestFalse(TEXT("stairs need an upper floor in front"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("stairs"), 0, 0, 0, 0), Info));
	Raft.Add(Piece(TEXT("stairs"), 0, 0, 0, 1));
	TestFalse(TEXT("only one stair per edge"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("stairs"), 0, 0, 0, 1), Info));

	// Objects: need a floor, at most 4 per cell.
	TestFalse(TEXT("object on water"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("chest"), 2, 0, 0), Info));
	for (int32 i = 0; i < 4; ++i)
	{
		TestTrue(TEXT("object on the deck"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("chest"), 0, 0, 0), Info));
		Raft.Add(Piece(TEXT("chest"), 0, 0, 0));
	}
	TestFalse(TEXT("fifth object"), ASHRaft::CanPlaceRule(Raft, Piece(TEXT("chest"), 0, 0, 0), Info));

	// Grid helpers.
	FIntVector C(1, 0, 0);
	uint8 S = 2;
	ASHRaft::NormaliseEdge(C, S);
	TestTrue(TEXT("-X side normalised"), C == FIntVector(0, 0, 0) && S == 0);
	TestTrue(TEXT("cell at"), ASHRaft::CellAt(FVector(210.f, -390.f, 5.f)) == FIntVector(1, -2, 0));
	TestTrue(TEXT("level 1"), ASHRaft::CellAt(FVector(0.f, 0.f, 310.f)).Z == 1);
	TestEqual(TEXT("nearest side +Y"), (int32)ASHRaft::NearestSide(FVector(10.f, 90.f, 0.f), FIntVector(0, 0, 0)), 1);
	TestEqual(TEXT("nearest side -X"), (int32)ASHRaft::NearestSide(FVector(-95.f, 20.f, 0.f), FIntVector(0, 0, 0)), 2);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHBuildFlagsAndHealthTest, "SaltHorizon.Building.BuildFlagsAndHealth", SHTests::Flags)
bool FSHBuildFlagsAndHealthTest::RunTest(const FString& Parameters)
{
	TestTrue(TEXT("free piece can use a valid ground surface"), SHBuildRules::CanPlaceFreeWorld(true, false, true));
	TestFalse(TEXT("raft-only piece cannot use ground"), SHBuildRules::CanPlaceFreeWorld(true, true, true));
	TestFalse(TEXT("non-free piece cannot use ground"), SHBuildRules::CanPlaceFreeWorld(false, false, true));
	TestFalse(TEXT("free piece needs a valid surface"), SHBuildRules::CanPlaceFreeWorld(true, false, false));

	TestTrue(TEXT("damage subtracts health"), FMath::IsNearlyEqual(SHBuildRules::ApplyDamage(100.f, 25.f), 75.f));
	TestTrue(TEXT("damage cannot make health negative"), FMath::IsNearlyZero(SHBuildRules::ApplyDamage(20.f, 50.f)));
	TestTrue(TEXT("negative damage is ignored"), FMath::IsNearlyEqual(SHBuildRules::ApplyDamage(20.f, -10.f), 20.f));
	TestTrue(TEXT("initial health has a positive fallback"), FMath::IsNearlyEqual(SHBuildRules::InitialHealth(0.f), 1.f));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHBuoyancyWaveTiltTest, "SaltHorizon.World.BuoyancyWaveTilt", SHTests::Flags)
bool FSHBuoyancyWaveTiltTest::RunTest(const FString& Parameters)
{
	TArray<FSHPontoon> Samples;
	TArray<float> FlatHeights;
	const FVector Offsets[4] =
	{
		FVector(-100.f, -100.f, 0.f),
		FVector(-100.f, 100.f, 0.f),
		FVector(100.f, 100.f, 0.f),
		FVector(100.f, -100.f, 0.f)
	};
	for (const FVector& Offset : Offsets)
	{
		FSHPontoon Sample;
		Sample.Offset = Offset;
		Samples.Add(Sample);
		FlatHeights.Add(0.f);
	}
	const FRotator FlatTilt = USHBuoyancyComponent::CalculateWaveTilt(Samples, FlatHeights, 12.f);
	TestTrue(TEXT("flat water leaves the raft level"), FMath::IsNearlyZero(FlatTilt.Pitch) && FMath::IsNearlyZero(FlatTilt.Roll));

	TArray<float> SlopedHeights;
	for (const FSHPontoon& Sample : Samples)
	{
		SlopedHeights.Add(Sample.Offset.X * 0.1f + Sample.Offset.Y * 0.2f);
	}
	const FRotator Tilt = USHBuoyancyComponent::CalculateWaveTilt(Samples, SlopedHeights, 30.f);
	TestTrue(TEXT("wave slope produces pitch"), FMath::IsNearlyEqual(Tilt.Pitch, -FMath::RadiansToDegrees(FMath::Atan(0.1f)), 0.01f));
	TestTrue(TEXT("wave slope produces roll"), FMath::IsNearlyEqual(Tilt.Roll, FMath::RadiansToDegrees(FMath::Atan(0.2f)), 0.01f));
	const FRotator ClampedTilt = USHBuoyancyComponent::CalculateWaveTilt(Samples, SlopedHeights, 4.f);
	TestTrue(TEXT("wave tilt is clamped"), FMath::IsNearlyEqual(ClampedTilt.Pitch, -4.f, 0.01f) && FMath::IsNearlyEqual(ClampedTilt.Roll, 4.f, 0.01f));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHCraftingRulesTest, "SaltHorizon.Crafting.Rules", SHTests::Flags)
bool FSHCraftingRulesTest::RunTest(const FString& Parameters)
{
	TMap<FName, int32> BaseCost;
	BaseCost.Add(TEXT("wood"), 2);
	BaseCost.Add(TEXT("rope"), 1);
	TMap<FName, int32> ScaledCost;
	TestTrue(TEXT("valid batch cost scales"), SHCraftingRules::ScaleCost(BaseCost, 3, ScaledCost));
	TestEqual(TEXT("wood cost scales"), ScaledCost.FindRef(TEXT("wood")), 6);
	TestEqual(TEXT("rope cost scales"), ScaledCost.FindRef(TEXT("rope")), 3);
	TestFalse(TEXT("zero batch rejected"), SHCraftingRules::ScaleCost(BaseCost, 0, ScaledCost));
	TestFalse(TEXT("batch limit enforced"), SHCraftingRules::ScaleCost(BaseCost, SHCraftingRules::MaxBatchCount + 1, ScaledCost));

	TMap<FName, int32> BadCost;
	BadCost.Add(TEXT("wood"), -1);
	TestFalse(TEXT("negative ingredient rejected"), SHCraftingRules::ScaleCost(BadCost, 1, ScaledCost));
	BadCost.Reset();
	BadCost.Add(TEXT("wood"), MAX_int32);
	TestFalse(TEXT("cost overflow rejected"), SHCraftingRules::ScaleCost(BadCost, 2, ScaledCost));

	const TArray<FName> NeedsItems = { TEXT("scrap"), TEXT("stone"), TEXT("scrap"), NAME_None, TEXT("None") };
	const TMap<FName, int32> ResearchCost = SHCraftingRules::ResearchCost(NeedsItems);
	TestEqual(TEXT("duplicate research items counted"), ResearchCost.FindRef(TEXT("scrap")), 2);
	TestEqual(TEXT("each distinct research item costs one"), ResearchCost.FindRef(TEXT("stone")), 1);
	TestEqual(TEXT("empty research items ignored"), ResearchCost.Num(), 2);
	TestTrue(TEXT("None data sentinel recognized"), SHCraftingRules::IsUnsetName(TEXT("None")));

	const TArray<FName> KnownResearch = { TEXT("raft_sail"), TEXT("water_still"), TEXT("clay_pot") };
	const TArray<FName> SavedResearch = { TEXT("water_still"), TEXT("unknown_research"), TEXT("water_still"), NAME_None, TEXT("None"), TEXT("raft_sail") };
	const TArray<FName> SafeResearch = SHCraftingRules::NormalizeResearchNames(SavedResearch, KnownResearch);
	TestEqual(TEXT("unknown and repeated research is filtered"), SafeResearch.Num(), 2);
	TestEqual(TEXT("research order is retained"), SafeResearch.IsValidIndex(0) ? SafeResearch[0] : NAME_None, FName(TEXT("water_still")));
	TestEqual(TEXT("known research is retained"), SafeResearch.IsValidIndex(1) ? SafeResearch[1] : NAME_None, FName(TEXT("raft_sail")));
	TestTrue(TEXT("empty research list is safe"), SHCraftingRules::IsSafeResearchCount(0));
	TestTrue(TEXT("research count boundary is safe"), SHCraftingRules::IsSafeResearchCount(SHCraftingRules::MaxUnlockedResearchCount));
	TestFalse(TEXT("oversized research list is rejected"), SHCraftingRules::IsSafeResearchCount(SHCraftingRules::MaxUnlockedResearchCount + 1));

	TestTrue(TEXT("batch duration scales with count"), FMath::IsNearlyEqual(SHCraftingRules::CraftDuration(2.5f, 3), 7.5f));
	TestTrue(TEXT("zero duration remains schedulable"), FMath::IsNearlyEqual(SHCraftingRules::CraftDuration(0.f, 1), 0.05f));
	TestTrue(TEXT("invalid duration rejected"), FMath::IsNearlyZero(SHCraftingRules::CraftDuration(-1.f, 1)));
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS
