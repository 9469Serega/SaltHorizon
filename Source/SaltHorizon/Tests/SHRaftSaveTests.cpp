// Salt Horizon — pure tests for saved raft validation rules.

#if WITH_DEV_AUTOMATION_TESTS

#include "Misc/AutomationTest.h"
#include "Save/SHRaftSaveRules.h"
#include <limits>

IMPLEMENT_SIMPLE_AUTOMATION_TEST(
	FSHRaftSaveRulesTest,
	"SaltHorizon.Save.RaftRules",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSHRaftSaveRulesTest::RunTest(const FString& Parameters)
{
	static_cast<void>(Parameters);

	TestTrue(TEXT("boundary raft cell is valid"), FSHRaftSaveRules::IsSafeCell(FIntVector(-1000, 1000, 6)));
	TestFalse(TEXT("remote raft cell is rejected"), FSHRaftSaveRules::IsSafeCell(FIntVector(1001, 0, 0)));
	TestFalse(TEXT("unsupported raft level is rejected"), FSHRaftSaveRules::IsSafeCell(FIntVector(0, 0, 7)));

	TestTrue(TEXT("identity transform is safe"), FSHRaftSaveRules::IsSafeTransform(FTransform::Identity));
	const float NaN = std::numeric_limits<float>::quiet_NaN();
	const FTransform NonFiniteTransform(FRotator::ZeroRotator, FVector(NaN, 0.f, 0.f));
	TestFalse(TEXT("non-finite transform is rejected"), FSHRaftSaveRules::IsSafeTransform(NonFiniteTransform));
	const FTransform ZeroScaleTransform(FRotator::ZeroRotator, FVector::ZeroVector, FVector(0.f, 1.f, 1.f));
	TestFalse(TEXT("zero-scale transform is rejected"), FSHRaftSaveRules::IsSafeTransform(ZeroScaleTransform));
	const FTransform NonUnitRotation(FQuat(0.f, 0.f, 0.f, 2.f), FVector::ZeroVector, FVector::OneVector);
	TestFalse(TEXT("non-normalized rotation is rejected"), FSHRaftSaveRules::IsSafeTransform(NonUnitRotation));

	FSHRaftPiece SavedPiece;
	SavedPiece.Piece = FName(TEXT("door"));
	SavedPiece.Cell = FIntVector(1, 0, 0);
	SavedPiece.Health = 500.f;
	SavedPiece.Offset = FVector(250.f, NaN, -250.f);
	SavedPiece.Yaw = 540.f;
	SavedPiece.bDoorOpen = true;
	const FSHRaftPiece SafeDoor = FSHRaftSaveRules::NormalizePiece(SavedPiece, 80.f, true);
	TestEqual(TEXT("piece health is capped to MaxHealth"), SafeDoor.Health, 80.f);
	TestEqual(TEXT("piece X offset is bounded"), SafeDoor.Offset.X, 100.0);
	TestEqual(TEXT("non-finite piece offset resets to zero"), SafeDoor.Offset.Y, 0.0);
	TestEqual(TEXT("piece Z offset is bounded"), SafeDoor.Offset.Z, -100.0);
	TestTrue(TEXT("door state is retained on a door row"), SafeDoor.bDoorOpen);
	TestTrue(TEXT("piece yaw is normalized"), SafeDoor.Yaw >= -180.f && SafeDoor.Yaw <= 180.f);

	const FSHRaftPiece SafeNonDoor = FSHRaftSaveRules::NormalizePiece(SavedPiece, 80.f, false);
	TestFalse(TEXT("non-door rows cannot load as open doors"), SafeNonDoor.bDoorOpen);
	TestEqual(TEXT("invalid health uses the row default"), FSHRaftSaveRules::NormalizePiece(SavedPiece, NaN, true).Health, 100.f);

	const FVector SafeDrift = FSHRaftSaveRules::NormalizeDrift(FVector(NaN, 5000.f, -5000.f));
	TestEqual(TEXT("non-finite drift resets to zero"), SafeDrift.X, 0.0);
	TestEqual(TEXT("drift speed is bounded"), SafeDrift.Y, static_cast<double>(FSHRaftSaveRules::MaxDriftSpeedCmPerSecond));
	TestEqual(TEXT("negative drift speed is bounded"), SafeDrift.Z, -static_cast<double>(FSHRaftSaveRules::MaxDriftSpeedCmPerSecond));
	TestEqual(TEXT("non-finite deck height uses the safe default"), FSHRaftSaveRules::NormalizeDeckAboveWater(NaN), 18.f);
	TestEqual(TEXT("deck height is bounded"), FSHRaftSaveRules::NormalizeDeckAboveWater(500.f), 300.f);

	return true;
}

#endif
