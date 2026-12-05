// Salt Horizon — T71 base for the small resource creatures (crab, turtle, octopus): a skeletal body playing
// single-node clips loaded from /Game/SaltHorizon/Fauna/<AssetName>/, server-side AI ticks in the subclass,
// health, drops, and two pooled effect clouds (bubbles + a coloured cloud: ink, sand, blood).
// Same shape as the T69 shark: the server moves the actor (replicated movement); every machine picks the
// looping clip from the replicated Mode and the measured speed; one-shots go out as multicasts.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "SHCreatureActor.generated.h"

class ASHCharacter;
class UAnimSequenceBase;
class UBoxComponent;
class USkeletalMeshComponent;
class USHFXPuffs;

UCLASS(Abstract)
class SALTHORIZON_API ASHCreatureActor : public AActor
{
	GENERATED_BODY()

public:
	ASHCreatureActor();

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Creature")
	float Health = 50.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Creature|Drops")
	FName DropItem;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Creature|Drops")
	int32 DropCount = 1;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Creature|Drops")
	FName ExtraDropItem;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Creature|Drops")
	int32 ExtraDropCount = 0;

	UFUNCTION(BlueprintPure, Category = "Creature")
	bool IsDead() const { return bDead; }
	UFUNCTION(BlueprintPure, Category = "Creature")
	uint8 GetMode() const { return Mode; }

	/** Spawn a creature of Class in the world of WorldContextObject (tests, placement tools, cheats). */
	UFUNCTION(BlueprintCallable, Category = "Creature", meta = (WorldContext = "WorldContextObject"))
	static ASHCreatureActor* SpawnCreature(const UObject* WorldContextObject, TSubclassOf<ASHCreatureActor> Class, FVector Location, FRotator Rotation);

	/** Debug/test: make the creature react as if a player came close (flee, ink, burrow...). */
	UFUNCTION(BlueprintCallable, Category = "Creature")
	virtual void DebugScare() {}

	virtual void Tick(float DeltaSeconds) override;
	virtual float TakeDamage(float DamageAmount, FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	// ---- for subclasses
	/** Server AI step, every ThinkInterval seconds while alive. */
	virtual void ServerThink() {}
	/** Server movement, every frame while alive. */
	virtual void ServerMove(float DeltaSeconds) {}
	/** Every machine: choose the looping clip (Mode, Speed). Not called while a one-shot plays or when dead. */
	virtual void ChooseLoop(float Speed) {}
	/** Server: hurt but alive. */
	virtual void OnHurt(AActor* Attacker) {}
	/** Every machine, from the death multicast. */
	virtual void OnDeathFX() {}
	/** Every machine: a one-shot clip started (effects that belong to it). */
	virtual void OnOneShotFX(FName Clip) {}

	void PlayLoop(FName Clip, float Rate);
	/** Server: play a one-shot on every machine. Returns the clip length (0 if missing). */
	float ServerOneShot(FName Clip);
	void SetMode(uint8 NewMode);
	UAnimSequenceBase* GetClip(FName Clip) const;
	float ClipLength(FName Clip, float Fallback) const;
	bool IsOneShotPlaying() const;
	float Now() const;
	float SurfaceZAt(const FVector& Location) const;
	bool HasSea() const;
	/** Ground (or sea floor) under Location; false if nothing within the trace. */
	bool GroundZAt(const FVector& Location, float& OutZ, float Up = 120.f, float Down = 2500.f) const;
	/** Nearest living player within Radius (bSwimmingOnly: only players in the water). */
	ASHCharacter* FindNearestPlayer(float Radius, bool bSwimmingOnly) const;
	FVector BoneOr(FName Bone, const FVector& Fallback) const;
	/** Rotate the yaw toward TargetYaw at Rate (deg/s). */
	void TurnToward(float TargetYaw, float RateDeg, float DeltaSeconds);

	UFUNCTION(NetMulticast, Unreliable)
	void MulticastCloud(FVector_NetQuantize Where, uint8 Amount, float Size);
	UFUNCTION(NetMulticast, Unreliable)
	void MulticastBubbles(FVector_NetQuantize Where, uint8 Amount);

	/** Folder and base name under /Game/SaltHorizon/Fauna/ (e.g. Crab_Mud). */
	FString AssetName;
	/** Clip suffixes to load (A_<AssetName>_<Clip>). */
	TArray<FName> ClipNames;
	float ThinkInterval = 0.25f;
	/** Seconds the corpse stays. */
	float CorpseLife = 60.f;
	/** Corpse sinks (water creatures) at this speed, cm/s; 0 stays put. */
	float CorpseSinkSpeed = 0.f;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<UBoxComponent> Collision;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USkeletalMeshComponent> Body;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHFXPuffs> Bubbles;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Components")
	TObjectPtr<USHFXPuffs> Cloud;

	UPROPERTY(Replicated)
	uint8 Mode = 0;
	bool bDead = false;
	FVector HomeLocation = FVector::ZeroVector;
	FVector Velocity = FVector::ZeroVector;
	float DeathTime = 0.f;

	/** Make the cloud effect use this material (constructor). */
	void SetCloudMaterial(const TCHAR* MaterialPath);

private:
	void LoadAssets();
	void ThinkTick();
	void SpawnDrops(FName Item, int32 Count);

	UFUNCTION(NetMulticast, Reliable)
	void MulticastOneShot(FName Clip);
	UFUNCTION(NetMulticast, Reliable)
	void MulticastDeath();

	UPROPERTY(Transient)
	TMap<FName, TObjectPtr<UAnimSequenceBase>> Clips;
	FName CurrentLoop;
	float OneShotUntil = 0.f;
	FTimerHandle ThinkTimer;
	FVector LastLocation = FVector::ZeroVector;
};
