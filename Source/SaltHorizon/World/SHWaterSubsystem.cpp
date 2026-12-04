#include "World/SHWaterSubsystem.h"
#include "Components/SceneComponent.h"
#include "Engine/World.h"

float USHWaterSubsystem::GetWaterSurfaceZ(const FVector& Location) const
{
	return bHasSea ? SeaLevelZ : NoWaterZ;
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
