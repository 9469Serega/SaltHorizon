// Salt Horizon — R4 tests: what draws a shark, how long it circles, when it flees.

#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "Fauna/SHSharkRules.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHSharkRulesTest, "SaltHorizon.Fauna.SharkRules",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHSharkRulesTest::RunTest(const FString& Parameters)
{
	namespace R = SHSharkRules;
	const float Calm = R::SenseRadius(2000.f, false, 0.f, false);
	TestEqual(TEXT("a calm swimmer is sensed at the base radius"), Calm, 2000.f);
	TestTrue(TEXT("blood carries further"), R::SenseRadius(2000.f, true, 0.f, false) > Calm * 1.5f);
	TestTrue(TEXT("splashing carries further"), R::SenseRadius(2000.f, false, 0.f, true) > Calm);
	TestTrue(TEXT("a storm stirs sharks up"), R::SenseRadius(2000.f, false, 1.f, false) > Calm);

	TestTrue(TEXT("a shark circles a calm swimmer for a while"), R::CircleSeconds(false, false) >= 8.f);
	TestTrue(TEXT("blood shortens the circling"), R::CircleSeconds(true, false) < R::CircleSeconds(false, false));
	TestEqual(TEXT("a struck shark bites at once"), R::CircleSeconds(false, true), 0.f);

	const FVector Target(0.f, 0.f, -200.f);
	const FVector Shark(1000.f, 0.f, -300.f);
	const FVector Orbit = R::OrbitPoint(Shark, Target, R::CircleRadius, 1.f);
	TestTrue(TEXT("the orbit point is on the circle"), FMath::IsNearlyEqual(FVector::Dist2D(Orbit, Target), R::CircleRadius, 1.f));
	TestTrue(TEXT("the orbit point is ahead (counter-clockwise for +1)"), Orbit.Y > 0.f);
	TestTrue(TEXT("the other direction goes the other way"), R::OrbitPoint(Shark, Target, R::CircleRadius, -1.f).Y < 0.f);
	TestTrue(TEXT("the shark stays a little below the swimmer"), Orbit.Z < Target.Z);

	TestFalse(TEXT("a scratch does not scare a shark"), R::ShouldFlee(20.f, 260.f, 300.f));
	TestTrue(TEXT("a heavy blow does"), R::ShouldFlee(70.f, 200.f, 300.f));
	TestTrue(TEXT("a badly hurt shark flees"), R::ShouldFlee(20.f, 90.f, 300.f));
	TestFalse(TEXT("a dead shark does not flee"), R::ShouldFlee(100.f, 0.f, 300.f));
	return true;
}

#endif
