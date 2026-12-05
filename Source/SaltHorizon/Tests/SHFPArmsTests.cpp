// Salt Horizon — first-person arms (T67): which clips a tool in hand picks, and that actions only
// start with a usable clip.

#include "Misc/AutomationTest.h"
#include "Player/SHFPArmsAnimInstance.h"
#include "Components/SkeletalMeshComponent.h"
#include "UObject/Package.h"

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSHFPArmsToolTest, "SaltHorizon.Player.FPArmsTools",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHFPArmsToolTest::RunTest(const FString& Parameters)
{
	// An anim instance must live inside a skeletal mesh component (ClassWithin).
	USkeletalMeshComponent* Mesh = NewObject<USkeletalMeshComponent>(GetTransientPackage());
	USHFPArmsAnimInstance* Arms = NewObject<USHFPArmsAnimInstance>(Mesh);
	TestNotNull(TEXT("instance"), Arms);
	if (!Arms)
	{
		return false;
	}
	TestTrue(TEXT("knife -> knife set"), Arms->FindToolSet(FName("knife")) == &Arms->Knife);
	TestTrue(TEXT("spear_obsidian -> spear set"), Arms->FindToolSet(FName("spear_obsidian")) == &Arms->Spear);
	TestTrue(TEXT("axe_metal -> axe set"), Arms->FindToolSet(FName("axe_metal")) == &Arms->Axe);
	TestTrue(TEXT("pickaxe swings like an axe"), Arms->FindToolSet(FName("pickaxe")) == &Arms->Axe);
	TestTrue(TEXT("hammer swings like an axe"), Arms->FindToolSet(FName("hammer")) == &Arms->Axe);
	TestNull(TEXT("coconut is not a tool"), Arms->FindToolSet(FName("coconut")));
	TestNull(TEXT("empty hand"), Arms->FindToolSet(NAME_None));

	FSHArmsToolSet Custom;
	Arms->ToolOverrides.Add(FName("spear"), Custom);
	TestTrue(TEXT("exact override wins over the name rule"), Arms->FindToolSet(FName("spear")) == Arms->ToolOverrides.Find(FName("spear")));
	TestTrue(TEXT("other spears keep the rule"), Arms->FindToolSet(FName("spear_metal")) == &Arms->Spear);

	Arms->PlayAction(nullptr);
	TestFalse(TEXT("no clip, no action"), Arms->IsPlayingAction());
	Arms->PlayStrike(FName("knife"));
	TestFalse(TEXT("strike without clips does nothing"), Arms->IsPlayingAction());
	return true;
}

#endif
