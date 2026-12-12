// Salt Horizon — R5: abandoned camps, the generator on the sunken «Альбатрос», the old shark «Капитан»,
// the weather station with the radio beacon, the three trials and the two endings.
// What stands where comes from Content/SaltHorizon/Data/Story.json (written by tools/ue/gen_t82_story.py
// from the real atolls and the wreck of L_IslandSlice); the progress is saved with the world.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Interaction/SHInteractable.h"
#include "Subsystems/WorldSubsystem.h"
#include "SHStorySubsystem.generated.h"

class ASHCharacter;
class ASHSharkActor;
class UStaticMeshComponent;

USTRUCT(BlueprintType)
struct FSHStoryProgress
{
	GENERATED_BODY()

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Story")
	bool bStormTrial = false;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Story")
	bool bGeneratorTrial = false;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Story")
	bool bStationTrial = false;

	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Story")
	bool bRadioRepaired = false;

	/** 0 none, 1 called for help (rescued), 2 stayed. */
	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Story")
	uint8 Ending = 0;

	/** Camps whose crate was opened (their journal pages). */
	UPROPERTY(SaveGame, VisibleAnywhere, BlueprintReadOnly, Category = "Story")
	TArray<FName> OpenedCamps;
};

UENUM()
enum class ESHStoryKind : uint8
{
	Prop,
	Camp,
	Generator,
	Radio
};

/** A story object: a prop, a camp crate (loot + journal page), the generator, the radio. */
UCLASS(NotBlueprintable)
class SALTHORIZON_API ASHStoryActor : public AActor, public ISHInteractable
{
	GENERATED_BODY()

public:
	ASHStoryActor();

	void Setup(FName InId, ESHStoryKind InKind, UStaticMesh* Mesh);
	FName GetStoryId() const { return StoryId; }
	ESHStoryKind GetKind() const { return Kind; }

	virtual FText GetInteractionPrompt_Implementation(AActor* Interactor) const override;
	virtual bool CanInteract_Implementation(AActor* Interactor) const override;
	virtual void Interact_Implementation(AActor* Interactor) override;

private:
	UPROPERTY(VisibleAnywhere, Category = "Story")
	TObjectPtr<UStaticMeshComponent> Mesh;

	FName StoryId;
	ESHStoryKind Kind = ESHStoryKind::Prop;
};

struct FSHStoryPage
{
	FName Id;
	FText Title;
	FText Text;
};

UCLASS()
class SALTHORIZON_API USHStorySubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	const FSHStoryProgress& GetProgress() const { return Progress; }
	/** Load: replaces the progress and respawns what changed (generator taken, camps opened). */
	void SetProgress(const FSHStoryProgress& InProgress);

	/** Journal pages found so far, in the order of the story. */
	TArray<FSHStoryPage> GetFoundPages() const;
	FText GetEndingText(bool bRescue) const;
	FVector GetStationLocation() const { return StationLocation; }
	ASHSharkActor* GetCaptain() const { return Captain.Get(); }

	// Called by ASHStoryActor
	FText PromptFor(const ASHStoryActor* Actor, const ASHCharacter* Survivor) const;
	void Use(ASHStoryActor* Actor, ASHCharacter* Survivor);

	/** The ending screen's choice. */
	void ChooseEnding(bool bRescue);

	/** Tests and the console (sh.Story): pass the trials, give the generator and scrap, teleport to the station. */
	void DebugCommand(const FString& What, ASHCharacter* Survivor);

private:
	void LoadStory();
	void SpawnStory();
	void SpawnCaptain();
	void Toast(ASHCharacter* Survivor, const FText& Message, float Seconds = 5.f) const;

	struct FActorSpec
	{
		FName Id;
		ESHStoryKind Kind = ESHStoryKind::Prop;
		FString Mesh;
		FVector Location = FVector::ZeroVector;
		float Yaw = 0.f;
		float Scale = 1.f;
		bool bGround = true;
		float ZOffset = 0.f;
		TMap<FName, int32> Loot;
	};

	TArray<FActorSpec> Specs;
	TArray<FSHStoryPage> Pages;
	FText RescueText;
	FText StayText;
	FVector StationLocation = FVector::ZeroVector;
	FVector CaptainLocation = FVector::ZeroVector;
	bool bLoaded = false;

	FSHStoryProgress Progress;
	TArray<TWeakObjectPtr<ASHStoryActor>> Spawned;
	TWeakObjectPtr<ASHSharkActor> Captain;
	bool bSawSeasonStorm = false;
	float CheckClock = 0.f;
};
