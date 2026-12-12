// Salt Horizon — R5 tests: the radio beacon's conditions, the storm trial, the tide table in the journal.

#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "UI/SHStoryScreens.h"
#include "World/SHStoryRules.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHStoryRulesTest, "SaltHorizon.World.StoryRules",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHStoryRulesTest::RunTest(const FString& Parameters)
{
	using namespace SHStoryRules;
	TestTrue(TEXT("no generator, no radio"), CheckRadio(false, true, false, 10) == ERadioCheck::NeedGenerator);
	TestTrue(TEXT("scrap is needed for the wiring"), CheckRadio(false, true, true, RadioScrap - 1) == ERadioCheck::NeedScrap);
	TestTrue(TEXT("the storm trial comes first"), CheckRadio(false, false, true, RadioScrap) == ERadioCheck::NeedStorm);
	TestTrue(TEXT("everything there: repair"), CheckRadio(false, true, true, RadioScrap) == ERadioCheck::Ready);
	TestTrue(TEXT("a repaired radio stays repaired"), CheckRadio(true, false, false, 0) == ERadioCheck::AlreadyRepaired);

	TestTrue(TEXT("a season storm blown out, alive: passed"), StormRiddenOut(true, 0.1f, true, true));
	TestFalse(TEXT("still storming"), StormRiddenOut(true, 0.6f, true, true));
	TestFalse(TEXT("an ordinary storm does not count"), StormRiddenOut(true, 0.1f, false, true));
	TestFalse(TEXT("the dead pass nothing"), StormRiddenOut(true, 0.1f, true, false));
	TestFalse(TEXT("no storm seen"), StormRiddenOut(false, 0.0f, true, true));

	const TArray<FTideEvent> Table = TideTable(10.0, 4);
	TestEqual(TEXT("four tide events"), Table.Num(), 4);
	if (Table.Num() == 4)
	{
		TestEqual(TEXT("after 10:00 the next is the 15:00 high"), Table[0].Hours, 15.0);
		TestTrue(TEXT("15:00 is high water"), Table[0].bHigh);
		TestFalse(TEXT("21:00 is low water"), Table[1].bHigh);
		TestEqual(TEXT("then 03:00 of the next day"), Table[2].Hours, 27.0);
		TestTrue(TEXT("03:00 is high water"), Table[2].bHigh);
	}
	TestEqual(TEXT("journal tide line"), USHJournalScreen::TideLine(27.0, true), FString(TEXT("День 2, 03:00 — прилив, вода выше на 80 см")));
	return true;
}

#endif
