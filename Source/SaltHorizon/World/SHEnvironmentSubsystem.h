// Salt Horizon — R1: what the weather and the sky do to the survivor.
// Daylight comes from the sun light itself (its elevation), so it follows LS_DayNightCycle whatever
// its start frame is. Rain comes from MPC_Weather.RainIntensity (set by the weather presets, R2 makes
// it change over time). Near-fire and shelter are probed around a location.

#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "SHEnvironmentSubsystem.generated.h"

class ADirectionalLight;
class UMaterialParameterCollection;

UCLASS()
class SALTHORIZON_API USHEnvironmentSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	/** 0 at night .. 1 with the sun high; from the sun's elevation. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Environment")
	float GetDaylight() const;

	/** 0..1 rain strength (MPC_Weather.RainIntensity, or the override below). */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Environment")
	float GetRain() const;

	/** Air temperature for the HUD (°C): warm days, cooler nights and rain. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Environment")
	float GetAirTemperature() const;

	/** A burning campfire within Radius (cm) of Location. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Environment")
	bool IsNearFire(const FVector& Location, float Radius = 400.f) const;

	/** Something solid above Location within 6 m (roof, canopy, palm crown): shade, and cover from rain when bRainCover. */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|Environment")
	bool IsCovered(const FVector& Location, const AActor* Ignore) const;

	/** Tests and the console (sh.Rain 0..1, <0 clears) override the weather. */
	void SetRainOverride(float Rain) { RainOverride = Rain; }

	/** Daylight for a sun pointing along SunForward (unit vector the light travels along); unit-tested. */
	static float DaylightFromSunDirection(const FVector& SunForward);

	/** Air temperature rule; unit-tested. */
	static float AirTemperatureRule(float Daylight, float Rain);

private:
	ADirectionalLight* FindSun() const;

	UMaterialParameterCollection* GetWeatherCollection() const;

	UPROPERTY(Transient)
	mutable TObjectPtr<UMaterialParameterCollection> WeatherCollection;
	mutable bool bWeatherCollectionTried = false;

	mutable TWeakObjectPtr<ADirectionalLight> CachedSun;
	mutable double NextSunSearch = -1.0;
	float RainOverride = -1.f;
};
