#include "Player/SHFaceAnimInstance.h"

#include "Player/SHCharacter.h"
#include "Player/SHCharacterMovementComponent.h"
#include "Survival/SHSurvivalComponent.h"

namespace
{
	/** 0 at or above Start, 1 at or below End (End < Start). */
	float Low(float Value, float Start, float End)
	{
		return FMath::Clamp((Start - Value) / FMath::Max(Start - End, 1.f), 0.f, 1.f);
	}

	void Both(TArray<TPair<FName, float>>& Out, const TCHAR* Base, float V)
	{
		if (V <= 0.001f)
		{
			return;
		}
		Out.Emplace(FName(*FString::Printf(TEXT("CTRL_expressions_%sL"), Base)), V);
		Out.Emplace(FName(*FString::Printf(TEXT("CTRL_expressions_%sR"), Base)), V);
	}

	void One(TArray<TPair<FName, float>>& Out, const TCHAR* Name, float V)
	{
		if (V > 0.001f)
		{
			Out.Emplace(FName(*FString::Printf(TEXT("CTRL_expressions_%s"), Name)), V);
		}
	}
}

void FSHFaceProxy::Initialize(UAnimInstance* InAnimInstance)
{
	FAnimInstanceProxy::Initialize(InAnimInstance);
	// as in the MetaHuman ABP_Face: the body pose (through its leader) with its curves
	Copy.bUseAttachedParent = true;
	Copy.bCopyCurves = true;
	FAnimationInitializeContext Ctx(this);
	Copy.Initialize_AnyThread(Ctx);
}

void FSHFaceProxy::PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds)
{
	FAnimInstanceProxy::PreUpdate(InAnimInstance, DeltaSeconds);
	Copy.PreUpdate(InAnimInstance);
}

void FSHFaceProxy::CacheBones()
{
	FAnimInstanceProxy::CacheBones();
	FAnimationCacheBonesContext Ctx(this);
	Copy.CacheBones_AnyThread(Ctx);
}

void FSHFaceProxy::UpdateAnimationNode(const FAnimationUpdateContext& InContext)
{
	Copy.Update_AnyThread(InContext);
}

bool FSHFaceProxy::Evaluate(FPoseContext& Output)
{
	Copy.Evaluate_AnyThread(Output);
	for (const TPair<FName, float>& C : Curves)
	{
		Output.Curve.Set(C.Key, FMath::Clamp(Output.Curve.Get(C.Key) + C.Value, 0.f, 1.f));
	}
	return true;
}

FAnimInstanceProxy* USHFaceAnimInstance::CreateAnimInstanceProxy()
{
	return new FSHFaceProxy(this);
}

void USHFaceAnimInstance::DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy)
{
	delete static_cast<FSHFaceProxy*>(InProxy);
}

void USHFaceAnimInstance::SetMoodOverride(bool bOn, FSHFaceMood InMood)
{
	bOverride = bOn;
	OverrideMood = InMood;
}

FSHFaceMood USHFaceAnimInstance::TargetMood(float Health, float Food, float Water, float Energy, float Oxygen,
	bool bHeadUnderwater, bool bSprinting, bool bDead, float SecondsSinceHurt)
{
	FSHFaceMood M;
	if (bDead)
	{
		M.Dead = 1.f;
		return M;
	}
	// a hit shows for a moment; low health keeps a steady grimace
	const float Flinch = FMath::Clamp(1.f - SecondsSinceHurt / 1.2f, 0.f, 1.f);
	M.Pain = FMath::Max(Flinch, 0.75f * Low(Health, 45.f, 10.f));
	M.Weary = FMath::Max(Low(Food, 30.f, 0.f), Low(Water, 30.f, 0.f));
	M.Sleepy = Low(Energy, 30.f, 0.f);
	M.HoldBreath = bHeadUnderwater ? 1.f - Low(Oxygen, 35.f, 34.f) : 0.f;
	M.Panic = bHeadUnderwater ? Low(Oxygen, 35.f, 5.f) : 0.f;
	M.Exertion = (bSprinting && !bHeadUnderwater) ? 1.f : 0.f;
	return M;
}

void USHFaceAnimInstance::MoodCurves(const FSHFaceMood& M, TArray<TPair<FName, float>>& Out)
{
	Out.Reset();
	const float Pain = M.Pain * (1.f - M.Dead);
	// pain: lowered, knitted brows, squint, wrinkled nose, teeth bared and clenched
	Both(Out, TEXT("browDown"), 0.8f * Pain);
	Both(Out, TEXT("browLateral"), 0.6f * Pain);
	Both(Out, TEXT("eyeSquintInner"), 0.7f * Pain);
	Both(Out, TEXT("eyeCheekRaise"), 0.4f * Pain);
	Both(Out, TEXT("noseWrinkle"), 0.5f * Pain);
	Both(Out, TEXT("mouthStretch"), 0.5f * Pain);
	Both(Out, TEXT("mouthUpperLipRaise"), 0.3f * Pain);
	Both(Out, TEXT("jawClench"), 0.5f * Pain);
	// weary (hunger, thirst): sad inner brows, mouth corners down, lips pressed
	Both(Out, TEXT("browRaiseIn"), 0.55f * M.Weary + 0.7f * M.Panic + 0.3f * M.Exertion);
	Both(Out, TEXT("mouthCornerDepress"), 0.45f * M.Weary);
	Both(Out, TEXT("mouthLipsPress"), 0.25f * M.Weary + 0.5f * M.HoldBreath);
	// sleepy: heavy lids, relaxed eyes, slack jaw
	Both(Out, TEXT("eyeRelax"), 0.6f * M.Sleepy);
	// holding breath: puffed cheeks, shut lips, squeezed eyes
	Both(Out, TEXT("mouthCheekBlow"), 0.55f * M.HoldBreath * (1.f - M.Panic));
	Both(Out, TEXT("mouthLipsTogetherU"), 0.6f * M.HoldBreath);
	Both(Out, TEXT("mouthLipsTogetherD"), 0.6f * M.HoldBreath);
	Both(Out, TEXT("eyeSquintInner"), 0.3f * M.HoldBreath);
	// panic (out of air): wide eyes, raised brows
	Both(Out, TEXT("eyeWiden"), 1.f * M.Panic);
	Both(Out, TEXT("eyeUpperLidUp"), 0.6f * M.Panic);
	Both(Out, TEXT("browRaiseOuter"), 0.9f * M.Panic);
	Both(Out, TEXT("mouthStretch"), 0.35f * M.Panic);
	// exertion: open, stretched mouth, flared nostrils
	Both(Out, TEXT("noseNostrilDilate"), 0.6f * M.Exertion + 0.4f * M.Panic);
	Both(Out, TEXT("mouthStretch"), 0.25f * M.Exertion);
	One(Out, TEXT("jawOpen"), FMath::Clamp(0.4f * M.Exertion + 0.12f * M.Sleepy + 0.18f * M.Dead, 0.f, 1.f));
	// eyelids: blink, sleepy and dead close them
	const float Lids = FMath::Max3(M.Blink, 0.35f * M.Sleepy + 0.15f * M.Weary, M.Dead);
	Both(Out, TEXT("eyeBlink"), Lids);
}

void USHFaceAnimInstance::NativeInitializeAnimation()
{
	Super::NativeInitializeAnimation();
	if (!Character.IsValid())
	{
		// the body visual is a child actor whose owner is the pawn
		const AActor* Visual = GetOwningActor();
		Character = Visual ? Cast<ASHCharacter>(Visual->GetOwner()) : nullptr;
	}
	NextBlink = FMath::FRandRange(1.5f, 4.f);
}

void USHFaceAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);
	if (!Character.IsValid())
	{
		const AActor* Visual = GetOwningActor();
		Character = Visual ? Cast<ASHCharacter>(Visual->GetOwner()) : nullptr;
	}

	FSHFaceMood Target;
	if (bOverride)
	{
		Target = OverrideMood;
	}
	else if (ASHCharacter* C = Character.Get())
	{
		const USHSurvivalComponent* S = C->GetSurvival();
		const USHCharacterMovementComponent* Move = Cast<USHCharacterMovementComponent>(C->GetCharacterMovement());
		const FSHVitals V = S ? S->GetVitals() : FSHVitals();
		if (LastHealth >= 0.f && V.Health < LastHealth - 0.5f)
		{
			SecondsSinceHurt = 0.f;
		}
		LastHealth = V.Health;
		SecondsSinceHurt += DeltaSeconds;
		Target = TargetMood(V.Health, V.Food, V.Water, V.Energy, V.Oxygen,
			Move && Move->IsHeadUnderwater(), Move && Move->IsSprinting() && C->GetVelocity().Size2D() > 200.f,
			S && S->IsDead(), SecondsSinceHurt);
	}

	// moods ease in and out; a flinch comes on fast
	auto Ease = [DeltaSeconds](float& Cur, float Want, float UpRate, float DownRate)
	{
		Cur = FMath::FInterpTo(Cur, Want, DeltaSeconds, Want > Cur ? UpRate : DownRate);
	};
	Ease(Mood.Pain, Target.Pain, 18.f, 2.5f);
	Ease(Mood.Weary, Target.Weary, 1.f, 1.f);
	Ease(Mood.Sleepy, Target.Sleepy, 1.f, 1.f);
	Ease(Mood.HoldBreath, Target.HoldBreath, 6.f, 4.f);
	Ease(Mood.Panic, Target.Panic, 3.f, 2.f);
	Ease(Mood.Exertion, Target.Exertion, 3.f, 1.5f);
	Ease(Mood.Dead, Target.Dead, 2.f, 4.f);

	// blink every 2-6 s (more often when tired), ~0.16 s each; none while dead
	if (bOverride)
	{
		Mood.Blink = OverrideMood.Blink;
	}
	else
	{
		NextBlink -= DeltaSeconds;
		if (NextBlink <= 0.f && BlinkTime < 0.f)
		{
			BlinkTime = 0.f;
			NextBlink = FMath::FRandRange(2.f, 6.f) * (1.f - 0.4f * Mood.Sleepy);
		}
		Mood.Blink = 0.f;
		if (BlinkTime >= 0.f)
		{
			BlinkTime += DeltaSeconds;
			const float Dur = 0.16f + 0.12f * Mood.Sleepy;
			Mood.Blink = FMath::Sin(PI * FMath::Clamp(BlinkTime / Dur, 0.f, 1.f));
			if (BlinkTime >= Dur)
			{
				BlinkTime = -1.f;
			}
		}
	}

	FSHFaceProxy& Proxy = GetProxyOnGameThread<FSHFaceProxy>();
	MoodCurves(Mood, Proxy.Curves);
}

void USHFaceAnimInstance::SetCharacter(ASHCharacter* InCharacter)
{
	Character = InCharacter;
}
