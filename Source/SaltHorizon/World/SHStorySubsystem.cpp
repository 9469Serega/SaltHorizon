#include "World/SHStorySubsystem.h"
#include "World/SHStoryRules.h"
#include "World/SHWeatherSubsystem.h"
#include "Fauna/SHSharkActor.h"
#include "Inventory/SHInventoryComponent.h"
#include "Player/SHCharacter.h"
#include "SaltHorizonPlayerController.h"
#include "Survival/SHSurvivalComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

DEFINE_LOG_CATEGORY_STATIC(LogSHStory, Log, All);

namespace SHStoryLocal
{
	const FName Generator(TEXT("generator"));
	const FName Scrap(TEXT("scrap"));

	FVector ReadVector(const TSharedPtr<FJsonObject>& Object, const TCHAR* Field)
	{
		const TArray<TSharedPtr<FJsonValue>>* Values = nullptr;
		FVector Out = FVector::ZeroVector;
		if (Object.IsValid() && Object->TryGetArrayField(Field, Values))
		{
			for (int32 Index = 0; Index < FMath::Min(3, Values->Num()); ++Index)
			{
				Out[Index] = (*Values)[Index]->AsNumber();
			}
		}
		return Out;
	}

	ESHStoryKind KindFrom(const FString& Kind)
	{
		if (Kind == TEXT("Camp")) { return ESHStoryKind::Camp; }
		if (Kind == TEXT("Generator")) { return ESHStoryKind::Generator; }
		if (Kind == TEXT("Radio")) { return ESHStoryKind::Radio; }
		return ESHStoryKind::Prop;
	}

	/** sh.Story trials | generator | station | captain — test and debug shortcuts. */
	FAutoConsoleCommandWithWorldAndArgs StoryCommand(
		TEXT("sh.Story"),
		TEXT("R5 story: sh.Story trials | generator | station | captain | status"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
		{
			USHStorySubsystem* Story = World ? World->GetSubsystem<USHStorySubsystem>() : nullptr;
			APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
			if (Story)
			{
				Story->DebugCommand(Args.Num() > 0 ? Args[0] : FString(TEXT("status")), PC ? Cast<ASHCharacter>(PC->GetPawn()) : nullptr);
			}
		}));
}

// ------------------------------------------------------------------------------------------- story actor

ASHStoryActor::ASHStoryActor()
{
	PrimaryActorTick.bCanEverTick = false;
	Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh"));
	RootComponent = Mesh;
	Mesh->SetCollisionProfileName(TEXT("BlockAll"));
	Mesh->SetCanEverAffectNavigation(false);
}

void ASHStoryActor::Setup(FName InId, ESHStoryKind InKind, UStaticMesh* InMesh)
{
	StoryId = InId;
	Kind = InKind;
	Mesh->SetStaticMesh(InMesh);
}

FText ASHStoryActor::GetInteractionPrompt_Implementation(AActor* Interactor) const
{
	const USHStorySubsystem* Story = GetWorld() ? GetWorld()->GetSubsystem<USHStorySubsystem>() : nullptr;
	return Story ? Story->PromptFor(this, Cast<ASHCharacter>(Interactor)) : FText::GetEmpty();
}

bool ASHStoryActor::CanInteract_Implementation(AActor* Interactor) const
{
	return Kind != ESHStoryKind::Prop && Interactor
		&& FVector::DistSquared(Interactor->GetActorLocation(), GetActorLocation()) < FMath::Square(450.f);
}

void ASHStoryActor::Interact_Implementation(AActor* Interactor)
{
	USHStorySubsystem* Story = GetWorld() ? GetWorld()->GetSubsystem<USHStorySubsystem>() : nullptr;
	if (Story && CanInteract_Implementation(Interactor))
	{
		Story->Use(this, Cast<ASHCharacter>(Interactor));
	}
}

// ------------------------------------------------------------------------------------------- subsystem

bool USHStorySubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	return Super::ShouldCreateSubsystem(Outer);
}

bool USHStorySubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TStatId USHStorySubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(USHStorySubsystem, STATGROUP_Tickables);
}

void USHStorySubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	if (InWorld.GetMapName().Contains(TEXT("MainMenu")))
	{
		return;
	}
	LoadStory();
	SpawnStory();
	SpawnCaptain();
}

void USHStorySubsystem::LoadStory()
{
	if (bLoaded)
	{
		return;
	}
	bLoaded = true;
	FString Json;
	const FString Path = FPaths::ProjectContentDir() / TEXT("SaltHorizon/Data/Story.json");
	TSharedPtr<FJsonObject> Root;
	if (!FFileHelper::LoadFileToString(Json, *Path)
		|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Json), Root) || !Root.IsValid())
	{
		UE_LOG(LogSHStory, Warning, TEXT("Story.json missing or broken: %s"), *Path);
		return;
	}
	StationLocation = SHStoryLocal::ReadVector(Root, TEXT("Station"));
	CaptainLocation = SHStoryLocal::ReadVector(Root, TEXT("Captain"));
	RescueText = FText::FromString(Root->GetStringField(TEXT("EndingRescue")));
	StayText = FText::FromString(Root->GetStringField(TEXT("EndingStay")));

	const TArray<TSharedPtr<FJsonValue>>* Actors = nullptr;
	if (Root->TryGetArrayField(TEXT("Actors"), Actors))
	{
		for (const TSharedPtr<FJsonValue>& Value : *Actors)
		{
			const TSharedPtr<FJsonObject> Object = Value->AsObject();
			if (!Object.IsValid())
			{
				continue;
			}
			FActorSpec Spec;
			Spec.Id = FName(*Object->GetStringField(TEXT("Id")));
			Spec.Kind = SHStoryLocal::KindFrom(Object->GetStringField(TEXT("Kind")));
			Spec.Mesh = Object->GetStringField(TEXT("Mesh"));
			Spec.Location = SHStoryLocal::ReadVector(Object, TEXT("Location"));
			Object->TryGetNumberField(TEXT("Yaw"), Spec.Yaw);
			Object->TryGetNumberField(TEXT("Scale"), Spec.Scale);
			Object->TryGetBoolField(TEXT("Ground"), Spec.bGround);
			Object->TryGetNumberField(TEXT("ZOffset"), Spec.ZOffset);
			const TSharedPtr<FJsonObject>* Loot = nullptr;
			if (Object->TryGetObjectField(TEXT("Loot"), Loot))
			{
				for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : (*Loot)->Values)
				{
					Spec.Loot.Add(FName(*Pair.Key), FMath::Max(0, static_cast<int32>(Pair.Value->AsNumber())));
				}
			}
			FString Title, Text;
			if (Object->TryGetStringField(TEXT("PageTitle"), Title) && Object->TryGetStringField(TEXT("Page"), Text))
			{
				Pages.Add({ Spec.Id, FText::FromString(Title), FText::FromString(Text) });
			}
			Specs.Add(MoveTemp(Spec));
		}
	}
	UE_LOG(LogSHStory, Display, TEXT("Story: %d objects, %d pages"), Specs.Num(), Pages.Num());
}

void USHStorySubsystem::SpawnStory()
{
	UWorld* World = GetWorld();
	if (!World)
	{
		return;
	}
	for (const TWeakObjectPtr<ASHStoryActor>& Old : Spawned)
	{
		if (Old.IsValid())
		{
			Old->Destroy();
		}
	}
	Spawned.Reset();
	for (const FActorSpec& Spec : Specs)
	{
		if (Spec.Kind == ESHStoryKind::Generator && Progress.bGeneratorTrial)
		{
			continue; // already raised from the wreck
		}
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *Spec.Mesh);
		if (!Mesh)
		{
			UE_LOG(LogSHStory, Warning, TEXT("Story: no mesh %s for %s"), *Spec.Mesh, *Spec.Id.ToString());
			continue;
		}
		FVector Location = Spec.Location;
		float GroundZ = 0.f;
		if (Spec.bGround && USHWeatherSubsystem::TraceGround(World, FVector(Location.X, Location.Y, 0.f), GroundZ))
		{
			Location.Z = GroundZ;
		}
		Location.Z += Spec.ZOffset;
		const FTransform Xf(FRotator(0.f, Spec.Yaw, 0.f), Location, FVector(Spec.Scale));
		ASHStoryActor* Actor = World->SpawnActorDeferred<ASHStoryActor>(ASHStoryActor::StaticClass(), Xf, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
		if (!Actor)
		{
			continue;
		}
		Actor->Setup(Spec.Id, Spec.Kind, Mesh);
		Actor->FinishSpawning(Xf);
		Spawned.Add(Actor);
	}
}

void USHStorySubsystem::SpawnCaptain()
{
	UWorld* World = GetWorld();
	if (!World || CaptainLocation.IsZero() || Captain.IsValid())
	{
		return;
	}
	const FTransform Xf(FRotator::ZeroRotator, CaptainLocation, FVector(1.4f));
	ASHSharkActor* Shark = World->SpawnActorDeferred<ASHSharkActor>(ASHSharkActor::StaticClass(), Xf, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	if (!Shark)
	{
		return;
	}
	// The old shark: bigger, tougher, keeps to the outer ring in front of the station atoll.
	Shark->Health = 900.f;
	Shark->AttackDamage = 45.f;
	Shark->DetectionRadius = 3000.f;
	Shark->PatrolRadius = 3500.f;
	Shark->ChaseSpeed = 600.f;
	Shark->DropCount = 8;
	Shark->Tags.Add(FName(TEXT("Captain")));
	Shark->FinishSpawning(Xf);
	Captain = Shark;
}

void USHStorySubsystem::SetProgress(const FSHStoryProgress& InProgress)
{
	Progress = InProgress;
	bSawSeasonStorm = false;
	SpawnStory();
}

TArray<FSHStoryPage> USHStorySubsystem::GetFoundPages() const
{
	TArray<FSHStoryPage> Found;
	for (const FSHStoryPage& Page : Pages)
	{
		if (Progress.OpenedCamps.Contains(Page.Id))
		{
			Found.Add(Page);
		}
	}
	return Found;
}

FText USHStorySubsystem::GetEndingText(bool bRescue) const
{
	return bRescue ? RescueText : StayText;
}

void USHStorySubsystem::Toast(ASHCharacter* Survivor, const FText& Message, float Seconds) const
{
	if (ASaltHorizonPlayerController* PC = Survivor ? Cast<ASaltHorizonPlayerController>(Survivor->GetController()) : nullptr)
	{
		PC->ShowToast(Message, Seconds);
	}
}

void USHStorySubsystem::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	CheckClock += DeltaTime;
	if (CheckClock < 1.f)
	{
		return;
	}
	CheckClock = 0.f;
	UWorld* World = GetWorld();
	APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	ASHCharacter* Survivor = PC ? Cast<ASHCharacter>(PC->GetPawn()) : nullptr;
	const USHWeatherSubsystem* Weather = World ? World->GetSubsystem<USHWeatherSubsystem>() : nullptr;
	if (!Survivor || !Weather || !Survivor->GetSurvival())
	{
		return;
	}
	const bool bAlive = !Survivor->GetSurvival()->IsDead();

	// Trial 1: a storm of the storm season, ridden out.
	const bool bSeason = USHWeatherSubsystem::IsStormSeasonDay(Weather->GetDay());
	if (!Progress.bStormTrial)
	{
		if (bSeason && Weather->GetStormAmount() > 0.7f)
		{
			bSawSeasonStorm = true;
		}
		if (SHStoryRules::StormRiddenOut(bSawSeasonStorm, Weather->GetStormAmount(), bSeason, bAlive))
		{
			Progress.bStormTrial = true;
			Toast(Survivor, NSLOCTEXT("SaltHorizonUI", "TrialStorm", "Испытание пройдено: вы пережили шторм сезона штормов."), 7.f);
		}
	}
	if (!bAlive)
	{
		bSawSeasonStorm = false;
	}

	// Trial 3: past the old shark, at the weather station.
	if (!Progress.bStationTrial && !StationLocation.IsZero()
		&& FVector::DistSquared2D(Survivor->GetActorLocation(), StationLocation) < FMath::Square(SHStoryRules::StationRadius))
	{
		Progress.bStationTrial = true;
		Toast(Survivor, NSLOCTEXT("SaltHorizonUI", "TrialStation", "Испытание пройдено: вы добрались до метеостанции мимо «Капитана»."), 7.f);
	}
}

FText USHStorySubsystem::PromptFor(const ASHStoryActor* Actor, const ASHCharacter* Survivor) const
{
	if (!Actor)
	{
		return FText::GetEmpty();
	}
	switch (Actor->GetKind())
	{
	case ESHStoryKind::Camp:
		return Progress.OpenedCamps.Contains(Actor->GetStoryId())
			? NSLOCTEXT("SaltHorizonUI", "CampEmpty", "Ящик пуст")
			: NSLOCTEXT("SaltHorizonUI", "CampOpen", "E — открыть ящик");
	case ESHStoryKind::Generator:
		return NSLOCTEXT("SaltHorizonUI", "GeneratorTake", "E — отвязать генератор «Альбатроса»");
	case ESHStoryKind::Radio:
		if (Progress.bRadioRepaired)
		{
			return NSLOCTEXT("SaltHorizonUI", "RadioUse", "E — радиомаяк");
		}
		return FText::Format(NSLOCTEXT("SaltHorizonUI", "RadioRepair", "E — чинить радиомаяк (генератор, металлолом ×{0})"), FText::AsNumber(SHStoryRules::RadioScrap));
	default:
		return FText::GetEmpty();
	}
}

void USHStorySubsystem::Use(ASHStoryActor* Actor, ASHCharacter* Survivor)
{
	USHInventoryComponent* Inventory = Survivor ? Survivor->GetInventory() : nullptr;
	if (!Actor || !Inventory)
	{
		return;
	}
	const FName Id = Actor->GetStoryId();
	switch (Actor->GetKind())
	{
	case ESHStoryKind::Camp:
	{
		if (Progress.OpenedCamps.Contains(Id))
		{
			return;
		}
		Progress.OpenedCamps.Add(Id);
		for (const FActorSpec& Spec : Specs)
		{
			if (Spec.Id != Id)
			{
				continue;
			}
			for (const TPair<FName, int32>& Loot : Spec.Loot)
			{
				const int32 Left = Inventory->AddItem(Loot.Key, Loot.Value);
				if (Left > 0)
				{
					Inventory->SpawnPickup(Loot.Key, Left);
				}
			}
		}
		for (const FSHStoryPage& Page : Pages)
		{
			if (Page.Id == Id)
			{
				Toast(Survivor, FText::Format(NSLOCTEXT("SaltHorizonUI", "CampPage", "В ящике запись: «{0}». Она теперь в дневнике (J)."), Page.Title), 7.f);
			}
		}
		return;
	}
	case ESHStoryKind::Generator:
	{
		const int32 Left = Inventory->AddItem(SHStoryLocal::Generator, 1);
		if (Left > 0)
		{
			Toast(Survivor, NSLOCTEXT("SaltHorizonUI", "GeneratorFull", "Нет места для генератора"));
			return;
		}
		Progress.bGeneratorTrial = true;
		Actor->Destroy();
		Toast(Survivor, NSLOCTEXT("SaltHorizonUI", "TrialGenerator", "Испытание пройдено: генератор «Альбатроса» поднят со дна."), 7.f);
		return;
	}
	case ESHStoryKind::Radio:
	{
		ASaltHorizonPlayerController* PC = Cast<ASaltHorizonPlayerController>(Survivor->GetController());
		const SHStoryRules::ERadioCheck Check = SHStoryRules::CheckRadio(Progress.bRadioRepaired, Progress.bStormTrial,
			Inventory->CountItem(SHStoryLocal::Generator) > 0, Inventory->CountItem(SHStoryLocal::Scrap));
		switch (Check)
		{
		case SHStoryRules::ERadioCheck::NeedGenerator:
			Toast(Survivor, NSLOCTEXT("SaltHorizonUI", "RadioNoGen", "Радио мертво: нужен генератор. Говорят, «Альбатрос» вёз генераторы в корме."));
			return;
		case SHStoryRules::ERadioCheck::NeedScrap:
			Toast(Survivor, FText::Format(NSLOCTEXT("SaltHorizonUI", "RadioNoScrap", "Не хватает металлолома для проводки: нужно {0}."), FText::AsNumber(SHStoryRules::RadioScrap)));
			return;
		case SHStoryRules::ERadioCheck::NeedStorm:
			Toast(Survivor, NSLOCTEXT("SaltHorizonUI", "RadioNoStorm", "Мачту надо крепить так, чтобы её не сорвало. Сначала переживите шторм сезона штормов — увидите, где слабые места."), 7.f);
			return;
		case SHStoryRules::ERadioCheck::Ready:
			Inventory->RemoveItem(SHStoryLocal::Generator, 1);
			Inventory->RemoveItem(SHStoryLocal::Scrap, SHStoryRules::RadioScrap);
			Progress.bRadioRepaired = true;
			break;
		default:
			break;
		}
		if (PC)
		{
			PC->OpenEndingChoice();
		}
		return;
	}
	default:
		return;
	}
}

void USHStorySubsystem::ChooseEnding(bool bRescue)
{
	Progress.Ending = bRescue ? 1 : 2;
}

void USHStorySubsystem::DebugCommand(const FString& What, ASHCharacter* Survivor)
{
	USHInventoryComponent* Inventory = Survivor ? Survivor->GetInventory() : nullptr;
	if (What == TEXT("trials"))
	{
		Progress.bStormTrial = Progress.bGeneratorTrial = Progress.bStationTrial = true;
	}
	else if (What == TEXT("generator") && Inventory)
	{
		Inventory->AddItem(SHStoryLocal::Generator, 1);
		Inventory->AddItem(SHStoryLocal::Scrap, SHStoryRules::RadioScrap);
	}
	else if (What == TEXT("station") && Survivor && !StationLocation.IsZero())
	{
		float GroundZ = 0.f;
		USHWeatherSubsystem::TraceGround(GetWorld(), FVector(StationLocation.X + 300.f, StationLocation.Y, 0.f), GroundZ);
		Survivor->SetActorLocation(FVector(StationLocation.X + 300.f, StationLocation.Y, GroundZ + 100.f), false, nullptr, ETeleportType::TeleportPhysics);
	}
	UE_LOG(LogSHStory, Display, TEXT("SHSTORY storm %d generator %d station %d radio %d ending %d camps %d captain %d"),
		Progress.bStormTrial, Progress.bGeneratorTrial, Progress.bStationTrial, Progress.bRadioRepaired, Progress.Ending,
		Progress.OpenedCamps.Num(), Captain.IsValid() ? 1 : 0);
}
