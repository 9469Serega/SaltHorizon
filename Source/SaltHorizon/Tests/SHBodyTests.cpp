// Salt Horizon — R1 tests: body temperature, wetness, bleeding, food spoilage, tool repair cost.

#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "Inventory/SHCraftingComponent.h"
#include "Inventory/SHInventoryComponent.h"
#include "Survival/SHSurvivalComponent.h"
#include "UI/SHHUDWidget.h"
#include "World/SHEnvironmentSubsystem.h"

namespace SHBodyTestsLocal
{
	float Simulate(FSHVitals& V, const FSHSurvivalContext& Ctx, float Seconds)
	{
		FSHSurvivalTuning T;
		FName Cause;
		float Damage = 0.f;
		for (float Time = 0.f; Time < Seconds; Time += 0.5f)
		{
			Damage += USHSurvivalComponent::StepVitals(V, T, 0.5f, Ctx, Cause);
		}
		return Damage;
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHBodyTemperatureTest, "SaltHorizon.Survival.BodyTemperature",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHBodyTemperatureTest::RunTest(const FString& Parameters)
{
	using namespace SHBodyTestsLocal;
	FSHSurvivalContext NightWet;
	NightWet.bHasEnvironment = true;
	NightWet.Night = 1.f;
	NightWet.Rain = 1.f;
	FSHVitals V;
	Simulate(V, NightWet, 900.f);
	TestTrue(TEXT("wet in the rain at night gets hypothermic"), V.IsHypothermic());
	TestTrue(TEXT("rain soaks"), V.Wetness > 90.f);
	TestTrue(TEXT("hypothermia blocks regeneration and hurts"), V.Health < 100.f);

	FSHSurvivalContext Fire = NightWet;
	Fire.Rain = 0.f;
	Fire.bNearFire = true;
	Simulate(V, Fire, 900.f);
	TestTrue(TEXT("the fire dries"), V.Wetness < 5.f);
	TestFalse(TEXT("the fire warms back up"), V.IsCold());

	FSHSurvivalContext Noon;
	Noon.bHasEnvironment = true;
	Noon.Sun = 1.f;
	FSHVitals Hot;
	Simulate(Hot, Noon, 900.f);
	TestTrue(TEXT("dry in the noon sun overheats"), Hot.IsOverheated());
	Hot.Water = 100.f;
	Simulate(Hot, Noon, 60.f);
	TestTrue(TEXT("overheating makes you thirsty"), 100.f - Hot.Water > 60.f * 100.f / 900.f * 1.5f);

	FSHSurvivalContext Swim = Noon;
	Swim.bSwimming = true;
	Simulate(Hot, Swim, 600.f);
	TestFalse(TEXT("a swim cools down"), Hot.IsOverheated());
	TestEqual(TEXT("swimming soaks"), Hot.Wetness, 100.f);

	FSHSurvivalContext Plain; // no environment: unit tests of food/water stay as before
	FSHVitals Neutral;
	Simulate(Neutral, Plain, 600.f);
	TestEqual(TEXT("no environment keeps 37°"), Neutral.BodyTemp, 37.f);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHBleedingTest, "SaltHorizon.Survival.Bleeding",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHBleedingTest::RunTest(const FString& Parameters)
{
	using namespace SHBodyTestsLocal;
	FSHVitals V;
	V.BleedSeconds = 30.f;
	FSHSurvivalContext Ctx;
	const float Damage = Simulate(V, Ctx, 10.f);
	TestTrue(TEXT("bleeding hurts"), Damage > 2.f);
	FSHItemRow Bandage;
	Bandage.Cures.Add(TEXT("bleeding"));
	FSHSurvivalTuning T;
	USHSurvivalComponent::ApplyConsumableToVitals(V, Bandage, T, 1.f);
	TestEqual(TEXT("a bandage stops bleeding"), V.BleedSeconds, 0.f);

	FSHVitals Status;
	TestTrue(TEXT("healthy body: no status"), USHHUDWidget::BodyStatusText(Status).IsEmpty());
	Status.BodyTemp = 34.8f;
	Status.Wetness = 80.f;
	Status.BleedSeconds = 5.f;
	const FString Text = USHHUDWidget::BodyStatusText(Status).ToString();
	TestTrue(TEXT("status names hypothermia"), Text.Contains(TEXT("Переохлаждение")));
	TestTrue(TEXT("status names wetness"), Text.Contains(TEXT("Мокрый 80%")));
	TestTrue(TEXT("status names bleeding"), Text.Contains(TEXT("Кровотечение")));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHSpoilageTest, "SaltHorizon.Inventory.SpoilageAndRepair",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHSpoilageTest::RunTest(const FString& Parameters)
{
	const FName Fish(TEXT("raw_fish"));
	const FName Dried(TEXT("dried_fish"));
	const FName Spoiled(TEXT("spoiled_food"));
	auto Life = [&](FName Item) { return Item == Fish ? 100.f : (Item == Dried ? 600.f : 0.f); };
	auto Max = [](FName) { return 10; };

	TArray<FSHItemStack> Slots;
	Slots.SetNum(4);
	USHInventoryComponent::AddToSlots(Slots, Fish, 2, Max);
	USHInventoryComponent::AddToSlots(Slots, Dried, 1, Max);
	USHInventoryComponent::AgeSlots(Slots, 50.f, Life, Spoiled);
	TestEqual(TEXT("raw fish half fresh"), Slots[0].Freshness, 0.5f);
	USHInventoryComponent::AddToSlots(Slots, Fish, 2, Max);
	TestEqual(TEXT("fresh fish averages in"), Slots[0].Freshness, 0.75f);
	const int32 SpoiledStacks = USHInventoryComponent::AgeSlots(Slots, 100.f, Life, Spoiled);
	TestEqual(TEXT("one stack spoiled"), SpoiledStacks, 1);
	TestEqual(TEXT("raw fish became spoiled food"), Slots[0].Item, Spoiled);
	TestEqual(TEXT("count kept"), Slots[0].Count, 4);
	TestEqual(TEXT("dried fish keeps far longer"), Slots[1].Item, Dried);

	TArray<FSHItemStack> Tools;
	Tools.SetNum(2);
	USHInventoryComponent::AddToSlots(Tools, TEXT("axe"), 1, [](FName) { return 1; }, 1.f, 0.f);
	TestTrue(TEXT("a picked-up broken tool stays broken"), Tools[0].IsBroken());

	TMap<FName, int32> Cost;
	Cost.Add(TEXT("stick"), 3);
	Cost.Add(TEXT("stone"), 2);
	Cost.Add(TEXT("rope"), 1);
	const TMap<FName, int32> Half = USHCraftingComponent::HalfCost(Cost);
	TestEqual(TEXT("half of 3 rounds up"), Half.FindRef(TEXT("stick")), 2);
	TestEqual(TEXT("half of 2"), Half.FindRef(TEXT("stone")), 1);
	TestEqual(TEXT("at least one"), Half.FindRef(TEXT("rope")), 1);

	TestEqual(TEXT("sun overhead is full day"), USHEnvironmentSubsystem::DaylightFromSunDirection(FVector(0.f, 0.f, -1.f)), 1.f);
	TestEqual(TEXT("sun below the horizon is night"), USHEnvironmentSubsystem::DaylightFromSunDirection(FVector(0.3f, 0.f, 0.5f)), 0.f);
	TestTrue(TEXT("nights are cooler"), USHEnvironmentSubsystem::AirTemperatureRule(0.f, 0.f) < USHEnvironmentSubsystem::AirTemperatureRule(1.f, 0.f));
	return true;
}

#endif
