// Salt Horizon — pure tests for free-standing buildable save validation.

#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "Save/SHBuildableSaveRules.h"
#include <limits>

IMPLEMENT_SIMPLE_AUTOMATION_TEST(
	FSHBuildableSaveRulesTest,
	"SaltHorizon.Save.BuildableRules",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHBuildableSaveRulesTest::RunTest(const FString& Parameters)
{
	static_cast<void>(Parameters);

	TestTrue(TEXT("identity transform is safe"), FSHBuildableSaveRules::IsSafeTransform(FTransform::Identity));
	const float NaN = std::numeric_limits<float>::quiet_NaN();
	const FTransform NonFiniteTransform(FRotator::ZeroRotator, FVector(NaN, 0.f, 0.f));
	TestFalse(TEXT("non-finite transform is rejected"), FSHBuildableSaveRules::IsSafeTransform(NonFiniteTransform));
	const FTransform NonUnitRotation(FQuat(0.f, 0.f, 0.f, 2.f), FVector::ZeroVector, FVector::OneVector);
	TestFalse(TEXT("non-normalized rotation is rejected"), FSHBuildableSaveRules::IsSafeTransform(NonUnitRotation));
	const FTransform DistantTransform(FRotator::ZeroRotator, FVector(FSHBuildableSaveRules::MaxWorldCoordinateCm + 1.f, 0.f, 0.f));
	TestFalse(TEXT("out-of-range position is rejected"), FSHBuildableSaveRules::IsSafeTransform(DistantTransform));

	float Health = 0.f;
	TestTrue(TEXT("valid health is retained"), FSHBuildableSaveRules::NormalizeHealth(25.f, 80.f, Health));
	TestEqual(TEXT("valid health amount is preserved"), Health, 25.f);
	TestTrue(TEXT("over-max health is capped"), FSHBuildableSaveRules::NormalizeHealth(100.f, 80.f, Health));
	TestEqual(TEXT("health cap uses the data row"), Health, 80.f);
	TestFalse(TEXT("zero health is rejected"), FSHBuildableSaveRules::NormalizeHealth(0.f, 80.f, Health));
	TestFalse(TEXT("non-finite health is rejected"), FSHBuildableSaveRules::NormalizeHealth(NaN, 80.f, Health));

	TestTrue(TEXT("open door state is retained for a door row"), FSHBuildableSaveRules::NormalizeDoorState(true, true));
	TestFalse(TEXT("door state is discarded for a non-door row"), FSHBuildableSaveRules::NormalizeDoorState(true, false));
	TestTrue(TEXT("buildable count boundary is valid"), FSHBuildableSaveRules::IsSafeCount(FSHBuildableSaveRules::MaxSavedBuildables));
	TestFalse(TEXT("oversized buildable count is rejected"), FSHBuildableSaveRules::IsSafeCount(FSHBuildableSaveRules::MaxSavedBuildables + 1));

	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS
