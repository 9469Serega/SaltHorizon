// Salt Horizon — R2: the world clock, tides, sea currents and the weather.
// The clock follows the day/night level sequence (LS_DayNightCycle, 20 min a day, starts at 09:30)
// and counts days; without a sequence (tests) it runs on its own. Tides lift the Water plugin ocean
// with UWaterSubsystem::SetOceanFloodHeight (low water at 09:00 and 21:00). The weather changes every
// three hours; every tenth day starts a two-day storm season. It drives MPC_Weather (rain, wind, wet
// ground, lightning) and BP_StormFX (rain curtains and sound) around the player. After a storm the
// sea washes bottles with notes onto the beach.

#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "SHWeatherSubsystem.generated.h"

class AActor;
class ALevelSequenceActor;
class UMaterialParameterCollection;

UENUM(BlueprintType)
enum class ESHWeather : uint8
{
	Clear,
	Cloudy,
	Rain,
	Storm
};

UCLASS()
class SALTHORIZON_API USHWeatherSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;

	// --- Clock ------------------------------------------------------------------------------------

	/** Hours since the start of day 1 (a new game starts at 9.5: day 1, 09:30). */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|World")
	double GetWorldHours() const { return WorldHours; }

	/** 1-based day number. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|World")
	int32 GetDay() const { return DayFromHours(WorldHours); }

	/** 0..24 hour of the day. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|World")
	float GetHourOfDay() const { return HourOfDay(WorldHours); }

	/** Sets the clock (load, console): moves the day/night sequence to that hour. */
	void SetWorldHours(double Hours);

	// --- Tide and currents ----------------------------------------------------------------------

	/** Current tide above low water, cm. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|World")
	float GetTide() const { return AppliedTide; }

	/** True while the water rises. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|World")
	bool IsTideRising() const;

	/** Sea current at Location, cm/s (zero in the shallows of the lagoon and the reef flat). */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|World")
	FVector GetCurrent(const FVector& Location, float SeaDepthCm) const;

	// --- Weather ----------------------------------------------------------------------------------

	UFUNCTION(BlueprintPure, Category = "Salt Horizon|World")
	ESHWeather GetWeather() const { return Weather; }

	/** 0..1, eased toward the weather's target. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|World")
	float GetRain() const { return Rain; }

	UFUNCTION(BlueprintPure, Category = "Salt Horizon|World")
	float GetStormAmount() const { return Storm; }

	/** 0 clear .. 1 storm sky. */
	float GetCloud() const { return Cloud; }

	/** How much of the clear-sky sun, sky light and fog the weather leaves (unit-tested). */
	static float SunScaleRule(float CloudAmount);
	static float SkyLightScaleRule(float CloudAmount);
	static float FogScaleRule(float CloudAmount);

	UFUNCTION(BlueprintPure, Category = "Salt Horizon|World")
	bool IsStormSeason() const { return IsStormSeasonDay(GetDay()); }

	/** Console/tests: force a weather; bForce = false goes back to the schedule. */
	void ForceWeather(ESHWeather InWeather, bool bForce);

	int32 GetWeatherSeed() const { return WeatherSeed; }
	void SetWeatherSeed(int32 Seed) { WeatherSeed = Seed; }

	/** Bottles washed ashore so far (for the smoke test). */
	int32 GetBottlesWashedUp() const { return BottlesWashedUp; }

	/** Washes Count bottles with notes onto the beach nearest to the player. Returns how many landed. */
	int32 WashUpBottles(int32 Count);

	/** Text of the Index-th bottle note (Content/SaltHorizon/Data/BottleNotes.json, wraps around). */
	static FText BottleNoteText(int32 Index);

	/** Ground (sea floor or land) under Location, skipping water bodies, pawns and pickups. False when nothing is below. */
	static bool TraceGround(UWorld* World, const FVector& Location, float& OutZ);

	// --- Rules, unit-tested -----------------------------------------------------------------------

	static constexpr double StartHours = 9.5;
	static constexpr float TideRangeCm = 80.f;
	static constexpr float StormSurgeCm = 25.f;

	static int32 DayFromHours(double Hours) { return static_cast<int32>(FMath::FloorToDouble(FMath::Max(0.0, Hours) / 24.0)) + 1; }
	static float HourOfDay(double Hours) { return static_cast<float>(FMath::Fmod(FMath::Max(0.0, Hours), 24.0)); }
	/** Tide above low water, cm: high water at 03:00 and 15:00, plus a surge in storms. */
	static float TideRule(double Hours, float StormAmount);
	/** Days 9-10, 19-20, ... are the storm season. */
	static bool IsStormSeasonDay(int32 Day) { return Day >= 9 && ((Day - 1) % 10) >= 8; }
	/** The weather of the three-hour block Block (deterministic from the seed). */
	static ESHWeather ScheduledWeather(int32 Seed, int64 Block);
	/** Current speed factor from the sea depth: none in the shallows, full beyond 8 m. */
	static float CurrentDepthFactor(float SeaDepthCm) { return FMath::Clamp((SeaDepthCm - 250.f) / 550.f, 0.f, 1.f); }
	/** Sequence position (0..1, 0 = 09:30) for an hour of the day, and back. */
	static float SequenceFractionFromHour(float Hour) { return static_cast<float>(FMath::Fmod(Hour - StartHours + 48.0, 24.0) / 24.0); }
	static float HourFromSequenceFraction(float Fraction) { return static_cast<float>(FMath::Fmod(StartHours + 24.0 * Fraction, 24.0)); }

protected:
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Deinitialize() override;

private:
	void UpdateClock(float DeltaTime);
	void UpdateWeather(float DeltaTime);
	void UpdateTide();
	void ApplyToWorld(float DeltaTime);
	void ApplyToSky();
	ALevelSequenceActor* FindDayNight() const;
	UMaterialParameterCollection* GetWeatherCollection();
	AActor* GetStormFX();

	double WorldHours = StartHours;
	float LastSequenceHour = -1.f;
	float SecondsPerDay = 1200.f;

	int32 WeatherSeed = 1;
	ESHWeather Weather = ESHWeather::Clear;
	ESHWeather ForcedWeather = ESHWeather::Clear;
	bool bForced = false;
	int64 LastBlock = -1;
	float Rain = 0.f;
	float Wind = 0.2f;
	float Storm = 0.f;
	float Cloud = 0.f;
	float GroundWet = 0.f;
	float LightningTimer = 6.f;
	float Flash = 0.f;

	float AppliedTide = 0.f;
	float TideFallbackTimer = 0.f;

	float PendingBottlesTimer = -1.f;
	int32 BottlesWashedUp = 0;

	mutable TWeakObjectPtr<ALevelSequenceActor> CachedDayNight;
	mutable double NextDayNightSearch = -1.0;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialParameterCollection> WeatherCollection;
	bool bWeatherCollectionTried = false;

	/** Sky actors and their clear-weather values (the day/night sequence rewrites sun and fog every frame). */
	TWeakObjectPtr<class UDirectionalLightComponent> SkySun;
	TWeakObjectPtr<class USkyLightComponent> SkyLight;
	TWeakObjectPtr<class UExponentialHeightFogComponent> SkyFog;
	bool bSkySearched = false;
	float SunBase = -1.f, SunWritten = -1.f;
	float FogBase = -1.f, FogWritten = -1.f;
	float SkyLightBase = -1.f;
	FLinearColor FogColorBase = FLinearColor::Black;

	UPROPERTY(Transient)
	TObjectPtr<AActor> StormFX;
	bool bStormFXTried = false;
};
