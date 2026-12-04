#include "World/SHWaterSubsystem.h"
#include "Components/SceneComponent.h"
#include "Engine/World.h"

float USHWaterSubsystem::GetWaterSurfaceZ(const FVector& Location) const
{
	return bHasSea ? SeaLevelZ : NoWaterZ;
}

float USHWaterSubsystem::GetWaveSurfaceZ(const FVector& Location) const
{
	if (!bHasSea)
	{
		return NoWaterZ;
	}
	const float TimeSeconds = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.f;
	return SeaLevelZ + EvaluateWaveOffset(Location, TimeSeconds);
}

float USHWaterSubsystem::EvaluateWaveOffset(const FVector& Location, float TimeSeconds)
{
	const float X = Location.X;
	const float Y = Location.Y;
	const float WaveA = FMath::Sin((X + Y * 0.62f) * 0.0045f + TimeSeconds * 1.1f) * 9.f;
	const float WaveB = FMath::Sin((X * -0.54f + Y) * 0.006f + TimeSeconds * 0.73f) * 5.f;
	const float WaveC = FMath::Sin((X + Y * -0.28f) * 0.011f - TimeSeconds * 1.6f) * 1.5f;
	return WaveA + WaveB + WaveC;
}

void USHWaterSubsystem::SetSeaLevel(float InSeaLevelZ)
{
	SeaLevelZ = InSeaLevelZ;
	bHasSea = true;
}

void USHWaterSubsystem::ClearSeaLevel()
{
	bHasSea = false;
}

ASHOceanLevel::ASHOceanLevel()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetHidden(true);
	bNetLoadOnClient = true;
}

void ASHOceanLevel::BeginPlay()
{
	Super::BeginPlay();
	if (USHWaterSubsystem* Water = GetWorld()->GetSubsystem<USHWaterSubsystem>())
	{
		Water->SetSeaLevel(GetActorLocation().Z);
	}
}

void ASHOceanLevel::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (UWorld* World = GetWorld())
	{
		if (USHWaterSubsystem* Water = World->GetSubsystem<USHWaterSubsystem>())
		{
			Water->ClearSeaLevel();
		}
	}
	Super::EndPlay(EndPlayReason);
}
