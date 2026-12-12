// Salt Horizon — R3 tests: what the working stations produce, and when.

#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "Building/SHStationRules.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHStationRulesTest, "SaltHorizon.Build.StationRules",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHStationRulesTest::RunTest(const FString& Parameters)
{
	namespace R = SHStationRules;
	FSHStationRule Rule;
	TestFalse(TEXT("a wall is not a station"), R::Find(FName(TEXT("wall")), Rule));
	TestTrue(TEXT("the fish trap is a station"), R::Find(R::FishTrap, Rule));
	TestEqual(TEXT("the fish trap gives raw fish"), Rule.Output, FName(TEXT("raw_fish")));

	// Production: one unit per SecondsPerUnit at rate 1, capped at MaxStored, nothing at rate 0.
	float Progress = 0.f;
	int32 Stored = R::Produce(Rule, 0, Progress, Rule.SecondsPerUnit - 1.f, 1.f);
	TestEqual(TEXT("not yet a fish"), Stored, 0);
	Stored = R::Produce(Rule, Stored, Progress, 2.f, 1.f);
	TestEqual(TEXT("one fish"), Stored, 1);
	Stored = R::Produce(Rule, Stored, Progress, 100000.f, 1.f);
	TestEqual(TEXT("the trap fills up and stops"), Stored, Rule.MaxStored);
	TestEqual(TEXT("a full trap keeps no progress"), Progress, 0.f);
	Progress = 0.f;
	TestEqual(TEXT("rate 0 makes nothing"), R::Produce(Rule, 0, Progress, 100000.f, 0.f), 0);

	// Surroundings.
	TestEqual(TEXT("no rain, no water"), R::RateFor(R::RainCatcher, 0.f, 1.f, 0.f), 0.f);
	TestTrue(TEXT("a storm fills the catcher fast"), R::RateFor(R::RainCatcher, 1.f, 0.2f, 0.f) > 1.f);
	TestEqual(TEXT("a fish trap on the sand catches nothing"), R::RateFor(R::FishTrap, 0.f, 1.f, -30.f), 0.f);
	TestEqual(TEXT("a fish trap in the water works"), R::RateFor(R::FishTrap, 0.f, 1.f, 120.f), 1.f);
	TestEqual(TEXT("a crab trap works on the water line"), R::RateFor(R::CrabTrap, 0.f, 1.f, 10.f), 1.f);
	TestEqual(TEXT("a crab trap in deep water does not"), R::RateFor(R::CrabTrap, 0.f, 1.f, 300.f), 0.f);
	TestEqual(TEXT("salt does not dry at night"), R::RateFor(R::SaltPan, 0.f, 0.1f, 0.f), 0.f);
	TestEqual(TEXT("salt does not dry in the rain"), R::RateFor(R::SaltPan, 0.5f, 1.f, 0.f), 0.f);
	TestTrue(TEXT("salt dries in the sun"), R::RateFor(R::SaltPan, 0.f, 1.f, 0.f) > 0.f);

	// The rain catcher: 4 portions in about 3 minutes of heavy rain.
	TestTrue(TEXT("rain catcher found"), R::Find(R::RainCatcher, Rule));
	Progress = 0.f;
	Stored = R::Produce(Rule, 0, Progress, 180.f, R::RateFor(R::RainCatcher, 0.75f, 0.2f, 0.f));
	TestEqual(TEXT("a storm fills the catcher in 3 minutes"), Stored, Rule.MaxStored);
	return true;
}

#endif
