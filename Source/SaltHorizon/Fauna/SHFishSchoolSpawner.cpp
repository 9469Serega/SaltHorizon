#include "Fauna/SHFishSchoolSpawner.h"

#include "Components/SceneComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Fauna/SHFishActor.h"
#include "Fauna/SHFishSpawnerRules.h"
#include "World/SHWaterSubsystem.h"

ASHFishSchoolSpawner::ASHFishSchoolSpawner()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetHidden(true);
}

void ASHFishSchoolSpawner::BeginPlay()
{
	Super::BeginPlay();
	if (!HasAuthority() || !GetWorld()
		|| !FSHFishSpawnerRules::IsSafeSettings(DesiredPopulation, SpawnBudgetPerCheck, SchoolRadiusCm,
			MinDepthCm, MaxDepthCm, PopulationCheckIntervalSeconds))
	{
		return;
	}

	for (const TSubclassOf<ASHFishActor>& FishClass : FishClasses)
	{
		UClass* Class = FishClass.Get();
		if (Class && Class->IsChildOf(ASHFishActor::StaticClass()) && !Class->HasAnyClassFlags(CLASS_Abstract))
		{
			ValidFishClasses.Add(FishClass);
		}
	}
	if (ValidFishClasses.IsEmpty())
	{
		return;
	}

	MaintainPopulation();
	GetWorld()->GetTimerManager().SetTimer(
		PopulationCheckTimer, this, &ASHFishSchoolSpawner::MaintainPopulation,
		PopulationCheckIntervalSeconds, true);
}

void ASHFishSchoolSpawner::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (UWorld* World = GetWorld())
	{
		World->GetTimerManager().ClearTimer(PopulationCheckTimer);
	}
	DestroyOwnedFish();
	Super::EndPlay(EndPlayReason);
}

void ASHFishSchoolSpawner::MaintainPopulation()
{
	UWorld* World = GetWorld();
	const USHWaterSubsystem* Water = World ? World->GetSubsystem<USHWaterSubsystem>() : nullptr;
	if (!HasAuthority() || !World || !Water || !Water->HasSea() || DesiredPopulation == 0)
	{
		return;
	}

	int32 CurrentPopulation = 0;
	for (TActorIterator<ASHFishActor> It(World); It; ++It)
	{
		if (IsValid(*It) && !It->IsActorBeingDestroyed() && It->GetOwner() == this)
		{
			++CurrentPopulation;
		}
	}

	const int32 SpawnCount = FSHFishSpawnerRules::GetSpawnCount(CurrentPopulation, DesiredPopulation, SpawnBudgetPerCheck);
	const float SurfaceZ = Water->GetWaterSurfaceZ(GetActorLocation());
	for (int32 SpawnIndex = 0; SpawnIndex < SpawnCount; ++SpawnIndex)
	{
		const TSubclassOf<ASHFishActor>& FishClass = ValidFishClasses[FMath::RandRange(0, ValidFishClasses.Num() - 1)];
		const FVector2D Offset = FMath::RandPointInCircle(SchoolRadiusCm);
		const float DepthCm = FMath::FRandRange(MinDepthCm, MaxDepthCm);
		const FVector SpawnLocation = FSHFishSpawnerRules::MakeSpawnLocation(GetActorLocation(), Offset, SurfaceZ, DepthCm);
		const FTransform SpawnTransform(FRotator(0.f, FMath::FRandRange(0.f, 360.f), 0.f), SpawnLocation);

		ASHFishActor* Fish = World->SpawnActorDeferred<ASHFishActor>(
			FishClass, SpawnTransform, this, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
		if (!Fish)
		{
			continue;
		}

		Fish->MinDepth = MinDepthCm;
		Fish->MaxDepth = MaxDepthCm;
		Fish->FinishSpawning(SpawnTransform);
	}
}

void ASHFishSchoolSpawner::DestroyOwnedFish()
{
	if (!HasAuthority())
	{
		return;
	}

	UWorld* World = GetWorld();
	if (!World)
	{
		return;
	}

	for (TActorIterator<ASHFishActor> It(World); It; ++It)
	{
		if (IsValid(*It) && It->GetOwner() == this)
		{
			It->Destroy();
		}
	}
}
