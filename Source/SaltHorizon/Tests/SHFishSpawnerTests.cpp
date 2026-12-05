// Salt Horizon — pure tests for reef fish school limits and placement.

#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "Fauna/SHFishSpawnerRules.h"
#include <limits>

IMPLEMENT_SIMPLE_AUTOMATION_TEST(
	FSHFishSpawnerRulesTest,
	"SaltHorizon.Fauna.FishSpawnerRules",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHFishSpawnerRulesTest::RunTest(const FString& Parameters)
{
	static_cast<void>(Parameters);

	TestTrue(TEXT("normal reef school settings are safe"),
		FSHFishSpawnerRules::IsSafeSettings(18, 3, 1500.f, 60.f, 400.f, 2.f));
	TestFalse(TEXT("reversed depth range is rejected"),
		FSHFishSpawnerRules::IsSafeSettings(18, 3, 1500.f, 400.f, 60.f, 2.f));
	TestFalse(TEXT("population above the cap is rejected"),
		FSHFishSpawnerRules::IsSafeSettings(FSHFishSpawnerRules::MaxPopulation + 1, 3, 1500.f, 60.f, 400.f, 2.f));
	TestFalse(TEXT("non-finite radius is rejected"),
		FSHFishSpawnerRules::IsSafeSettings(18, 3, std::numeric_limits<float>::quiet_NaN(), 60.f, 400.f, 2.f));

	TestEqual(TEXT("spawn budget limits each refill"), FSHFishSpawnerRules::GetSpawnCount(2, 18, 3), 3);
	TestEqual(TEXT("population never exceeds its target"), FSHFishSpawnerRules::GetSpawnCount(18, 18, 3), 0);
	TestEqual(TEXT("excess population creates no fish"), FSHFishSpawnerRules::GetSpawnCount(20, 18, 3), 0);
	TestEqual(TEXT("negative desired population creates no fish"), FSHFishSpawnerRules::GetSpawnCount(0, -1, 3), 0);
	TestEqual(TEXT("spawn budget is hard capped"),
		FSHFishSpawnerRules::GetSpawnCount(0, 18, FSHFishSpawnerRules::MaxSpawnPerCheck + 2),
		FSHFishSpawnerRules::MaxSpawnPerCheck);

	const FVector SpawnLocation = FSHFishSpawnerRules::MakeSpawnLocation(
		FVector(100.f, 200.f, 300.f), FVector2D(25.f, -40.f), 500.f, 125.f);
	TestTrue(TEXT("spawn offset stays around the school marker"),
		FMath::IsNearlyEqual(SpawnLocation.X, 125.0) && FMath::IsNearlyEqual(SpawnLocation.Y, 160.0));
	TestTrue(TEXT("spawn depth is measured below the sea surface"), FMath::IsNearlyEqual(SpawnLocation.Z, 375.0));
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS
