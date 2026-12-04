// Salt Horizon — pure tests for barracuda target validation, attack gating and steering.

#include "Misc/AutomationTest.h"
#include "Fauna/SHBarracudaRules.h"

#include <limits>

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHBarracudaRulesTest, "SaltHorizon.Fauna.BarracudaRules",
	EAutomationTestFlags::ApplicationContextMask | EAutomationTestFlags::ProductFilter)

bool FSHBarracudaRulesTest::RunTest(const FString& Parameters)
{
	TestTrue(TEXT("living swimmer inside detection radius is eligible"),
		SHBarracudaRules::CanAcquireTarget(true, true, FMath::Square(500.f), 1000.f));
	TestFalse(TEXT("land player is ignored"), SHBarracudaRules::CanAcquireTarget(true, false, 0.f, 1000.f));
	TestFalse(TEXT("dead player is ignored"), SHBarracudaRules::CanAcquireTarget(false, true, 0.f, 1000.f));
	TestFalse(TEXT("target outside radius is ignored"),
		SHBarracudaRules::CanAcquireTarget(true, true, FMath::Square(1001.f), 1000.f));
	TestFalse(TEXT("non-finite target distance is rejected"),
		SHBarracudaRules::CanAcquireTarget(true, true, std::numeric_limits<float>::quiet_NaN(), 1000.f));

	TestTrue(TEXT("attack is allowed inside range after cooldown"),
		SHBarracudaRules::CanAttack(true, true, FMath::Square(100.f), 180.f, 5.f, 5.f));
	TestFalse(TEXT("attack waits for cooldown"),
		SHBarracudaRules::CanAttack(true, true, FMath::Square(100.f), 180.f, 4.9f, 5.f));
	TestFalse(TEXT("attack cannot exceed range"),
		SHBarracudaRules::CanAttack(true, true, FMath::Square(181.f), 180.f, 5.f, 0.f));

	const FVector Steered = SHBarracudaRules::SteerToward(FVector::ForwardVector, FVector::ZeroVector,
		FVector::RightVector, 500.f, 1.f, 0.25f);
	TestTrue(TEXT("steering preserves configured speed"), FMath::IsNearlyEqual(Steered.Size(), 500.f, 0.01f));
	const float TurnedAngle = FMath::Acos(FMath::Clamp(FVector::DotProduct(Steered.GetSafeNormal(),
		FVector::ForwardVector), -1.f, 1.f));
	TestTrue(TEXT("steering turn is bounded by turn rate"), TurnedAngle <= 0.251f);
	TestTrue(TEXT("invalid movement step returns a safe zero vector"),
		SHBarracudaRules::SteerToward(FVector::ForwardVector, FVector::ZeroVector, FVector::RightVector,
			500.f, 1.f, 0.f).IsNearlyZero());

	return true;
}

#endif