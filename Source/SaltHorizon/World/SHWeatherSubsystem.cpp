// Salt Horizon — R2 world clock, tides, currents and weather. See the header.

#include "World/SHWeatherSubsystem.h"

#include "Components/AudioComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyLightComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/SkyLight.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Interaction/SHPickupActor.h"
#include "Inventory/SHInventoryComponent.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "LevelSequenceActor.h"
#include "LevelSequencePlayer.h"
#include "Materials/MaterialParameterCollection.h"
#include "Player/SHCharacter.h"
#include "WaterBodyActor.h"
#include "WaterSubsystem.h"
#include "WaterZoneActor.h"
#include "World/SHWaterSubsystem.h"

DEFINE_LOG_CATEGORY_STATIC(LogSHWeather, Log, All);

namespace SHWeatherLocal
{
	const TCHAR* WeatherMPCPath = TEXT("/Game/SaltHorizon/Sky/MPC_Weather.MPC_Weather");
	const TCHAR* StormFXPath = TEXT("/Game/SaltHorizon/Blueprints/BP_StormFX.BP_StormFX_C");
	const FName BottleItem(TEXT("bottle_note"));

	USHWeatherSubsystem* Get(UWorld* World)
	{
		return World ? World->GetSubsystem<USHWeatherSubsystem>() : nullptr;
	}

	FAutoConsoleCommandWithWorldAndArgs WeatherCmd(
		TEXT("sh.Weather"),
		TEXT("sh.Weather clear|cloudy|rain|storm|auto: force the weather, auto goes back to the schedule."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
		{
			USHWeatherSubsystem* Sub = Get(World);
			if (!Sub || Args.Num() == 0)
			{
				return;
			}
			const FString Name = Args[0].ToLower();
			if (Name == TEXT("clear")) { Sub->ForceWeather(ESHWeather::Clear, true); }
			else if (Name == TEXT("cloudy")) { Sub->ForceWeather(ESHWeather::Cloudy, true); }
			else if (Name == TEXT("rain")) { Sub->ForceWeather(ESHWeather::Rain, true); }
			else if (Name == TEXT("storm")) { Sub->ForceWeather(ESHWeather::Storm, true); }
			else { Sub->ForceWeather(ESHWeather::Clear, false); }
		}));

	FAutoConsoleCommandWithWorldAndArgs TimeCmd(
		TEXT("sh.Time"),
		TEXT("sh.Time <hour 0..24> [day]: set the world clock."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
		{
			USHWeatherSubsystem* Sub = Get(World);
			if (!Sub || Args.Num() == 0)
			{
				return;
			}
			const double Hour = FMath::Clamp(FCString::Atod(*Args[0]), 0.0, 23.99);
			const int32 Day = Args.Num() > 1 ? FMath::Max(1, FCString::Atoi(*Args[1])) : Sub->GetDay();
			Sub->SetWorldHours((Day - 1) * 24.0 + Hour);
		}));

	FAutoConsoleCommandWithWorldAndArgs BottlesCmd(
		TEXT("sh.Bottles"),
		TEXT("sh.Bottles [count]: wash bottles with notes onto the nearest beach."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
		{
			if (USHWeatherSubsystem* Sub = Get(World))
			{
				Sub->WashUpBottles(Args.Num() > 0 ? FMath::Clamp(FCString::Atoi(*Args[0]), 1, 5) : 1);
			}
		}));

	uint32 Hash(int32 Seed, int64 Block)
	{
		uint64 X = static_cast<uint64>(Block) * 0x9E3779B97F4A7C15ull + static_cast<uint64>(static_cast<uint32>(Seed)) * 0xBF58476D1CE4E5B9ull;
		X ^= X >> 31;
		X *= 0x94D049BB133111EBull;
		X ^= X >> 29;
		return static_cast<uint32>(X);
	}
}

// ---------------------------------------------------------------- rules

FText USHWeatherSubsystem::BottleNoteText(int32 Index)
{
	static TArray<FString> Notes;
	static bool bLoaded = false;
	if (!bLoaded)
	{
		bLoaded = true;
		FString Json;
		const FString Path = FPaths::ProjectContentDir() / TEXT("SaltHorizon/Data/BottleNotes.json");
		TSharedPtr<FJsonObject> Root;
		if (FFileHelper::LoadFileToString(Json, *Path)
			&& FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Json), Root) && Root.IsValid())
		{
			const TArray<TSharedPtr<FJsonValue>>* List = nullptr;
			if (Root->TryGetArrayField(TEXT("Notes"), List))
			{
				for (const TSharedPtr<FJsonValue>& Value : *List)
				{
					Notes.Add(Value->AsString());
				}
			}
		}
	}
	if (Notes.IsEmpty())
	{
		return NSLOCTEXT("SaltHorizonUI", "NoteSoaked", "Бумага размокла, слов не разобрать.");
	}
	return FText::FromString(Notes[FMath::Abs(Index) % Notes.Num()]);
}

bool USHWeatherSubsystem::TraceGround(UWorld* World, const FVector& Location, float& OutZ)
{
	if (!World)
	{
		return false;
	}
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHSeaFloor), false);
	for (int32 Try = 0; Try < 6; ++Try)
	{
		FHitResult Hit;
		if (!World->LineTraceSingleByChannel(Hit, FVector(Location.X, Location.Y, Location.Z + 3000.f), FVector(Location.X, Location.Y, Location.Z - 6000.f), ECC_WorldStatic, Params))
		{
			return false;
		}
		AActor* HitActor = Hit.GetActor();
		if (HitActor && (HitActor->IsA<AWaterBody>() || HitActor->IsA<AWaterZone>() || HitActor->IsA<APawn>() || HitActor->IsA<ASHPickupActor>()))
		{
			Params.AddIgnoredActor(HitActor);
			continue;
		}
		OutZ = static_cast<float>(Hit.ImpactPoint.Z);
		return true;
	}
	return false;
}

float USHWeatherSubsystem::TideRule(double Hours, float StormAmount)
{
	const double Phase = 2.0 * PI * (Hours - 3.0) / 12.0;
	return static_cast<float>(TideRangeCm * 0.5 * (1.0 + FMath::Cos(Phase))) + StormSurgeCm * FMath::Clamp(StormAmount, 0.f, 1.f);
}

namespace SHWeatherLocal
{
	/** Piecewise-linear over cloud 0, 0.3 (cloudy), 0.7 (rain), 1 (storm). */
	float Curve(float C, float A, float B, float D, float E)
	{
		C = FMath::Clamp(C, 0.f, 1.f);
		if (C < 0.3f) { return FMath::Lerp(A, B, C / 0.3f); }
		if (C < 0.7f) { return FMath::Lerp(B, D, (C - 0.3f) / 0.4f); }
		return FMath::Lerp(D, E, (C - 0.7f) / 0.3f);
	}
}

float USHWeatherSubsystem::SunScaleRule(float C) { return SHWeatherLocal::Curve(C, 1.f, 0.6f, 0.17f, 0.06f); }
float USHWeatherSubsystem::SkyLightScaleRule(float C) { return SHWeatherLocal::Curve(C, 1.f, 0.82f, 0.52f, 0.32f); }
float USHWeatherSubsystem::FogScaleRule(float C) { return SHWeatherLocal::Curve(C, 1.f, 1.8f, 4.5f, 7.f); }

ESHWeather USHWeatherSubsystem::ScheduledWeather(int32 Seed, int64 Block)
{
	const int32 Day = DayFromHours(Block * 3.0);
	const uint32 Roll = SHWeatherLocal::Hash(Seed, Block) % 100;
	if (Day <= 1)
	{
		return Roll < 70 ? ESHWeather::Clear : ESHWeather::Cloudy; // a calm first day
	}
	if (IsStormSeasonDay(Day))
	{
		return Roll < 45 ? ESHWeather::Storm : (Roll < 80 ? ESHWeather::Rain : ESHWeather::Cloudy);
	}
	return Roll < 55 ? ESHWeather::Clear : (Roll < 85 ? ESHWeather::Cloudy : ESHWeather::Rain);
}

// ---------------------------------------------------------------- subsystem

TStatId USHWeatherSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(USHWeatherSubsystem, STATGROUP_Tickables);
}

bool USHWeatherSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

void USHWeatherSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	WeatherSeed = static_cast<int32>(FMath::Rand());
	LastBlock = -1;
}

void USHWeatherSubsystem::Deinitialize()
{
	StormFX = nullptr;
	Super::Deinitialize();
}

void USHWeatherSubsystem::Tick(float DeltaTime)
{
	UWorld* World = GetWorld();
	if (!World || !World->HasBegunPlay() || World->IsPaused() || DeltaTime <= 0.f)
	{
		return;
	}
	DeltaTime = FMath::Min(DeltaTime, 0.25f);
	UpdateClock(DeltaTime);
	UpdateWeather(DeltaTime);
	UpdateTide();
	ApplyToWorld(DeltaTime);
}

ALevelSequenceActor* USHWeatherSubsystem::FindDayNight() const
{
	if (CachedDayNight.IsValid())
	{
		return CachedDayNight.Get();
	}
	UWorld* World = GetWorld();
	if (!World || World->GetTimeSeconds() < NextDayNightSearch)
	{
		return nullptr;
	}
	NextDayNightSearch = World->GetTimeSeconds() + 2.0;
	for (TActorIterator<ALevelSequenceActor> It(World); It; ++It)
	{
		const UObject* Sequence = It->GetSequence();
		if (Sequence && Sequence->GetName().Contains(TEXT("DayNight")))
		{
			CachedDayNight = *It;
			return *It;
		}
	}
	return nullptr;
}

void USHWeatherSubsystem::UpdateClock(float DeltaTime)
{
	ALevelSequenceActor* DayNight = FindDayNight();
	ULevelSequencePlayer* Player = DayNight ? DayNight->GetSequencePlayer() : nullptr;
	const double Duration = Player ? Player->GetDuration().AsSeconds() : 0.0;
	if (Player && Duration > 1.0)
	{
		SecondsPerDay = static_cast<float>(Duration);
		const double Position = Player->GetCurrentTime().AsSeconds() - Player->GetStartTime().AsSeconds();
		const float Hour = HourFromSequenceFraction(static_cast<float>(FMath::Fmod(FMath::Max(0.0, Position), Duration) / Duration));
		if (LastSequenceHour < 0.f)
		{
			// First frame with the sequence: it starts at 09:30, the clock may have been loaded.
			LastSequenceHour = Hour;
			if (!FMath::IsNearlyEqual(HourOfDay(WorldHours), Hour, 0.05f))
			{
				SetWorldHours(WorldHours);
			}
			return;
		}
		float Delta = Hour - LastSequenceHour;
		if (Delta < -12.f)
		{
			Delta += 24.f;
		}
		LastSequenceHour = Hour;
		if (Delta > 0.f && Delta < 6.f)
		{
			WorldHours += Delta;
		}
		return;
	}
	WorldHours += DeltaTime * 24.0 / FMath::Max(60.f, SecondsPerDay);
}

void USHWeatherSubsystem::SetWorldHours(double Hours)
{
	WorldHours = FMath::Max(0.0, Hours);
	LastBlock = -1;
	ALevelSequenceActor* DayNight = FindDayNight();
	ULevelSequencePlayer* Player = DayNight ? DayNight->GetSequencePlayer() : nullptr;
	if (!Player)
	{
		return;
	}
	const double Duration = Player->GetDuration().AsSeconds();
	if (Duration <= 1.0)
	{
		return;
	}
	const float Fraction = SequenceFractionFromHour(HourOfDay(WorldHours));
	const float Seconds = static_cast<float>(Player->GetStartTime().AsSeconds() + Fraction * Duration);
	Player->SetPlaybackPosition(FMovieSceneSequencePlaybackParams(Seconds, EUpdatePositionMethod::Jump));
	if (!Player->IsPlaying())
	{
		Player->Play();
	}
	LastSequenceHour = HourOfDay(WorldHours);
}

void USHWeatherSubsystem::ForceWeather(ESHWeather InWeather, bool bForce)
{
	bForced = bForce;
	ForcedWeather = InWeather;
	LastBlock = -1;
}

void USHWeatherSubsystem::UpdateWeather(float DeltaTime)
{
	const int64 Block = static_cast<int64>(FMath::FloorToDouble(WorldHours / 3.0));
	if (Block != LastBlock)
	{
		const ESHWeather Previous = Weather;
		Weather = bForced ? ForcedWeather : ScheduledWeather(WeatherSeed, Block);
		if (LastBlock >= 0 && Previous == ESHWeather::Storm && Weather != ESHWeather::Storm)
		{
			PendingBottlesTimer = 20.f; // the sea calms down, then the bottles come in
		}
		if (Previous != Weather || LastBlock < 0)
		{
			UE_LOG(LogSHWeather, Display, TEXT("Weather day %d %.1fh: %d -> %d"), GetDay(), GetHourOfDay(), static_cast<int32>(Previous), static_cast<int32>(Weather));
		}
		LastBlock = Block;
	}

	float TargetRain = 0.f;
	float TargetWind = 0.2f;
	float TargetStorm = 0.f;
	float TargetCloud = 0.f;
	switch (Weather)
	{
	case ESHWeather::Cloudy: TargetWind = 0.35f; TargetCloud = 0.3f; break;
	case ESHWeather::Rain: TargetRain = 0.6f; TargetWind = 0.5f; TargetCloud = 0.7f; break;
	case ESHWeather::Storm: TargetRain = 1.f; TargetWind = 1.f; TargetStorm = 1.f; TargetCloud = 1.f; break;
	default: break;
	}
	Cloud = FMath::FInterpConstantTo(Cloud, TargetCloud, DeltaTime, 1.f / 50.f); // the sky darkens a little ahead of the rain
	const float Ease = DeltaTime / 45.f; // about a minute and a half from clear to a downpour
	Rain = FMath::FInterpConstantTo(Rain, TargetRain, DeltaTime, 1.f / 60.f);
	Wind = FMath::FInterpConstantTo(Wind, TargetWind, DeltaTime, 1.f / 60.f);
	Storm = FMath::FInterpConstantTo(Storm, TargetStorm, DeltaTime, 1.f / 60.f);
	GroundWet = Rain > 0.05f ? FMath::Min(1.f, GroundWet + Ease * 1.5f) : FMath::Max(0.f, GroundWet - DeltaTime / 300.f);

	// Lightning in storms: a short flash every 8-20 s.
	Flash = FMath::Max(0.f, Flash - DeltaTime * 6.f);
	if (Storm > 0.7f)
	{
		LightningTimer -= DeltaTime;
		if (LightningTimer <= 0.f)
		{
			Flash = 1.f;
			LightningTimer = FMath::FRandRange(8.f, 20.f);
		}
	}

	if (PendingBottlesTimer > 0.f)
	{
		PendingBottlesTimer -= DeltaTime;
		if (PendingBottlesTimer <= 0.f)
		{
			WashUpBottles(FMath::RandRange(1, 2));
		}
	}
}

bool USHWeatherSubsystem::IsTideRising() const
{
	return TideRule(WorldHours + 0.25, 0.f) > TideRule(WorldHours, 0.f);
}

void USHWeatherSubsystem::UpdateTide()
{
	const float Target = TideRule(WorldHours, Storm);
	// Each change rebuilds the water zone: step in 2 cm, not every frame.
	if (FMath::Abs(Target - AppliedTide) < 2.f)
	{
		return;
	}
	AppliedTide = Target;
	if (UWaterSubsystem* Water = UWaterSubsystem::GetWaterSubsystem(GetWorld()))
	{
		Water->SetOceanFloodHeight(AppliedTide);
	}
}

FVector USHWeatherSubsystem::GetCurrent(const FVector& Location, float SeaDepthCm) const
{
	const float Factor = CurrentDepthFactor(SeaDepthCm);
	if (Factor <= 0.f)
	{
		return FVector::ZeroVector;
	}
	// Sets to the west in the morning, swings north-west over the day; stronger in storms.
	const float BaseYaw = 180.f + static_cast<float>((WeatherSeed % 40) - 20);
	const float Yaw = BaseYaw + 40.f * FMath::Sin(static_cast<float>(2.0 * PI * HourOfDay(WorldHours) / 24.0));
	const float Speed = (40.f + 90.f * Storm) * Factor;
	return FRotator(0.f, Yaw, 0.f).Vector() * Speed;
}

UMaterialParameterCollection* USHWeatherSubsystem::GetWeatherCollection()
{
	if (!bWeatherCollectionTried)
	{
		bWeatherCollectionTried = true;
		WeatherCollection = LoadObject<UMaterialParameterCollection>(nullptr, SHWeatherLocal::WeatherMPCPath, nullptr, LOAD_NoWarn | LOAD_Quiet);
	}
	return WeatherCollection;
}

AActor* USHWeatherSubsystem::GetStormFX()
{
	if (StormFX)
	{
		return StormFX;
	}
	if (bStormFXTried)
	{
		return nullptr;
	}
	bStormFXTried = true;
	UWorld* World = GetWorld();
	UClass* FXClass = LoadClass<AActor>(nullptr, SHWeatherLocal::StormFXPath, nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!World || !FXClass)
	{
		UE_LOG(LogSHWeather, Warning, TEXT("BP_StormFX not found: rain has no curtains or sound"));
		return nullptr;
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	StormFX = World->SpawnActor<AActor>(FXClass, FTransform::Identity, Params);
	if (StormFX)
	{
		StormFX->SetActorHiddenInGame(true);
	}
	return StormFX;
}

void USHWeatherSubsystem::ApplyToWorld(float DeltaTime)
{
	UWorld* World = GetWorld();
	if (UMaterialParameterCollection* Collection = GetWeatherCollection())
	{
		UKismetMaterialLibrary::SetScalarParameterValue(World, Collection, TEXT("RainIntensity"), Rain);
		UKismetMaterialLibrary::SetScalarParameterValue(World, Collection, TEXT("WindStrength"), Wind);
		UKismetMaterialLibrary::SetScalarParameterValue(World, Collection, TEXT("Wetness"), GroundWet);
		UKismetMaterialLibrary::SetScalarParameterValue(World, Collection, TEXT("LightningFlash"), Flash);
	}

	ApplyToSky();

	const APlayerController* PC = World->GetFirstPlayerController();
	const APawn* Pawn = PC ? PC->GetPawn() : nullptr;
	if (!Pawn || (Rain < 0.02f && !StormFX))
	{
		return;
	}
	AActor* FX = GetStormFX();
	if (!FX)
	{
		return;
	}
	const bool bShow = Rain >= 0.02f;
	FX->SetActorHiddenInGame(!bShow);
	if (bShow)
	{
		FX->SetActorLocation(Pawn->GetActorLocation());
	}
	TInlineComponentArray<UAudioComponent*> Sounds(FX);
	for (UAudioComponent* Sound : Sounds)
	{
		const bool bWind = Sound->GetName().Contains(TEXT("Wind"));
		const float Volume = bWind ? Storm : Rain;
		if (Volume > 0.02f)
		{
			if (!Sound->IsPlaying())
			{
				Sound->Play();
			}
			Sound->SetVolumeMultiplier(FMath::Clamp(Volume, 0.05f, 1.f));
		}
		else if (Sound->IsPlaying())
		{
			Sound->Stop();
		}
	}
}

void USHWeatherSubsystem::ApplyToSky()
{
	UWorld* World = GetWorld();
	if (!bSkySearched)
	{
		bSkySearched = true;
		for (TActorIterator<ADirectionalLight> It(World); It; ++It)
		{
			UDirectionalLightComponent* Light = Cast<UDirectionalLightComponent>(It->GetLightComponent());
			if (Light && Light->IsUsedAsAtmosphereSunLight() && Light->GetAtmosphereSunLightIndex() == 0)
			{
				SkySun = Light;
				break;
			}
		}
		for (TActorIterator<ASkyLight> It(World); It; ++It)
		{
			SkyLight = It->GetLightComponent();
			SkyLightBase = SkyLight.IsValid() ? SkyLight->Intensity : -1.f;
			break;
		}
		for (TActorIterator<AExponentialHeightFog> It(World); It; ++It)
		{
			SkyFog = It->GetComponent();
			FogColorBase = SkyFog.IsValid() ? SkyFog->FogInscatteringLuminance : FLinearColor::Black;
			break;
		}
	}
	if (Cloud < 0.005f && SunWritten < 0.f && FogWritten < 0.f)
	{
		return; // clear sky, nothing touched yet
	}
	// The sequence writes its clear-weather value every frame; when it did not, the last base still holds.
	if (UDirectionalLightComponent* Sun = SkySun.Get())
	{
		SunBase = FMath::IsNearlyEqual(Sun->Intensity, SunWritten) ? SunBase : Sun->Intensity;
		SunWritten = SunBase * SunScaleRule(Cloud);
		Sun->SetIntensity(SunWritten);
	}
	if (UExponentialHeightFogComponent* Fog = SkyFog.Get())
	{
		FogBase = FMath::IsNearlyEqual(Fog->FogDensity, FogWritten) ? FogBase : Fog->FogDensity;
		FogWritten = FogBase * FogScaleRule(Cloud);
		Fog->SetFogDensity(FogWritten);
		const FLinearColor StormFog(0.06f, 0.09f, 0.14f, 1.f);
		Fog->SetFogInscatteringColor(FMath::Lerp(FogColorBase, StormFog, FMath::Clamp(Cloud * 0.9f, 0.f, 1.f)));
	}
	if (USkyLightComponent* Sky = SkyLight.Get())
	{
		if (SkyLightBase >= 0.f)
		{
			Sky->SetIntensity(SkyLightBase * SkyLightScaleRule(Cloud) * (1.f + 2.5f * Flash));
		}
	}
}

int32 USHWeatherSubsystem::WashUpBottles(int32 Count)
{
	UWorld* World = GetWorld();
	const APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	const ASHCharacter* Survivor = PC ? Cast<ASHCharacter>(PC->GetPawn()) : nullptr;
	const USHInventoryComponent* Inventory = Survivor ? Survivor->GetInventory() : nullptr;
	const USHWaterSubsystem* Water = World ? World->GetSubsystem<USHWaterSubsystem>() : nullptr;
	if (!Survivor || !Inventory || !Water || !Water->HasSea())
	{
		return 0;
	}
	const FVector Origin = Survivor->GetActorLocation();
	const float SeaZ = Water->GetWaterSurfaceZ(Origin);
	UClass* Class = Inventory->PickupClass ? Inventory->PickupClass.Get() : ASHPickupActor::StaticClass();

	// The wet sand line: ground just above the water, 12-70 m from the player.
	int32 Landed = 0;
	const float StartYaw = FMath::FRandRange(0.f, 360.f);
	for (float Radius = 1200.f; Radius <= 7000.f && Landed < Count; Radius += 400.f)
	{
		for (int32 Dir = 0; Dir < 36 && Landed < Count; ++Dir)
		{
			const FVector Probe = Origin + FRotator(0.f, StartYaw + Dir * 10.f, 0.f).Vector() * Radius;
			float Ground = 0.f;
			if (!TraceGround(World, FVector(Probe.X, Probe.Y, SeaZ), Ground) || Ground < SeaZ + 5.f || Ground > SeaZ + 60.f)
			{
				continue;
			}
			const FTransform Spawn(FRotator(0.f, FMath::FRandRange(0.f, 360.f), 80.f), FVector(Probe.X, Probe.Y, Ground + 25.f));
			ASHPickupActor* Bottle = World->SpawnActorDeferred<ASHPickupActor>(Class, Spawn, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
			if (!Bottle)
			{
				continue;
			}
			Bottle->SetItem(SHWeatherLocal::BottleItem, 1);
			Bottle->FinishSpawning(Spawn);
			++Landed;
			Dir += 6; // spread them along the beach
			UE_LOG(LogSHWeather, Display, TEXT("Bottle washed up at %s"), *Spawn.GetLocation().ToString());
		}
	}
	BottlesWashedUp += Landed;
	return Landed;
}
