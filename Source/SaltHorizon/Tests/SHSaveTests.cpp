// Salt Horizon — pure tests for player save validation and migration.

#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "Save/SHSaveRules.h"
#include <limits>

IMPLEMENT_SIMPLE_AUTOMATION_TEST(
	FSHSavePlayerRulesTest,
	"SaltHorizon.Save.PlayerRules",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHSavePlayerRulesTest::RunTest(const FString& Parameters)
{
	static_cast<void>(Parameters);

	TestEqual(TEXT("unsafe path characters are removed"), FSHSaveRules::SanitizeSlotName(TEXT("../Raft Save:02")), FString(TEXT("RaftSave02")));
	TestEqual(TEXT("empty slot gets a safe default"), FSHSaveRules::SanitizeSlotName(TEXT("  ../  ")), FString(TEXT("world1")));
	FString LongSlotName;
	for (int32 Index = 0; Index < 40; ++Index)
	{
		LongSlotName.AppendChar(TEXT('a'));
	}
	TestEqual(TEXT("slot names are capped"), FSHSaveRules::SanitizeSlotName(LongSlotName).Len(), 32);

	TArray<FSHSavedPlayerRecord> Players;
	FSHSavedPlayerRecord Existing;
	Existing.PlayerName = TEXT("  Serehiy  ");
	Players.Add(Existing);
	TestEqual(TEXT("player lookup trims and ignores case"), FSHSaveRules::FindPlayerIndex(Players, TEXT("serehiy")), 0);
	TestEqual(TEXT("empty player name is not stored"), FSHSaveRules::FindPlayerIndex(Players, TEXT("  ")), INDEX_NONE);

	FSHSavedPlayerRecord Untrusted;
	Untrusted.PlayerName = TEXT("  Survivor  ");
	Untrusted.Vitals.Health = std::numeric_limits<float>::quiet_NaN();
	Untrusted.Vitals.Food = 120.f;
	Untrusted.Vitals.Water = 45.f;
	Untrusted.Vitals.Oxygen = -1.f;
	Untrusted.Vitals.Energy = 70.f;
	Untrusted.Vitals.PoisonSeconds = -4.f;
	Untrusted.InventorySlots.Add(FSHItemStack(NAME_None, 4));
	Untrusted.InventorySlots.Add(FSHItemStack(FName(TEXT("wood")), 5));
	Untrusted.SelectedSlot = 40;

	const FSHSavedPlayerRecord Safe = FSHSaveRules::NormalizeRecord(Untrusted, 36, 9);
	TestEqual(TEXT("player name is trimmed"), Safe.PlayerName, FString(TEXT("Survivor")));
	TestEqual(TEXT("non-finite health uses safe defaults"), Safe.Vitals.Health, 100.f);
	TestEqual(TEXT("food is clamped"), Safe.Vitals.Food, 100.f);
	TestEqual(TEXT("valid vitals are retained"), Safe.Vitals.Water, 45.f);
	TestEqual(TEXT("oxygen is clamped"), Safe.Vitals.Oxygen, 0.f);
	TestEqual(TEXT("poison time is nonnegative"), Safe.Vitals.PoisonSeconds, 0.f);
	TestEqual(TEXT("inventory has its current slot count"), Safe.InventorySlots.Num(), 36);
	TestTrue(TEXT("invalid stack is cleared"), Safe.InventorySlots[0].IsEmpty());
	TestEqual(TEXT("valid stack is retained"), Safe.InventorySlots[1].Count, 5);
	TestEqual(TEXT("selected slot is clamped to the hotbar"), Safe.SelectedSlot, 8);

	const FSHSavedPlayerRecord SmallInventory = FSHSaveRules::NormalizeRecord(Untrusted, 4, 9);
	TestEqual(TEXT("selected slot is clamped to available slots"), SmallInventory.SelectedSlot, 3);

	return true;
}

#endif
