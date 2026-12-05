// Salt Horizon — pure tests for entering/leaving the water, wading, float height and climbing out.

#include "Misc/AutomationTest.h"
#include "Player/SHSwimRules.h"

#include <limits>

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHSwimRulesTest, "SaltHorizon.Player.SwimRules",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHSwimRulesTest::RunTest(const FString& Parameters)
{
	const float Capsule = 192.f;
	const float NaN = std::numeric_limits<float>::quiet_NaN();

	// Entering
	TestFalse(TEXT("dry feet never swim"), SHSwimRules::ShouldStartSwimming(500.f, -5.f, Capsule, 135.f, 0.75f));
	TestFalse(TEXT("knee-deep shallows: wade, do not swim"), SHSwimRules::ShouldStartSwimming(60.f, 60.f, Capsule, 135.f, 0.75f));
	TestFalse(TEXT("1.3 m with ground under feet: still wading"), SHSwimRules::ShouldStartSwimming(130.f, 130.f, Capsule, 135.f, 0.75f));
	TestTrue(TEXT("chest-deep water: swim"), SHSwimRules::ShouldStartSwimming(140.f, 140.f, Capsule, 135.f, 0.75f));
	TestTrue(TEXT("falling into deep water swims before touching bottom"), SHSwimRules::ShouldStartSwimming(600.f, 20.f, Capsule, 135.f, 0.75f));
	TestTrue(TEXT("open sea without floor in reach swims once legs are wet"), SHSwimRules::ShouldStartSwimming(-1.f, 80.f, Capsule, 135.f, 0.75f));
	TestFalse(TEXT("open sea: a toe in the water is not yet swimming"), SHSwimRules::ShouldStartSwimming(-1.f, 10.f, Capsule, 135.f, 0.75f));
	TestTrue(TEXT("sinking deep while the floor below is unknown-shallow still swims"), SHSwimRules::ShouldStartSwimming(130.f, 150.f, Capsule, 135.f, 0.75f));
	TestFalse(TEXT("NaN immersion is rejected"), SHSwimRules::ShouldStartSwimming(200.f, NaN, Capsule, 135.f, 0.75f));

	// Leaving
	TestTrue(TEXT("ground and shallow water: stand up"), SHSwimRules::ShouldStopSwimming(true, 100.f, 115.f));
	TestFalse(TEXT("hysteresis: 1.2 m keeps swimming"), SHSwimRules::ShouldStopSwimming(true, 120.f, 115.f));
	TestFalse(TEXT("no walkable floor keeps swimming"), SHSwimRules::ShouldStopSwimming(false, 50.f, 115.f));
	TestFalse(TEXT("unknown depth keeps swimming"), SHSwimRules::ShouldStopSwimming(true, -1.f, 115.f));

	// Wading
	TestEqual(TEXT("dry land: full speed"), SHSwimRules::WadeSpeedScale(-10.f, 35.f, 120.f, 0.55f), 1.f);
	TestEqual(TEXT("ankle-deep: full speed"), SHSwimRules::WadeSpeedScale(30.f, 35.f, 120.f, 0.55f), 1.f);
	TestTrue(TEXT("waist-deep: slower"), SHSwimRules::WadeSpeedScale(80.f, 35.f, 120.f, 0.55f) < 0.85f);
	TestTrue(TEXT("deepest wading clamps to the minimum"), FMath::IsNearlyEqual(SHSwimRules::WadeSpeedScale(300.f, 35.f, 120.f, 0.55f), 0.55f));

	// Floating
	TestTrue(TEXT("float keeps eyes above the wave"), FMath::IsNearlyEqual(SHSwimRules::FloatCenterZ(20.f, 64.f, 12.f) + 64.f, 32.f));

	// Climbing out
	TestTrue(TEXT("raft deck 40 cm above water is climbable"), SHSwimRules::CanClimbOut(40.f, 130.f, 1.f, 0.71f));
	TestFalse(TEXT("2 m rock is too high"), SHSwimRules::CanClimbOut(200.f, 130.f, 1.f, 0.71f));
	TestFalse(TEXT("steep face is not a ledge"), SHSwimRules::CanClimbOut(40.f, 130.f, 0.3f, 0.71f));
	const float V = SHSwimRules::ClimbLaunchSpeed(-150.f, 40.f, 25.f, -1470.f);
	TestTrue(TEXT("launch reaches the ledge plus clearance"), FMath::IsNearlyEqual(V * V / (2.f * 1470.f), 215.f, 0.5f));
	TestEqual(TEXT("no gravity: no launch"), SHSwimRules::ClimbLaunchSpeed(0.f, 100.f, 25.f, 0.f), 0.f);

	return true;
}

#endif
