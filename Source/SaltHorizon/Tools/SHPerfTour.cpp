// Salt Horizon — frame-time tour of the packaged game: console command "sh.Perf"
// (SaltHorizon.exe -ExecCmds="sh.Perf quit"). Opens the island without touching the save, then stands at a few
// typical places (home beach toward the sea and inland, the reef by the wreck, the palm archipelago, the weather
// station) and measures the frames there: "SHPERF <place>: avg X ms (Y FPS), worst 5% Z ms, GPU W ms" lines and
// Perf_<place>.png screenshots. R6 target: 60 FPS (16.7 ms) on the RTX 4070 SUPER at 1920x1080.

#include "CoreMinimal.h"
#include "Containers/Ticker.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/Pawn.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/App.h"
#include "Misc/Paths.h"
#include "RHI.h"
#include "UnrealClient.h"
#include "World/SHWeatherSubsystem.h"

DEFINE_LOG_CATEGORY_STATIC(LogSHPerf, Log, All);

namespace SHPerfTour
{
	struct FPlace
	{
		const TCHAR* Name;
		FVector Location; // Z: <= -100 means underwater at that depth, otherwise above the ground
		float Yaw;
		float Pitch;
		bool bStation;
	};

	struct FRun
	{
		int32 Step = 0;
		int32 Place = 0;
		float Clock = 0.f;
		bool bQuit = false;
		bool bLoaded = false;
		FVector Home = FVector::ZeroVector;
		TArray<float> Frames;
		double GpuMs = 0.0;
		int32 GpuSamples = 0;
		float WorstAvg = 0.f;
		FTSTicker::FDelegateHandle Handle;
	};
	TUniquePtr<FRun> Run;

	UWorld* GameWorld()
	{
		for (const FWorldContext& Ctx : GEngine->GetWorldContexts())
		{
			if ((Ctx.WorldType == EWorldType::Game || Ctx.WorldType == EWorldType::PIE) && Ctx.World())
			{
				return Ctx.World();
			}
		}
		return nullptr;
	}

	TArray<FPlace> Places(const FVector& Home)
	{
		return {
			{ TEXT("beach_sea"), Home, 0.f, -5.f, false },
			{ TEXT("beach_inland"), Home, 180.f, 0.f, false },
			{ TEXT("reef_wreck"), FVector(6200.f, 5000.f, -400.f), 45.f, -15.f, false },
			{ TEXT("palm_archipelago"), FVector(-37000.f, 93000.f, 100.f), 60.f, -5.f, false },
			{ TEXT("station"), FVector::ZeroVector, 200.f, -5.f, true },
		};
	}

	void MoveTo(UWorld* World, APlayerController* PC, const FPlace& P)
	{
		APawn* Pawn = PC->GetPawn();
		if (P.bStation)
		{
			GEngine->Exec(World, TEXT("sh.Story station"));
		}
		else if (P.Location.Z <= -100.f)
		{
			Pawn->SetActorLocation(P.Location, false, nullptr, ETeleportType::TeleportPhysics);
		}
		else
		{
			float GroundZ = 0.f;
			USHWeatherSubsystem::TraceGround(World, FVector(P.Location.X, P.Location.Y, 3000.f), GroundZ);
			Pawn->SetActorLocation(FVector(P.Location.X, P.Location.Y, FMath::Max(GroundZ, 0.f) + 120.f), false, nullptr, ETeleportType::TeleportPhysics);
		}
		PC->SetControlRotation(FRotator(P.Pitch, P.Yaw, 0.f));
	}

	bool Tick(float DeltaTime)
	{
		UWorld* World = GameWorld();
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		Run->Clock += DeltaTime;
		switch (Run->Step)
		{
		case 0: // open the island straight away (no new game: the player's save is left alone)
			if (Run->Clock > 2.f && World)
			{
				const bool bMenu = World->GetMapName().Contains(TEXT("MainMenu"));
				if (bMenu)
				{
					UGameplayStatics::OpenLevel(World, FName(TEXT("/Game/SaltHorizon/Maps/L_IslandSlice")));
				}
				Run->Step = 1;
				Run->Clock = 0.f;
			}
			break;
		case 1:
			if (PC && PC->GetPawn() && !World->GetMapName().Contains(TEXT("MainMenu")) && Run->Clock > 15.f)
			{
				GEngine->Exec(World, TEXT("t.MaxFPS 0"));
				GEngine->Exec(World, TEXT("r.VSync 0"));
				GEngine->Exec(World, TEXT("sh.Time 11.0"));
				Run->Home = PC->GetPawn()->GetActorLocation();
				Run->Step = 2;
				Run->Clock = 0.f;
			}
			break;
		case 2: // go to the place
		{
			const TArray<FPlace> All = Places(Run->Home);
			if (Run->Place >= All.Num())
			{
				UE_LOG(LogSHPerf, Display, TEXT("SHPERF done, worst place avg %.1f ms (%.0f FPS)"), Run->WorstAvg, 1000.f / FMath::Max(Run->WorstAvg, 0.1f));
				if (Run->bQuit)
				{
					GEngine->Exec(World, TEXT("quit"));
				}
				Run.Reset();
				return false;
			}
			MoveTo(World, PC, All[Run->Place]);
			Run->Step = 3;
			Run->Clock = 0.f;
			break;
		}
		case 3: // let streaming, Lumen and the camera settle
			if (Run->Clock > 4.f)
			{
				Run->Frames.Reset();
				Run->GpuMs = 0.0;
				Run->GpuSamples = 0;
				Run->Step = 4;
				Run->Clock = 0.f;
			}
			break;
		case 4: // measure 6 s
		{
			Run->Frames.Add(FApp::GetDeltaTime() * 1000.f);
			const uint32 Gpu = RHIGetGPUFrameCycles(0);
			if (Gpu > 0)
			{
				Run->GpuMs += FPlatformTime::ToMilliseconds(Gpu);
				++Run->GpuSamples;
			}
			if (Run->Clock > 6.f)
			{
				const FPlace P = Places(Run->Home)[Run->Place];
				TArray<float> Sorted = Run->Frames;
				Sorted.Sort();
				float Sum = 0.f;
				for (float F : Sorted)
				{
					Sum += F;
				}
				const float Avg = Sum / FMath::Max(Sorted.Num(), 1);
				const float P95 = Sorted.Num() ? Sorted[FMath::Min(Sorted.Num() - 1, FMath::FloorToInt(Sorted.Num() * 0.95f))] : 0.f;
				const double GpuAvg = Run->GpuSamples ? Run->GpuMs / Run->GpuSamples : 0.0;
				Run->WorstAvg = FMath::Max(Run->WorstAvg, Avg);
				UE_LOG(LogSHPerf, Display, TEXT("SHPERF %s: avg %.1f ms (%.0f FPS), worst 5%% %.1f ms, GPU %.1f ms, %d frames, at %s"),
					P.Name, Avg, 1000.f / FMath::Max(Avg, 0.1f), P95, GpuAvg, Sorted.Num(), *PC->GetPawn()->GetActorLocation().ToCompactString());
				FScreenshotRequest::RequestScreenshot(FPaths::ScreenShotDir() / FString::Printf(TEXT("Perf_%s.png"), P.Name), true, false);
				++Run->Place;
				Run->Step = 2;
				Run->Clock = 0.f;
			}
			break;
		}
		default:
			break;
		}
		return true;
	}

	void Start(const TArray<FString>& Args, UWorld* World)
	{
		if (Run.IsValid())
		{
			return;
		}
		Run = MakeUnique<FRun>();
		Run->bQuit = Args.Contains(TEXT("quit"));
		UE_LOG(LogSHPerf, Display, TEXT("SHPERF start"));
		Run->Handle = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateStatic(&Tick));
	}

	FAutoConsoleCommandWithWorldAndArgs PerfCmd(
		TEXT("sh.Perf"),
		TEXT("Frame-time tour of the island (SHPERF log lines, Perf_*.png). 'sh.Perf quit' exits after."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&Start));
}
