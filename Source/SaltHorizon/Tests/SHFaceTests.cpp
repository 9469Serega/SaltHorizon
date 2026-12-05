// Salt Horizon — pure tests for the survivor's face moods and expression curves.

#include "Misc/AutomationTest.h"
#include "Player/SHFaceAnimInstance.h"

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHFaceMoodTest, "SaltHorizon.Player.FaceMood",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

namespace
{
	float CurveOf(const TArray<TPair<FName, float>>& Curves, const TCHAR* Name)
	{
		float V = 0.f;
		for (const TPair<FName, float>& C : Curves)
		{
			if (C.Key == FName(Name)) { V += C.Value; }
		}
		return V;
	}
}

bool FSHFaceMoodTest::RunTest(const FString& Parameters)
{
	const FSHFaceMood Fine = USHFaceAnimInstance::TargetMood(100, 100, 100, 100, 100, false, false, false, 100.f);
	TestEqual(TEXT("healthy and fed: no pain"), Fine.Pain, 0.f);
	TestEqual(TEXT("healthy and fed: not weary"), Fine.Weary, 0.f);

	const FSHFaceMood Hurt = USHFaceAnimInstance::TargetMood(90, 100, 100, 100, 100, false, false, false, 0.1f);
	TestTrue(TEXT("a fresh hit flinches"), Hurt.Pain > 0.8f);

	const FSHFaceMood Starving = USHFaceAnimInstance::TargetMood(100, 5, 100, 100, 100, false, false, false, 100.f);
	TestTrue(TEXT("starving looks weary"), Starving.Weary > 0.7f);

	const FSHFaceMood Diving = USHFaceAnimInstance::TargetMood(100, 100, 100, 100, 90, true, false, false, 100.f);
	TestEqual(TEXT("underwater with air: holds breath"), Diving.HoldBreath, 1.f);
	TestEqual(TEXT("underwater with air: no panic"), Diving.Panic, 0.f);

	const FSHFaceMood Drowning = USHFaceAnimInstance::TargetMood(100, 100, 100, 100, 5, true, false, false, 100.f);
	TestEqual(TEXT("out of air: panic"), Drowning.Panic, 1.f);

	const FSHFaceMood Dead = USHFaceAnimInstance::TargetMood(0, 0, 0, 0, 0, true, true, true, 0.f);
	TestEqual(TEXT("dead overrides everything"), Dead.Dead, 1.f);
	TestEqual(TEXT("dead feels no pain"), Dead.Pain, 0.f);

	TArray<TPair<FName, float>> Curves;
	USHFaceAnimInstance::MoodCurves(FSHFaceMood(), Curves);
	TestEqual(TEXT("neutral mood adds no curves"), Curves.Num(), 0);

	FSHFaceMood M; M.Dead = 1.f;
	USHFaceAnimInstance::MoodCurves(M, Curves);
	TestEqual(TEXT("dead: eyes closed"), CurveOf(Curves, TEXT("CTRL_expressions_eyeBlinkL")), 1.f);

	M = FSHFaceMood(); M.Pain = 1.f;
	USHFaceAnimInstance::MoodCurves(M, Curves);
	TestTrue(TEXT("pain lowers the brows"), CurveOf(Curves, TEXT("CTRL_expressions_browDownR")) > 0.5f);
	return true;
}

#endif
