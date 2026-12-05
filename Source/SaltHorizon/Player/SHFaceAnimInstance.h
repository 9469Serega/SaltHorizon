// Salt Horizon — MetaHuman face of the survivor: a native anim instance that does what the
// MetaHuman ABP_Face does (copy the body pose from the attached parent, curves included) and then
// adds RigLogic expression curves (CTRL_expressions_*) that show how the survivor feels: pain at
// low health or right after a hit, a tired, sad face when hungry, thirsty or exhausted, puffed
// cheeks and pressed lips holding breath underwater, a gasping open mouth while sprinting, wide
// eyes when out of air, closed eyes when dead, plus natural blinking. The face's post-process
// anim BP (RigLogic) turns the curves into the face shape.
//
// Use: ASHCharacter sets the face component of the MetaHuman body visual to this class (instead of
// a leader pose) and calls SetCharacter.
#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "AnimNodes/AnimNode_CopyPoseFromMesh.h"
#include "SHFaceAnimInstance.generated.h"

class ASHCharacter;

/** Weights of the expression moods, 0..1 each (blended on the game thread). */
USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHFaceMood
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Face")
	float Pain = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Face")
	float Weary = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Face")
	float Sleepy = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Face")
	float HoldBreath = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Face")
	float Panic = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Face")
	float Exertion = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Face")
	float Dead = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Face")
	float Blink = 0.f;
};

struct FSHFaceProxy : public FAnimInstanceProxy
{
	FSHFaceProxy() = default;
	explicit FSHFaceProxy(UAnimInstance* InAnimInstance) : FAnimInstanceProxy(InAnimInstance) {}

	virtual void Initialize(UAnimInstance* InAnimInstance) override;
	virtual void PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds) override;
	virtual void CacheBones() override;
	virtual void UpdateAnimationNode(const FAnimationUpdateContext& InContext) override;
	virtual bool Evaluate(FPoseContext& Output) override;

	FAnimNode_CopyPoseFromMesh Copy;
	/** Curve name -> value, written on the game thread before the update. */
	TArray<TPair<FName, float>> Curves;
};

UCLASS(Transient, Blueprintable)
class SALTHORIZON_API USHFaceAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	/** The pawn whose vitals and movement drive the face (the body visual is its child actor). */
	void SetCharacter(ASHCharacter* InCharacter);

	/** Current mood weights (for tests and debugging). */
	UFUNCTION(BlueprintPure, Category = "Face")
	FSHFaceMood GetMood() const { return Mood; }

	/** Debug / photo mode: force a mood (all fields), or clear the override with bOn = false. */
	UFUNCTION(BlueprintCallable, Category = "Face")
	void SetMoodOverride(bool bOn, FSHFaceMood InMood);

	/** Moods from vitals, pure (unit-tested). Health, Food, Water, Energy, Oxygen in 0..100. */
	static FSHFaceMood TargetMood(float Health, float Food, float Water, float Energy, float Oxygen,
		bool bHeadUnderwater, bool bSprinting, bool bDead, float SecondsSinceHurt);

	/** Expression curves for a mood (pure, unit-tested). */
	static void MoodCurves(const FSHFaceMood& M, TArray<TPair<FName, float>>& Out);

protected:
	virtual void NativeInitializeAnimation() override;
	virtual void NativeUpdateAnimation(float DeltaSeconds) override;
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) override;

private:
	TWeakObjectPtr<ASHCharacter> Character;
	FSHFaceMood Mood;
	FSHFaceMood OverrideMood;
	bool bOverride = false;
	float LastHealth = -1.f;
	float SecondsSinceHurt = 100.f;
	float NextBlink = 2.f;
	float BlinkTime = -1.f;
};
