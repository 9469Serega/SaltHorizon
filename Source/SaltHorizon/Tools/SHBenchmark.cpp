// Salt Horizon — in-game benchmark: console command "sh.Bench" (works in packaged Development builds,
// e.g. SaltHorizon.exe -ExecCmds="sh.Bench"). It flies the local player through fixed views of the home
// island (beach, palms, jungle, hilltop, overview, reef underwater), holds each for a few seconds, logs
// the average / worst frame time per view ("SHBENCH" lines) and takes a screenshot of each view. With
// "sh.Bench quit" the game exits when done.

#include "CoreMinimal.h"
#include "HAL/IConsoleManager.h"
#include "Containers/Ticker.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/App.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"

DEFINE_LOG_CATEGORY_STATIC(LogSHBench, Log, All);

namespace
{
	struct FBenchView
	{
		const TCHAR* Name;
		FVector2D XY;
		float HeightAboveGround; // cm; negative keeps an absolute Z given in AbsZ
		float AbsZ;
		FRotator Rot;
	};

	const FBenchView Views[] = {
		{ TEXT("beach_inland"), FVector2D(4290, 330), 170.f, 0.f, FRotator(-5, 180, 0) },
		{ TEXT("beach_ocean"), FVector2D(4290, 330), 170.f, 0.f, FRotator(-5, 0, 0) },
		{ TEXT("palm_close"), FVector2D(4830, -886), 170.f, 0.f, FRotator(18, 180, 0) },
		{ TEXT("palm_crown_up"), FVector2D(4470, -830), 170.f, 0.f, FRotator(70, 200, 0) },
		{ TEXT("jungle"), FVector2D(2200, 0), 170.f, 0.f, FRotator(-3, 200, 0) },
		{ TEXT("hilltop"), FVector2D(0, 0), 170.f, 0.f, FRotator(-10, 45, 0) },
		{ TEXT("overview"), FVector2D(7000, 800), -1.f, 3500.f, FRotator(-25, 180, 0) },
		{ TEXT("reef_under"), FVector2D(8200, 600), 160.f, 0.f, FRotator(-8, 10, 0) },
		{ TEXT("reef_shore"), FVector2D(6200, -900), 120.f, 0.f, FRotator(-12, 0, 0) },
	};

	constexpr float SettleSeconds = 2.5f;
	constexpr float MeasureSeconds = 4.f;

	struct FBenchRun
	{
		TWeakObjectPtr<UWorld> World;
		int32 Index = -1;
		float Clock = 0.f;
		bool bShot = false;
		double Sum = 0.0;
		double Worst = 0.0;
		int32 Frames = 0;
		int32 Hitches = 0;
		bool bQuit = false;
		FTSTicker::FDelegateHandle Handle;
	};

	TUniquePtr<FBenchRun> Run;

	float GroundZ(UWorld* World, const FVector2D& XY)
	{
		FHitResult Hit;
		FCollisionQueryParams P(SCENE_QUERY_STAT(SHBench), true);
		APlayerController* PC = World->GetFirstPlayerController();
		if (PC && PC->GetPawn())
		{
			P.AddIgnoredActor(PC->GetPawn());
		}
		if (World->LineTraceSingleByChannel(Hit, FVector(XY, 20000.f), FVector(XY, -20000.f), ECC_Visibility, P))
		{
			return Hit.ImpactPoint.Z;
		}
		return 0.f;
	}

	void PlaceAt(UWorld* World, const FBenchView& V)
	{
		APlayerController* PC = World->GetFirstPlayerController();
		ACharacter* C = PC ? Cast<ACharacter>(PC->GetPawn()) : nullptr;
		if (!C)
		{
			return;
		}
		if (UCharacterMovementComponent* Move = C->GetCharacterMovement())
		{
			Move->SetMovementMode(MOVE_Flying);
			Move->StopMovementImmediately();
			Move->GravityScale = 0.f;
		}
		const float Z = V.HeightAboveGround < 0.f ? V.AbsZ : GroundZ(World, V.XY) + V.HeightAboveGround;
		C->SetActorLocation(FVector(V.XY, Z), false, nullptr, ETeleportType::TeleportPhysics);
		PC->SetControlRotation(V.Rot);
	}

	bool Tick(float DeltaTime)
	{
		if (!Run.IsValid())
		{
			return false;
		}
		// ExecCmds may run before the map is in: use the current game world every tick
		UWorld* World = nullptr;
		if (GEngine)
		{
			for (const FWorldContext& Ctx : GEngine->GetWorldContexts())
			{
				if (Ctx.WorldType == EWorldType::Game || Ctx.WorldType == EWorldType::PIE)
				{
					World = Ctx.World();
					break;
				}
			}
		}
		const double FrameMs = FApp::GetDeltaTime() * 1000.0;
		Run->Clock += DeltaTime;
		APlayerController* PCNow = World ? World->GetFirstPlayerController() : nullptr;
		if (!World || !PCNow || !PCNow->GetPawn() || (Run->Index < 0 && Run->Clock < 12.f))
		{
			return true; // wait for the level, the pawn and the intro to settle
		}
		if (Run->Index < 0 || Run->Clock >= SettleSeconds + MeasureSeconds)
		{
			if (Run->Index >= 0)
			{
				const FBenchView& V = Views[Run->Index];
				const double Avg = Run->Frames > 0 ? Run->Sum / Run->Frames : 0.0;
				UE_LOG(LogSHBench, Display, TEXT("SHBENCH %-14s avg %6.2f ms (%5.1f fps)  worst %6.1f ms  hitches>50ms %d  frames %d"),
					V.Name, Avg, Avg > 0 ? 1000.0 / Avg : 0.0, Run->Worst, Run->Hitches, Run->Frames);
			}
			++Run->Index;
			if (Run->Index >= int32(UE_ARRAY_COUNT(Views)))
			{
				UE_LOG(LogSHBench, Display, TEXT("SHBENCH done"));
				const bool bQuit = Run->bQuit;
				Run.Reset();
				if (bQuit && GEngine)
				{
					GEngine->Exec(World, TEXT("quit"));
				}
				return false;
			}
			Run->Clock = 0.f;
			Run->Sum = 0.0;
			Run->Worst = 0.0;
			Run->Frames = 0;
			Run->Hitches = 0;
			Run->bShot = false;
			PlaceAt(World, Views[Run->Index]);
			return true;
		}
		// keep the pawn where it was put (swimming / falling would move it)
		if (Run->Clock < 0.2f)
		{
			PlaceAt(World, Views[Run->Index]);
		}
		if (Run->Clock >= SettleSeconds)
		{
			Run->Sum += FrameMs;
			Run->Worst = FMath::Max(Run->Worst, FrameMs);
			Run->Hitches += FrameMs > 50.0 ? 1 : 0;
			++Run->Frames;
			if (!Run->bShot && Run->Clock >= SettleSeconds + 0.5f && GEngine)
			{
				Run->bShot = true;
				// a plain viewport screenshot (HighResShot takes no file name and gave nothing offscreen)
				FScreenshotRequest::RequestScreenshot(FPaths::ScreenShotDir() / FString::Printf(TEXT("SHBench_%s.png"), Views[Run->Index].Name), false, false);
			}
		}
		return true;
	}

	void StartBench(const TArray<FString>& Args, UWorld* World)
	{
		if (!World || Run.IsValid())
		{
			return;
		}
		Run = MakeUnique<FBenchRun>();
		Run->World = World;
		Run->bQuit = Args.Contains(TEXT("quit"));
		UE_LOG(LogSHBench, Display, TEXT("SHBENCH start, %d views"), int32(UE_ARRAY_COUNT(Views)));
		Run->Handle = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateStatic(&Tick));
	}

	FAutoConsoleCommandWithWorldAndArgs BenchCmd(
		TEXT("sh.Bench"),
		TEXT("Fly through fixed island views, log frame times per view (SHBENCH) and screenshot each. 'sh.Bench quit' exits after."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&StartBench));
}
