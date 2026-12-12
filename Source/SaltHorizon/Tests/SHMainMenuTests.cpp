// Salt Horizon — R0: credits file parsing for the main menu.

#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "UI/SHMainMenu.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(
	FSHMainMenuCreditsTest,
	"SaltHorizon.UI.Credits",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHMainMenuCreditsTest::RunTest(const FString& Parameters)
{
	static_cast<void>(Parameters);
	TArray<FSHCreditsSection> Sections;
	TestTrue(TEXT("valid json parses"), USHMainMenu::ParseCredits(TEXT("{\"sections\":[{\"title\":\"A\",\"lines\":[\"x\",\"y\"]},{\"title\":\"\",\"lines\":[]}]}"), Sections));
	TestEqual(TEXT("empty sections are skipped"), Sections.Num(), 1);
	if (Sections.Num() == 1)
	{
		TestEqual(TEXT("lines kept"), Sections[0].Lines.Num(), 2);
	}
	TestFalse(TEXT("broken json fails"), USHMainMenu::ParseCredits(TEXT("{sections:"), Sections));

	FString Json;
	const FString Path = FPaths::ProjectContentDir() / TEXT("SaltHorizon/Data/Credits.json");
	TestTrue(TEXT("Credits.json exists"), FFileHelper::LoadFileToString(Json, *Path));
	TestTrue(TEXT("Credits.json parses"), USHMainMenu::ParseCredits(Json, Sections) && Sections.Num() >= 2);
	return true;
}

#endif
