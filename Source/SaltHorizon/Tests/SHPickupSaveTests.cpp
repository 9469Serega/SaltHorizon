// Salt Horizon — pure tests for world pickup save validation.

#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "Save/SHPickupSaveRules.h"
#include <limits>

IMPLEMENT_SIMPLE_AUTOMATION_TEST(
	FSHPickupSaveRulesTest,
	"SaltHorizon.Save.PickupRules",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHPickupSaveRulesTest::RunTest(const FString& Parameters)
{
	static_cast<void>(Parameters);

	TestTrue(TEXT("identity transform is safe"), FSHPickupSaveRules::IsSafeTransform(FTransform::Identity));
	const float NaN = std::numeric_limits<float>::quiet_NaN();
	const FTransform NonFiniteTransform(FRotator::ZeroRotator, FVector(NaN, 0.f, 0.f));
	TestFalse(TEXT("non-finite transform is rejected"), FSHPickupSaveRules::IsSafeTransform(NonFiniteTransform));
	const FTransform NonUnitRotation(FQuat(0.f, 0.f, 0.f, 2.f), FVector::ZeroVector, FVector::OneVector);
	TestFalse(TEXT("non-normalized rotation is rejected"), FSHPickupSaveRules::IsSafeTransform(NonUnitRotation));

	int32 SafeCount = 0;
	TestTrue(TEXT("valid count is retained"), FSHPickupSaveRules::NormalizeCount(4, 10, SafeCount));
	TestEqual(TEXT("valid pickup count is preserved"), SafeCount, 4);
	TestTrue(TEXT("count is capped at item MaxStack"), FSHPickupSaveRules::NormalizeCount(12, 5, SafeCount));
	TestEqual(TEXT("pickup cap follows DT_Items"), SafeCount, 5);
	TestFalse(TEXT("zero count is rejected"), FSHPickupSaveRules::NormalizeCount(0, 5, SafeCount));
	TestTrue(TEXT("stack limit itself is bounded"), FSHPickupSaveRules::NormalizeCount(20000, 20000, SafeCount));
	TestEqual(TEXT("large data row cannot create a huge pickup"), SafeCount, FSHPickupSaveRules::MaxCountPerPickup);

	TestTrue(TEXT("positive pickup count is valid"), FSHPickupSaveRules::IsSafeCount(1));
	TestTrue(TEXT("maximum pickup stack is valid"), FSHPickupSaveRules::IsSafeCount(FSHPickupSaveRules::MaxCountPerPickup));
	TestFalse(TEXT("zero pickup count is rejected"), FSHPickupSaveRules::IsSafeCount(0));
	TestFalse(TEXT("oversized pickup count is rejected"), FSHPickupSaveRules::IsSafeCount(FSHPickupSaveRules::MaxCountPerPickup + 1));
	TestTrue(TEXT("empty pickup array is valid"), FSHPickupSaveRules::IsSafePickupTotal(0));
	TestTrue(TEXT("maximum saved pickup total is valid"), FSHPickupSaveRules::IsSafePickupTotal(FSHPickupSaveRules::MaxSavedPickups));
	TestFalse(TEXT("oversized saved pickup total is rejected"), FSHPickupSaveRules::IsSafePickupTotal(FSHPickupSaveRules::MaxSavedPickups + 1));
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS
