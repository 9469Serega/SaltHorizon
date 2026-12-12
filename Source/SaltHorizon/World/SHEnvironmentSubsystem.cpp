// Salt Horizon — R1 environment probe: daylight, rain, air temperature, fire and cover.

#include "World/SHEnvironmentSubsystem.h"

#include "Building/SHBuildable.h"
#include "Building/SHRaft.h"
#include "Components/DirectionalLightComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialParameterCollection.h"

namespace SHEnvironmentLocal
{
	const TCHAR* WeatherMPCPath = TEXT("/Game/SaltHorizon/Sky/MPC_Weather.MPC_Weather");
	const FName CampfirePiece(TEXT("campfire"));

	FAutoConsoleCommandWithWorldAndArgs RainCmd(
		TEXT("sh.Rain"),
		TEXT("sh.Rain <0..1>: force the rain strength the survival rules see; a negative value goes back to the weather."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
		{
			if (USHEnvironmentSubsystem* Env = World ? World->GetSubsystem<USHEnvironmentSubsystem>() : nullptr)
			{
				Env->SetRainOverride(Args.Num() > 0 ? FCString::Atof(*Args[0]) : -1.f);
			}
		}));
}

float USHEnvironmentSubsystem::DaylightFromSunDirection(const FVector& SunForward)
{
	// The light travels along SunForward: a sun above the horizon points down (negative Z).
	const float Elevation = -SunForward.GetSafeNormal().Z;
	// Twilight from -3° to +12° elevation, full day above that.
	return FMath::Clamp((Elevation + 0.05f) / 0.26f, 0.f, 1.f);
}

float USHEnvironmentSubsystem::AirTemperatureRule(float Daylight, float Rain)
{
	return 24.f + 7.f * FMath::Clamp(Daylight, 0.f, 1.f) - 3.5f * FMath::Clamp(Rain, 0.f, 1.f);
}

ADirectionalLight* USHEnvironmentSubsystem::FindSun() const
{
	if (CachedSun.IsValid())
	{
		return CachedSun.Get();
	}
	UWorld* World = GetWorld();
	if (!World || World->GetTimeSeconds() < NextSunSearch)
	{
		return nullptr;
	}
	NextSunSearch = World->GetTimeSeconds() + 2.0;
	ADirectionalLight* Best = nullptr;
	for (TActorIterator<ADirectionalLight> It(World); It; ++It)
	{
		const UDirectionalLightComponent* Light = Cast<UDirectionalLightComponent>(It->GetLightComponent());
		if (!Light)
		{
			continue;
		}
		if (Light->IsUsedAsAtmosphereSunLight() && Light->GetAtmosphereSunLightIndex() == 0)
		{
			Best = *It;
			break;
		}
		if (!Best)
		{
			Best = *It;
		}
	}
	CachedSun = Best;
	return Best;
}

float USHEnvironmentSubsystem::GetDaylight() const
{
	if (const ADirectionalLight* Sun = FindSun())
	{
		return DaylightFromSunDirection(Sun->GetActorForwardVector());
	}
	return 1.f;
}

float USHEnvironmentSubsystem::GetRain() const
{
	if (RainOverride >= 0.f)
	{
		return FMath::Clamp(RainOverride, 0.f, 1.f);
	}
	UWorld* World = GetWorld();
	UMaterialParameterCollection* Weather = GetWeatherCollection();
	if (!World || !Weather)
	{
		return 0.f;
	}
	return FMath::Clamp(UKismetMaterialLibrary::GetScalarParameterValue(World, Weather, TEXT("RainIntensity")), 0.f, 1.f);
}

UMaterialParameterCollection* USHEnvironmentSubsystem::GetWeatherCollection() const
{
	// Loaded once: a missing asset must not trigger a blocking load every call.
	if (!bWeatherCollectionTried)
	{
		bWeatherCollectionTried = true;
		WeatherCollection = LoadObject<UMaterialParameterCollection>(nullptr, SHEnvironmentLocal::WeatherMPCPath, nullptr, LOAD_NoWarn | LOAD_Quiet);
	}
	return WeatherCollection;
}

float USHEnvironmentSubsystem::GetAirTemperature() const
{
	return AirTemperatureRule(GetDaylight(), GetRain());
}

bool USHEnvironmentSubsystem::IsNearFire(const FVector& Location, float Radius) const
{
	UWorld* World = GetWorld();
	if (!World)
	{
		return false;
	}
	const float RadiusSq = Radius * Radius;
	for (TActorIterator<ASHBuildable> It(World); It; ++It)
	{
		if (It->IsWarmFire() && FVector::DistSquared(It->GetActorLocation(), Location) <= RadiusSq)
		{
			return true;
		}
	}
	// A campfire built on a raft deck.
	for (TActorIterator<ASHRaft> It(World); It; ++It)
	{
		if (FVector::DistSquared(It->GetActorLocation(), Location) > FMath::Square(Radius + 1500.f))
		{
			continue;
		}
		for (const FSHRaftPiece& RaftPiece : It->GetPieces())
		{
			if (RaftPiece.Piece == SHEnvironmentLocal::CampfirePiece
				&& FVector::DistSquared((It->PieceTransform(RaftPiece) * It->GetActorTransform()).GetLocation(), Location) <= RadiusSq)
			{
				return true;
			}
		}
	}
	return false;
}

bool USHEnvironmentSubsystem::IsCovered(const FVector& Location, const AActor* Ignore) const
{
	UWorld* World = GetWorld();
	if (!World)
	{
		return false;
	}
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHCoverProbe), true, Ignore);
	FHitResult Hit;
	return World->LineTraceSingleByChannel(Hit, Location + FVector(0.f, 0.f, 20.f), Location + FVector(0.f, 0.f, 600.f), ECC_Visibility, Params);
}
