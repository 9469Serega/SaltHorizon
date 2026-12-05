// Salt Horizon — first-person arms (T67): a native anim instance for SK_FPArms that needs no
// AnimGraph. It blends the A_FP_* clips by the character's state (idle / walk / run, jump and
// fall, surface and underwater swimming, tool in hand), plays one-shot actions on top (strikes,
// pick up, eat, drink, dive, land, climb out) and keeps the arms in front of the camera: the
// clavicles are re-anchored on the real camera position and turned with the view pitch.
//
// Use: FirstPersonMesh -> Anim Class = a Blueprint child of USHFPArmsAnimInstance (or the class
// itself) with the A_FP_* clips assigned. ASHCharacter calls PlayStrike / PlayPickUp / ... and
// SetHeldItem; locomotion and swimming are read from the pawn every frame.
#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "SHFPArmsAnimInstance.generated.h"

class UAnimSequenceBase;
class UCameraComponent;

/** Hold and strike clips for one kind of tool. */
USTRUCT(BlueprintType)
struct FSHArmsToolSet
{
	GENERATED_BODY()

	/** Looped while the tool is in hand (replaces idle / walk / run). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms")
	TObjectPtr<UAnimSequenceBase> Hold = nullptr;

	/** One swing. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms")
	TObjectPtr<UAnimSequenceBase> Strike = nullptr;
};

/** One sampled clip with its weight, as handed to the evaluation thread. */
struct FSHArmsLayer
{
	const UAnimSequenceBase* Anim = nullptr;
	float Time = 0.f;
	float Weight = 0.f;
};

struct FSHFPArmsProxy : public FAnimInstanceProxy
{
	FSHFPArmsProxy() = default;
	explicit FSHFPArmsProxy(UAnimInstance* InAnimInstance) : FAnimInstanceProxy(InAnimInstance) {}

	/** Written by USHFPArmsAnimInstance::NativeUpdateAnimation on the game thread. */
	virtual bool Evaluate(FPoseContext& Output) override;

	/** Base layers (sum of weights = 1) and the one-shot action blended over them. */
	TArray<FSHArmsLayer> Base;
	FSHArmsLayer Action;

	/** Re-anchor the arms: rotate about Pivot by ViewRot, then move Pivot onto Anchor (component space, cm). */
	bool bAnchor = false;
	FVector Pivot = FVector::ZeroVector;
	FVector Anchor = FVector::ZeroVector;
	FQuat ViewRot = FQuat::Identity;
	FVector Bob = FVector::ZeroVector;
	FName ClavicleR = FName("clavicle_r");
	FName ClavicleL = FName("clavicle_l");
};

UCLASS(Blueprintable, Transient)
class SALTHORIZON_API USHFPArmsAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	// ------------------------------------------------ clips (A_FP_*, skeleton SK_Mannequin)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Locomotion")
	TObjectPtr<UAnimSequenceBase> Idle;

	/** One cycle = two steps. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Locomotion")
	TObjectPtr<UAnimSequenceBase> Walk;

	/** One cycle = two steps. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Locomotion")
	TObjectPtr<UAnimSequenceBase> Run;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Locomotion")
	TObjectPtr<UAnimSequenceBase> JumpStart;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Locomotion")
	TObjectPtr<UAnimSequenceBase> Fall;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Locomotion")
	TObjectPtr<UAnimSequenceBase> Land;

	/** Surface breaststroke (loop). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Water")
	TObjectPtr<UAnimSequenceBase> Swim;

	/** Underwater breaststroke (loop). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Water")
	TObjectPtr<UAnimSequenceBase> SwimUnder;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Water")
	TObjectPtr<UAnimSequenceBase> Dive;

	/** Hand over hand (loop); one cycle is played when the character climbs out of the water. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Actions")
	TObjectPtr<UAnimSequenceBase> Climb;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Actions")
	TObjectPtr<UAnimSequenceBase> PickUp;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Actions")
	TObjectPtr<UAnimSequenceBase> Eat;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Actions")
	TObjectPtr<UAnimSequenceBase> Drink;

	/** Item ids whose name contains "knife" (and any other tool without its own set). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Tools")
	FSHArmsToolSet Knife;

	/** Item ids containing "spear". */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Tools")
	FSHArmsToolSet Spear;

	/** Item ids containing "axe" or "hammer" (pickaxe too). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Tools")
	FSHArmsToolSet Axe;

	/** Exact item id -> clips; wins over the name rules above. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Tools")
	TMap<FName, FSHArmsToolSet> ToolOverrides;

	/** Clips left empty above are loaded from here by name (A_FP_Idle, A_FP_Hold_Knife, ...) on init. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms")
	FString ClipFolder = TEXT("/Game/SaltHorizon/Characters/FPArms");

	// ------------------------------------------------ tuning
	/** Ground speed (cm/s) of the Walk clip at play rate 1. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Tuning", meta = (ClampMin = "10"))
	float WalkSpeed = 220.f;

	/** Ground speed (cm/s) of the Run clip at play rate 1. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Tuning", meta = (ClampMin = "10"))
	float RunSpeed = 550.f;

	/** Seconds to cross-fade between base states (ground, air, water, tool). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Tuning", meta = (ClampMin = "0.01"))
	float StateBlendTime = 0.22f;

	/** View bob of the arms while walking with a tool in hand (cm; run doubles it). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|Tuning")
	float ToolBobCm = 0.8f;

	/** Keep the arms in front of the camera: re-anchor them on the camera and turn them with the view pitch. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|View")
	bool bFollowView = true;

	/** The eye the clips were authored for, in mesh component space (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|View")
	FVector AuthoredEye = FVector(0.f, 3.5f, 168.5f);

	/** Axis (mesh component space) the view pitch turns the arms about; mannequin right = -X. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|View")
	FVector PitchAxis = FVector(1.f, 0.f, 0.f);

	/** 1 = arms follow the view pitch fully, 0 = never; -1 if they turn the wrong way. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Arms|View")
	float PitchFollow = 1.f;

	// ------------------------------------------------ calls from the character
	/** Swing of the tool in hand (or the default strike when the hand is empty). */
	UFUNCTION(BlueprintCallable, Category = "Arms")
	void PlayStrike(FName Item);

	UFUNCTION(BlueprintCallable, Category = "Arms")
	void PlayPickUp() { PlayAction(PickUp); }

	UFUNCTION(BlueprintCallable, Category = "Arms")
	void PlayEat() { PlayAction(Eat); }

	UFUNCTION(BlueprintCallable, Category = "Arms")
	void PlayDrink() { PlayAction(Drink); }

	UFUNCTION(BlueprintCallable, Category = "Arms")
	void PlayDive() { PlayAction(Dive, 1.f, 0.08f, 0.25f); }

	/** Landing; Strength 0..1 scales how hard the hands are thrown down. */
	UFUNCTION(BlueprintCallable, Category = "Arms")
	void PlayLand(float Strength);

	/** One hand-over-hand cycle (climbing onto a raft or rock). */
	UFUNCTION(BlueprintCallable, Category = "Arms")
	void PlayClimbOut() { PlayAction(Climb, 1.6f, 0.08f, 0.2f); }

	/** Plays any clip once over the current state. */
	UFUNCTION(BlueprintCallable, Category = "Arms")
	void PlayAction(UAnimSequenceBase* Anim, float PlayRate = 1.f, float BlendIn = 0.1f, float BlendOut = 0.18f, float Weight = 1.f);

	/** Tool in hand (item id; None = empty hands). */
	UFUNCTION(BlueprintCallable, Category = "Arms")
	void SetHeldItem(FName Item);

	/** Held loop on a ladder / tree / rope: the Climb clip runs as the base state. */
	UFUNCTION(BlueprintCallable, Category = "Arms")
	void SetClimbing(bool bInClimbing) { bClimbing = bInClimbing; }

	UFUNCTION(BlueprintPure, Category = "Arms")
	bool IsPlayingAction() const { return ActionAnim != nullptr; }

	/** Clips of a tool by item id (override map, then the name rules). */
	const FSHArmsToolSet* FindToolSet(FName Item) const;

protected:
	virtual void NativeInitializeAnimation() override;
	virtual void NativeUpdateAnimation(float DeltaSeconds) override;
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) override;

private:
	friend struct FSHFPArmsProxy;

	// StateWeights: 0 ground, 1 air, 2 swim, 3 swim under, 4 climb
	void LoadMissingClips();
	void UpdateState(float DeltaSeconds);
	void UpdateView();
	void AddBase(UAnimSequenceBase* Anim, float Time, float Weight);
	static float LoopTime(const UAnimSequenceBase* Anim, float Phase);

	// state, game thread
	float StateWeights[5] = { 1.f, 0.f, 0.f, 0.f, 0.f };
	float LocoPhase = 0.f;        // 0..1, shared by walk and run
	float RunAlpha = 0.f;         // 0 walk, 1 run
	float MoveAlpha = 0.f;        // 0 idle, 1 walk/run
	float IdleTime = 0.f;
	float AirTime = 0.f;
	bool bJumped = false;
	float SwimTime = 0.f;
	float SwimRate = 1.f;
	float ClimbTime = 0.f;
	bool bClimbing = false;
	bool bWasSwimming = false;
	bool bWasFalling = false;
	float FallSpeed = 0.f;

	UPROPERTY(Transient)
	TObjectPtr<UAnimSequenceBase> HoldAnim;

	FName HeldItem = NAME_None;

	UPROPERTY(Transient)
	TObjectPtr<UAnimSequenceBase> ActionAnim;
	float ActionTime = 0.f;
	float ActionRate = 1.f;
	float ActionBlendIn = 0.1f;
	float ActionBlendOut = 0.18f;
	float ActionWeight = 1.f;

	// built every update, then copied into the proxy
	TArray<FSHArmsLayer> PendingBase;
	FVector PendingAnchor = FVector::ZeroVector;
	FQuat PendingViewRot = FQuat::Identity;
	FVector PendingBob = FVector::ZeroVector;
	bool bWasHeadUnder = false;

	TWeakObjectPtr<UCameraComponent> Camera;
};
