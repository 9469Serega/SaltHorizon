// Salt Horizon — scripted smoke test of the packaged game: console command "sh.Smoke"
// (SaltHorizon.exe -ExecCmds="sh.Smoke quit"). It walks the single-player flow without input:
// main menu -> credits -> new game -> island -> save -> main menu -> continue -> checks the
// player came back where the save put him. Screenshots WITH the UI go to Saved/Screenshots
// (Smoke_*.png), results to the log as "SHSMOKE" lines. Later stages add their checks here.

#include "CoreMinimal.h"
#include "Containers/Ticker.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "HAL/IConsoleManager.h"
#include "HAL/FileManager.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/Paths.h"
#include "SaltHorizonPlayerController.h"
#include "Player/SHCharacter.h"
#include "Survival/SHSurvivalComponent.h"
#include "World/SHEnvironmentSubsystem.h"
#include "World/SHWeatherSubsystem.h"
#include "Inventory/SHInventoryComponent.h"
#include "Building/SHBuildable.h"
#include "Fauna/SHSharkActor.h"
#include "World/SHStorySubsystem.h"
#include "Building/SHBuildComponent.h"
#include "EngineUtils.h"
#include "WaterSubsystem.h"
#include "UI/SHMainMenu.h"
#include "UObject/UObjectIterator.h"
#include "UnrealClient.h"
#include "WaterBodyActor.h"
#include "WaterZoneActor.h"

DEFINE_LOG_CATEGORY_STATIC(LogSHSmoke, Log, All);

namespace SHSmoke
{
	struct FRun
	{
		int32 Step = 0;
		float Clock = 0.f;
		bool bQuit = false;
		int32 Failures = 0;
		FVector SavedLocation = FVector::ZeroVector;
		FVector LandSpot = FVector::ZeroVector;
		double SavedHours = 0.0;
		int32 NotesBefore = 0;
		FVector SeaSpot = FVector::ZeroVector;
		TWeakObjectPtr<ASHBuildable> Catcher, Fire, Trap, Pan;
		TWeakObjectPtr<ASHSharkActor> Shark;
		float HealthBefore = 0.f;
		float SharkMinDist = 1e9f;
		float SharkLogClock = 0.f;
		FTSTicker::FDelegateHandle Handle;
	};
	TUniquePtr<FRun> Run;

	UWorld* GameWorld()
	{
		if (GEngine)
		{
			for (const FWorldContext& Ctx : GEngine->GetWorldContexts())
			{
				if ((Ctx.WorldType == EWorldType::Game || Ctx.WorldType == EWorldType::PIE) && Ctx.World())
				{
					return Ctx.World();
				}
			}
		}
		return nullptr;
	}

	/** Ground height under Location, skipping water bodies (their collision is the sea surface); very deep when nothing is hit. */
	float SeaFloorZ(UWorld* World, const FVector& Location, AActor* Ignore)
	{
		FCollisionQueryParams Params;
		Params.AddIgnoredActor(Ignore);
		for (int32 Try = 0; Try < 6; ++Try)
		{
			FHitResult Hit;
			if (!World->LineTraceSingleByChannel(Hit, FVector(Location.X, Location.Y, 5000.f), FVector(Location.X, Location.Y, -8000.f), ECC_WorldStatic, Params))
			{
				return -8000.f;
			}
			AActor* HitActor = Hit.GetActor();
			if (HitActor && (HitActor->IsA<AWaterBody>() || HitActor->IsA<AWaterZone>()))
			{
				Params.AddIgnoredActor(HitActor);
				continue;
			}
			return static_cast<float>(Hit.ImpactPoint.Z);
		}
		return 0.f;
	}

	USHMainMenu* FindMenu(UWorld* World)
	{
		for (TObjectIterator<USHMainMenu> It; It; ++It)
		{
			if (It->GetWorld() == World && It->IsInViewport())
			{
				return *It;
			}
		}
		return nullptr;
	}

	void Shot(const TCHAR* Name)
	{
		FScreenshotRequest::RequestScreenshot(FPaths::ScreenShotDir() / FString::Printf(TEXT("Smoke_%s.png"), Name), true, false);
		UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE shot %s"), Name);
	}

	/** The test plays "Новая игра", which deletes the player's save: keep a copy and put it back after. */
	FString SavePath() { return FPaths::ProjectSavedDir() / TEXT("SaveGames") / (ASaltHorizonPlayerController::WorldSlot + TEXT(".sav")); }
	FString BackupPath() { return SavePath() + TEXT(".smokebackup"); }

	void Check(bool bOk, const TCHAR* What)
	{
		UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE %s %s"), bOk ? TEXT("PASS") : TEXT("FAIL"), What);
		Run->Failures += bOk ? 0 : 1;
	}

	/** R3: build a rain catcher, a signal fire and a salt pan in front of the survivor, and a fish trap in the sea. */
	void SpawnStations(UWorld* World, APlayerController* PC)
	{
		ASHCharacter* Survivor = PC ? Cast<ASHCharacter>(PC->GetPawn()) : nullptr;
		USHBuildComponent* Build = Survivor ? Survivor->GetBuild() : nullptr;
		if (!Build)
		{
			return;
		}
		const FRotator Yaw(0.f, PC->GetControlRotation().Yaw, 0.f);
		auto Place = [&](FName Piece, const FVector& Local) -> ASHBuildable*
		{
			FVector At = Survivor->GetActorLocation() + Yaw.RotateVector(Local);
			float GroundZ = static_cast<float>(At.Z) - 90.f;
			USHWeatherSubsystem::TraceGround(World, At + FVector(0.f, 0.f, 300.f), GroundZ);
			At.Z = GroundZ;
			return Build->DebugSpawnFree(Piece, At, Yaw.Yaw + 180.f);
		};
		Run->Catcher = Place(FName(TEXT("rain_catcher")), FVector(320.f, -170.f, 0.f));
		Run->Fire = Place(FName(TEXT("signal_fire")), FVector(420.f, 40.f, 0.f));
		Run->Pan = Place(FName(TEXT("salt_pan")), FVector(300.f, 230.f, 0.f));
		if (!Run->SeaSpot.IsZero())
		{
			const FVector Floor(Run->SeaSpot.X, Run->SeaSpot.Y, SeaFloorZ(World, Run->SeaSpot, Survivor));
			Run->Trap = Build->DebugSpawnFree(FName(TEXT("fish_trap")), Floor, 0.f);
		}
	}

	bool IsMenuMap(UWorld* World)
	{
		return World && World->GetMapName().Contains(TEXT("MainMenu"));
	}

	/** Advance when the step's condition holds; Clock counts seconds inside the step. */
	void Next()
	{
		++Run->Step;
		Run->Clock = 0.f;
	}

	bool Tick(float DeltaTime)
	{
		if (!Run.IsValid())
		{
			return false;
		}
		Run->Clock += DeltaTime;
		UWorld* World = GameWorld();
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		ASaltHorizonPlayerController* GamePC = Cast<ASaltHorizonPlayerController>(PC);
		switch (Run->Step)
		{
		case 0: // main menu up
			if (IsMenuMap(World) && FindMenu(World) && Run->Clock > 4.f)
			{
				Check(true, TEXT("main menu shown"));
				Shot(TEXT("1_menu"));
				Next();
			}
			else if (Run->Clock > 60.f)
			{
				Check(false, TEXT("main menu shown"));
				Run->Step = 100;
			}
			break;
		case 1:
			if (Run->Clock > 1.5f)
			{
				FindMenu(World)->DebugPress(2);
				Next();
			}
			break;
		case 2:
			if (Run->Clock > 1.5f)
			{
				Shot(TEXT("2_credits"));
				Next();
			}
			break;
		case 3:
			if (Run->Clock > 1.f)
			{
				USHMainMenu* Menu = FindMenu(World);
				Menu->DebugPress(3);
				Menu->DebugPress(0);
				Menu->DebugPress(0); // second press confirms over an old save
				Next();
			}
			break;
		case 4: // island with a pawn
			if (GamePC && GamePC->GetPawn() && Run->Clock > 15.f)
			{
				Check(true, TEXT("new game starts on the island"));
				Shot(TEXT("3_island"));
				APawn* Pawn = GamePC->GetPawn();
				Pawn->SetActorLocation(Pawn->GetActorLocation() + FVector(300.f, 200.f, 0.f), false, nullptr, ETeleportType::TeleportPhysics);
				GEngine->Exec(World, TEXT("sh.Time 13.0")); // a time the new game does not start at: continue must bring it back
				Next();
			}
			else if (Run->Clock > 120.f)
			{
				Check(false, TEXT("new game starts on the island"));
				Run->Step = 100;
			}
			break;
		case 5:
			if (Run->Clock > 3.f && GamePC && GamePC->GetPawn())
			{
				Run->SavedLocation = GamePC->GetPawn()->GetActorLocation();
				if (const USHWeatherSubsystem* Weather = World->GetSubsystem<USHWeatherSubsystem>())
				{
					Run->SavedHours = Weather->GetWorldHours();
				}
				Check(GamePC->SaveGame(ASaltHorizonPlayerController::WorldSlot), TEXT("save game"));
				Check(UGameplayStatics::DoesSaveGameExist(ASaltHorizonPlayerController::WorldSlot, 0), TEXT("save slot exists"));
				UGameplayStatics::OpenLevel(World, FName(TEXT("/Game/SaltHorizon/Maps/L_MainMenu")));
				Next();
			}
			break;
		case 6:
			if (IsMenuMap(World) && FindMenu(World) && Run->Clock > 4.f)
			{
				Shot(TEXT("4_menu_with_save"));
				Next();
			}
			break;
		case 7: // a second later: the shot is taken at the end of the frame, before any travel
			if (Run->Clock > 1.f && FindMenu(World))
			{
				FindMenu(World)->DebugPress(1);
				Next();
			}
			break;
		case 8:
			if (GamePC && GamePC->GetPawn() && Run->Clock > 15.f)
			{
				const float Dist = FVector::Dist2D(GamePC->GetPawn()->GetActorLocation(), Run->SavedLocation);
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE continue: distance to saved spot %.0f cm"), Dist);
				Check(Dist < 150.f, TEXT("continue restores the player position"));
				if (const USHWeatherSubsystem* Weather = World->GetSubsystem<USHWeatherSubsystem>())
				{
					UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE clock: saved %.2f h, now %.2f h"), Run->SavedHours, Weather->GetWorldHours());
					Check(FMath::Abs(Weather->GetWorldHours() - Run->SavedHours) < 0.6, TEXT("continue restores the time of day"));
				}
				Shot(TEXT("5_continued"));
				Next();
			}
			else if (Run->Clock > 120.f)
			{
				Check(false, TEXT("continue opens the island"));
				Run->Step = 100;
			}
			break;
		case 9: // R1: into the sea off the east beach -> soaked
			if (Run->Clock > 1.f && GamePC && GamePC->GetPawn())
			{
				Run->LandSpot = GamePC->GetPawn()->GetActorLocation();
				// nearest spot around the camp where the sea floor is >= 3 m deep
				FVector SeaSpot = FVector::ZeroVector;
				for (float Radius = 2000.f; Radius <= 30000.f && SeaSpot.IsZero(); Radius += 1000.f)
				{
					for (int32 Dir = 0; Dir < 24; ++Dir)
					{
						const float A = Dir * 2.f * PI / 24.f;
						const FVector Top = Run->LandSpot + FVector(FMath::Cos(A) * Radius, FMath::Sin(A) * Radius, 0.f);
						if (SeaFloorZ(World, Top, GamePC->GetPawn()) < -300.f)
						{
							SeaSpot = FVector(Top.X, Top.Y, 20.f);
							break;
						}
					}
				}
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE sea spot %s"), *SeaSpot.ToString());
				Check(!SeaSpot.IsZero(), TEXT("found deep water near the camp"));
				Run->SeaSpot = SeaSpot;
				if (!SeaSpot.IsZero())
				{
					GamePC->GetPawn()->SetActorLocation(SeaSpot, false, nullptr, ETeleportType::TeleportPhysics);
				}
				Next();
			}
			break;
		case 10:
			if (Run->Clock > 6.f)
			{
				const ASHCharacter* Survivor = GamePC ? Cast<ASHCharacter>(GamePC->GetPawn()) : nullptr;
				const FSHVitals V = Survivor && Survivor->GetSurvival() ? Survivor->GetSurvival()->GetVitals() : FSHVitals();
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE sea: wetness %.0f body %.2f"), V.Wetness, V.BodyTemp);
				Check(V.Wetness > 95.f, TEXT("swimming soaks the survivor"));
				Shot(TEXT("6_swim_wet"));
				if (Survivor && Survivor->GetSurvival())
				{
					Survivor->GetSurvival()->AddBleeding(30.f);
				}
				GamePC->GetPawn()->SetActorLocation(Run->LandSpot + FVector(0.f, 0.f, 60.f), false, nullptr, ETeleportType::TeleportPhysics);
				if (ACharacter* AsCharacter = Cast<ACharacter>(GamePC->GetPawn()))
				{
					AsCharacter->GetCharacterMovement()->SetMovementMode(MOVE_Falling);
				}
				Next();
			}
			break;
		case 11:
			if (Run->Clock > 8.f)
			{
				const ASHCharacter* Survivor = GamePC ? Cast<ASHCharacter>(GamePC->GetPawn()) : nullptr;
				const FSHVitals V = Survivor && Survivor->GetSurvival() ? Survivor->GetSurvival()->GetVitals() : FSHVitals();
				const USHEnvironmentSubsystem* Env = World ? World->GetSubsystem<USHEnvironmentSubsystem>() : nullptr;
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE land: wetness %.0f body %.2f bleed %.0f health %.1f daylight %.2f air %.1f"),
					V.Wetness, V.BodyTemp, V.BleedSeconds, V.Health, Env ? Env->GetDaylight() : -1.f, Env ? Env->GetAirTemperature() : -1.f);
				Check(V.Wetness < 99.f, TEXT("drying on land"));
				Check(V.BleedSeconds > 0.f && V.Health < 100.f, TEXT("bleeding hurts"));
				Shot(TEXT("7_land_status"));
				Next();
			}
			break;
		case 12: // R2: high water at 15:00
			if (Run->Clock > 1.f)
			{
				GEngine->Exec(World, TEXT("sh.Time 14.9"));
				Next();
			}
			break;
		case 13:
			if (Run->Clock > 4.f)
			{
				const UWaterSubsystem* Water = UWaterSubsystem::GetWaterSubsystem(World);
				const float Flood = Water ? Water->GetOceanFloodHeight() : -1.f;
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE high tide: flood %.0f cm"), Flood);
				Check(Flood > 60.f, TEXT("high tide lifts the ocean"));
				Shot(TEXT("8_high_tide"));
				GEngine->Exec(World, TEXT("sh.Time 9.0"));
				Next();
			}
			break;
		case 14:
			if (Run->Clock > 4.f)
			{
				const UWaterSubsystem* Water = UWaterSubsystem::GetWaterSubsystem(World);
				const float Flood = Water ? Water->GetOceanFloodHeight() : -1.f;
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE low tide: flood %.0f cm"), Flood);
				Check(Flood >= 0.f && Flood < 20.f, TEXT("low tide drops the ocean"));
				Shot(TEXT("9_low_tide"));
				SpawnStations(World, GamePC);
				GEngine->Exec(World, TEXT("sh.Weather storm"));
				Next();
			}
			break;
		case 15:
			if (Run->Clock > 45.f)
			{
				const USHWeatherSubsystem* Weather = World->GetSubsystem<USHWeatherSubsystem>();
				const USHEnvironmentSubsystem* Env = World->GetSubsystem<USHEnvironmentSubsystem>();
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE storm: rain %.2f, survival sees %.2f, air %.1f"),
					Weather ? Weather->GetRain() : -1.f, Env ? Env->GetRain() : -1.f, Env ? Env->GetAirTemperature() : -1.f);
				Check(Weather && Weather->GetRain() > 0.5f, TEXT("storm brings rain"));
				Check(Env && Env->GetRain() > 0.5f, TEXT("rain reaches MPC_Weather and the survival rules"));
				if (ASHBuildable* Catcher = Run->Catcher.Get())
				{
					Catcher->StepStation(60.f);
					UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE rain catcher holds %d"), Catcher->GetStored());
					Check(Catcher->GetStored() > 0, TEXT("the rain catcher fills in the storm"));
				}
				Shot(TEXT("10_storm"));
				GEngine->Exec(World, TEXT("sh.Weather auto"));
				Next();
			}
			break;
		case 16:
			if (Run->Clock > 2.f)
			{
				USHWeatherSubsystem* Weather = World->GetSubsystem<USHWeatherSubsystem>();
				const int32 Landed = Weather ? Weather->WashUpBottles(2) : 0;
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE bottles washed up: %d"), Landed);
				Check(Landed > 0, TEXT("bottles wash up on the beach"));
				ASHCharacter* Survivor = GamePC ? Cast<ASHCharacter>(GamePC->GetPawn()) : nullptr;
				USHInventoryComponent* Inventory = Survivor ? Survivor->GetInventory() : nullptr;
				if (Inventory)
				{
					Inventory->AddItem(FName(TEXT("bottle_note")), 1);
					const TArray<FSHItemStack>& Slots = Inventory->GetSlotsRef();
					for (int32 Index = 0; Index < Slots.Num(); ++Index)
					{
						if (Slots[Index].Item == FName(TEXT("bottle_note")))
						{
							if (Index >= Inventory->HotbarSize)
							{
								Inventory->ServerMoveSlot(Index, 0); // the hotbar is full: swap it into slot 1
								Index = 0;
							}
							Inventory->SelectHotbarSlot(Index);
							break;
						}
					}
					Run->NotesBefore = Survivor->NotesRead;
					Inventory->ServerUseSelected();
				}
				Next();
			}
			break;
		case 17:
			if (Run->Clock > 2.f)
			{
				const ASHCharacter* Survivor = GamePC ? Cast<ASHCharacter>(GamePC->GetPawn()) : nullptr;
				Check(Survivor && Survivor->NotesRead == Run->NotesBefore + 1, TEXT("reading a bottle note"));
				Shot(TEXT("11_note"));
				Next();
			}
			break;
		case 18: // R3: working stations
			if (Run->Clock > 2.f)
			{
				ASHCharacter* Survivor = GamePC ? Cast<ASHCharacter>(GamePC->GetPawn()) : nullptr;
				USHInventoryComponent* Inventory = Survivor ? Survivor->GetInventory() : nullptr;
				ASHBuildable* Fire = Run->Fire.Get();
				ASHBuildable* Trap = Run->Trap.Get();
				Check(Fire && Trap && Run->Pan.IsValid() && Run->Catcher.IsValid(), TEXT("stations are built"));
				if (Survivor && Inventory && Fire && Trap)
				{
					Inventory->AddItem(FName(TEXT("wood")), 3);
					Fire->UseStation(Survivor);
					const USHEnvironmentSubsystem* Env = World->GetSubsystem<USHEnvironmentSubsystem>();
					UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE signal fire burns %.0f s"), Fire->GetLitSeconds());
					Check(Fire->GetLitSeconds() > 0.f && Env && Env->IsNearFire(Fire->GetActorLocation() + FVector(150.f, 0.f, 0.f)), TEXT("the signal fire lights and warms"));

					Trap->StepStation(10.f);
					Trap->StepStation(240.f);
					const int32 FishBefore = Inventory->CountItem(FName(TEXT("raw_fish")));
					UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE fish trap holds %d"), Trap->GetStored());
					Trap->UseStation(Survivor);
					Check(Inventory->CountItem(FName(TEXT("raw_fish"))) > FishBefore, TEXT("the fish trap catches fish"));

					const FVector Eyes = Survivor->GetPawnViewLocation();
					GamePC->SetControlRotation((Fire->GetActorLocation() + FVector(0.f, 0.f, 40.f) - Eyes).Rotation());
				}
				Next();
			}
			break;
		case 19:
			if (Run->Clock > 4.f)
			{
				Shot(TEXT("12_stations"));
				if (ASaltHorizonPlayerController* GamePlayer = Cast<ASaltHorizonPlayerController>(GamePC))
				{
					Check(GamePlayer->SaveGame(ASaltHorizonPlayerController::WorldSlot), TEXT("save with stations"));
				}
				Next();
			}
			break;
		case 20:
			if (Run->Clock > 2.f)
			{
				if (ASaltHorizonPlayerController* GamePlayer = Cast<ASaltHorizonPlayerController>(GamePC))
				{
					Check(GamePlayer->LoadGame(ASaltHorizonPlayerController::WorldSlot), TEXT("load with stations"));
				}
				Next();
			}
			break;
		case 21:
			if (Run->Clock > 4.f)
			{
				int32 Stations = 0;
				float FireLeft = 0.f;
				for (TActorIterator<ASHBuildable> It(World); It; ++It)
				{
					const FName P = It->GetPieceName();
					if (P == FName(TEXT("rain_catcher")) || P == FName(TEXT("fish_trap")) || P == FName(TEXT("salt_pan")) || P == FName(TEXT("signal_fire")))
					{
						++Stations;
					}
					if (P == FName(TEXT("signal_fire")))
					{
						FireLeft = It->GetLitSeconds();
					}
				}
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE after load: %d stations, fire %.0f s"), Stations, FireLeft);
				Check(Stations == 4, TEXT("stations come back after loading"));
				Check(FireLeft > 0.f, TEXT("the signal fire still burns after loading"));
				Next();
			}
			break;
		case 22: // R4: a shark circles a calm swimmer before it bites
			if (Run->Clock > 1.f && GamePC && GamePC->GetPawn() && !Run->SeaSpot.IsZero())
			{
				ASHCharacter* Survivor = Cast<ASHCharacter>(GamePC->GetPawn());
				if (Survivor->GetSurvival())
				{
					// Start the shark test healthy: earlier steps bled the survivor on purpose.
					FSHItemRow Heal;
					Heal.Kind = ESHItemKind::Heal;
					Heal.Health = 100.f;
					Heal.Cures = { FName(TEXT("bleeding")) };
					Survivor->GetSurvival()->ApplyConsumable(Heal);
				}
				Survivor->SetActorLocation(Run->SeaSpot, false, nullptr, ETeleportType::TeleportPhysics);
				Run->HealthBefore = Survivor->GetSurvival() ? Survivor->GetSurvival()->GetVitals().Health : 0.f;
				const FVector SharkAt(Run->SeaSpot.X + 900.f, Run->SeaSpot.Y, Run->SeaSpot.Z - 200.f);
				Run->Shark = ASHSharkActor::SpawnShark(World, SharkAt, FRotator(0.f, 180.f, 0.f));
				Next();
			}
			else if (Run->Clock > 1.f)
			{
				Run->Step = 100;
			}
			break;
		case 23:
			if (Run->Clock > 6.f)
			{
				ASHCharacter* Survivor = GamePC ? Cast<ASHCharacter>(GamePC->GetPawn()) : nullptr;
				const ASHSharkActor* Shark = Run->Shark.Get();
				const float Health = Survivor && Survivor->GetSurvival() ? Survivor->GetSurvival()->GetVitals().Health : 0.f;
				const float SharkDist = Shark && Survivor ? FVector::Dist(Shark->GetActorLocation(), Survivor->GetActorLocation()) : -1.f;
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE shark: state %d, %.0f cm away, health %.1f -> %.1f"),
					Shark ? static_cast<int32>(Shark->GetState()) : -1, SharkDist, Run->HealthBefore, Health);
				Check(Shark && Shark->GetState() == ESHSharkState::Chase, TEXT("the shark notices the swimmer"));
				Check(Shark && Shark->GetBitesStarted() == 0, TEXT("the shark circles before it bites"));
				Shot(TEXT("13_shark_circles"));
				if (Survivor)
				{
					Survivor->GetSurvival()->AddBleeding(20.f);
				}
				Next();
			}
			break;
		case 24:
			if (Run->Shark.IsValid() && GamePC && GamePC->GetPawn())
			{
				const FVector Head = Run->Shark->GetActorLocation() + Run->Shark->GetActorForwardVector() * 150.f;
				const float Dist = FVector::Dist(Head, GamePC->GetPawn()->GetActorLocation());
				Run->SharkMinDist = FMath::Min(Run->SharkMinDist, Dist);
				Run->SharkLogClock += DeltaTime;
				if (Run->SharkLogClock > 1.f)
				{
					Run->SharkLogClock = 0.f;
					UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE shark track: state %d head %.0f cm (min %.0f), shark %s, swimmer %s"),
						static_cast<int32>(Run->Shark->GetState()), Dist, Run->SharkMinDist,
						*Run->Shark->GetActorLocation().ToCompactString(), *GamePC->GetPawn()->GetActorLocation().ToCompactString());
				}
			}
			if (Run->Clock > 9.f)
			{
				ASHCharacter* Survivor = GamePC ? Cast<ASHCharacter>(GamePC->GetPawn()) : nullptr;
				const float Health = Survivor && Survivor->GetSurvival() ? Survivor->GetSurvival()->GetVitals().Health : 0.f;
				const int32 Bites = Run->Shark.IsValid() ? Run->Shark->GetBitesStarted() : 0;
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE shark after circling: %d bites, health %.1f"), Bites, Health);
				Check(Bites > 0, TEXT("after circling the shark attacks"));
				if (ASHSharkActor* Shark = Run->Shark.Get())
				{
					Shark->Destroy();
				}
				if (Survivor)
				{
					Survivor->SetActorLocation(Run->LandSpot + FVector(0.f, 0.f, 60.f), false, nullptr, ETeleportType::TeleportPhysics);
					Survivor->GetCharacterMovement()->SetMovementMode(MOVE_Falling);
				}
				Next();
			}
			break;
		case 25: // R5: the story is in the world; to the weather station
			if (Run->Clock > 2.f)
			{
				int32 StoryActors = 0;
				for (TActorIterator<ASHStoryActor> It(World); It; ++It)
				{
					++StoryActors;
				}
				const USHStorySubsystem* Story = World->GetSubsystem<USHStorySubsystem>();
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE story: %d objects, captain %d"), StoryActors, Story && Story->GetCaptain() ? 1 : 0);
				Check(StoryActors >= 15, TEXT("camps, wreck generator and weather station are placed"));
				Check(Story && Story->GetCaptain(), TEXT("the old shark guards the outer ring"));
				GEngine->Exec(World, TEXT("sh.Story station"));
				Next();
			}
			break;
		case 26:
			if (Run->Clock > 4.f)
			{
				USHStorySubsystem* Story = World->GetSubsystem<USHStorySubsystem>();
				ASHCharacter* Survivor = GamePC ? Cast<ASHCharacter>(GamePC->GetPawn()) : nullptr;
				Check(Story && Story->GetProgress().bStationTrial, TEXT("reaching the station passes the third trial"));
				ASHStoryActor* Radio = nullptr;
				for (TActorIterator<ASHStoryActor> It(World); It; ++It)
				{
					if (It->GetKind() == ESHStoryKind::Radio)
					{
						Radio = *It;
					}
				}
				if (Radio && Survivor)
				{
					GamePC->SetControlRotation((Radio->GetActorLocation() + FVector(0.f, 0.f, 60.f) - Survivor->GetPawnViewLocation()).Rotation());
				}
				Next();
			}
			break;
		case 27:
			if (Run->Clock > 3.f)
			{
				Shot(TEXT("14_station"));
				USHStorySubsystem* Story = World->GetSubsystem<USHStorySubsystem>();
				ASHCharacter* Survivor = GamePC ? Cast<ASHCharacter>(GamePC->GetPawn()) : nullptr;
				ASHStoryActor* Radio = nullptr;
				ASHStoryActor* Camp = nullptr;
				for (TActorIterator<ASHStoryActor> It(World); It; ++It)
				{
					Radio = It->GetKind() == ESHStoryKind::Radio ? *It : Radio;
					Camp = It->GetKind() == ESHStoryKind::Camp ? *It : Camp;
				}
				if (Story && Survivor && Radio && Camp)
				{
					Story->Use(Camp, Survivor);
					Check(Story->GetProgress().OpenedCamps.Num() == 1 && Story->GetFoundPages().Num() == 1, TEXT("a camp crate gives a journal page"));
					Story->Use(Radio, Survivor);
					Check(!Story->GetProgress().bRadioRepaired, TEXT("the radio needs the generator"));
					GEngine->Exec(World, TEXT("sh.Story trials"));
					GEngine->Exec(World, TEXT("sh.Story generator"));
					Story->Use(Radio, Survivor);
					Check(Story->GetProgress().bRadioRepaired, TEXT("the radio beacon is repaired"));
					const ASaltHorizonPlayerController* SHPC = Cast<ASaltHorizonPlayerController>(GamePC);
					Check(SHPC && SHPC->IsEndingOpen(), TEXT("the ending choice opens"));
				}
				else
				{
					Check(false, TEXT("radio and camp found"));
				}
				Next();
			}
			break;
		case 28:
			if (Run->Clock > 2.f)
			{
				Shot(TEXT("15_ending"));
				if (ASaltHorizonPlayerController* SHPC = Cast<ASaltHorizonPlayerController>(GamePC))
				{
					if (USHStorySubsystem* Story = World->GetSubsystem<USHStorySubsystem>())
					{
						Story->ChooseEnding(false);
					}
					SHPC->CloseMenus();
					SHPC->ToggleJournal();
					Check(SHPC->IsJournalOpen(), TEXT("the journal opens"));
				}
				Next();
			}
			break;
		case 29:
			if (Run->Clock > 2.f)
			{
				Shot(TEXT("16_journal"));
				if (ASaltHorizonPlayerController* SHPC = Cast<ASaltHorizonPlayerController>(GamePC))
				{
					SHPC->CloseMenus();
				}
				Next();
			}
			break;
		default:
			if (Run->Clock > 2.f)
			{
				UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE done, failures %d"), Run->Failures);
				IFileManager& Files = IFileManager::Get();
				if (Files.FileExists(*BackupPath()))
				{
					Files.Move(*SavePath(), *BackupPath(), true);
				}
				else
				{
					Files.Delete(*SavePath());
				}
				const bool bQuit = Run->bQuit;
				Run.Reset();
				if (bQuit && GEngine)
				{
					GEngine->Exec(World, TEXT("quit"));
				}
				return false;
			}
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
		if (IFileManager::Get().FileExists(*SavePath()))
		{
			IFileManager::Get().Copy(*BackupPath(), *SavePath());
		}
		UE_LOG(LogSHSmoke, Display, TEXT("SHSMOKE start"));
		Run->Handle = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateStatic(&Tick));
	}

	FAutoConsoleCommandWithWorldAndArgs SmokeCmd(
		TEXT("sh.Smoke"),
		TEXT("Scripted single-player flow test: menu, credits, new game, save, continue (SHSMOKE log lines, Smoke_*.png). 'sh.Smoke quit' exits after."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&Start));
}
