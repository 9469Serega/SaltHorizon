#include "Player/SHFPArmsAnimInstance.h"

#include "Player/SHCharacterMovementComponent.h"
#include "Animation/AnimSequenceBase.h"
#include "Animation/AnimTypes.h"
#include "Animation/AnimationPoseData.h"
#include "BonePose.h"
#include "Camera/CameraComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"

namespace
{
	void SHArmsSamplePose(const UAnimSequenceBase* Anim, float Time, FPoseContext& Into)
	{
		FAnimationPoseData Data(Into);
		Anim->GetAnimationPose(Data, FAnimExtractContext(static_cast<double>(Time), false));
	}

	/** Out = Out * (1 - W) + In * W, per bone (rotations along the shortest arc). */
	void SHArmsBlendInto(FCompactPose& Out, const FCompactPose& In, float W)
	{
		for (FCompactPoseBoneIndex Bone : Out.ForEachBoneIndex())
		{
			const FTransform& A = Out[Bone];
			const FTransform& B = In[Bone];
			const FQuat Q = FQuat::FastLerp(A.GetRotation(), B.GetRotation(), W).GetNormalized(); // shortest arc
			Out[Bone] = FTransform(Q, FMath::Lerp(A.GetTranslation(), B.GetTranslation(), static_cast<double>(W)),
				FMath::Lerp(A.GetScale3D(), B.GetScale3D(), static_cast<double>(W)));
		}
	}

	float SHArmsApproach(float Value, float Target, float Step)
	{
		return Value < Target ? FMath::Min(Value + Step, Target) : FMath::Max(Value - Step, Target);
	}
}

// ---------------------------------------------------------------- proxy (evaluation, any thread)

bool FSHFPArmsProxy::Evaluate(FPoseContext& Output)
{
	FCompactPose& OutPose = Output.Pose;
	OutPose.ResetToRefPose();

	// Base: weighted sum of the active clips.
	FPoseContext Sample(Output);
	float Sum = 0.f;
	for (const FSHArmsLayer& L : Base)
	{
		if (!L.Anim || L.Weight <= KINDA_SMALL_NUMBER)
		{
			continue;
		}
		SHArmsSamplePose(L.Anim, L.Time, Sample);
		Sum += L.Weight;
		SHArmsBlendInto(OutPose, Sample.Pose, L.Weight / Sum);  // running average keeps the sum normalised
	}

	// One-shot action over the base.
	if (Action.Anim && Action.Weight > KINDA_SMALL_NUMBER)
	{
		SHArmsSamplePose(Action.Anim, Action.Time, Sample);
		if (Sum <= KINDA_SMALL_NUMBER)
		{
			OutPose.CopyBonesFrom(Sample.Pose);
		}
		else
		{
			SHArmsBlendInto(OutPose, Sample.Pose, FMath::Clamp(Action.Weight, 0.f, 1.f));
		}
	}

	// Keep the arms in front of the camera: turn them about the authored eye by the view pitch and
	// move that eye onto the real camera. Only the clavicles change, so the chains below follow.
	if (bAnchor)
	{
		FCSPose<FCompactPose> CS;
		CS.InitPose(OutPose);
		const FBoneContainer& Bones = OutPose.GetBoneContainer();
		const FTransform Shift = FTransform(-Pivot) * FTransform(ViewRot) * FTransform(Anchor + Bob);
		const FName Names[2] = { ClavicleR, ClavicleL };
		FCompactPoseBoneIndex Idx[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
		FTransform NewLocal[2];
		for (int32 i = 0; i < 2; ++i)
		{
			const int32 MeshIndex = Bones.GetPoseBoneIndexForBoneName(Names[i]);
			if (MeshIndex == INDEX_NONE)
			{
				continue;
			}
			const FCompactPoseBoneIndex Bone = Bones.MakeCompactPoseIndex(FMeshPoseBoneIndex(MeshIndex));
			if (!Bone.IsValid())
			{
				continue;
			}
			const FCompactPoseBoneIndex Parent = OutPose.GetParentBoneIndex(Bone);
			const FTransform ParentCS = Parent.IsValid() ? CS.GetComponentSpaceTransform(Parent) : FTransform::Identity;
			NewLocal[i] = (CS.GetComponentSpaceTransform(Bone) * Shift).GetRelativeTransform(ParentCS);
			Idx[i] = Bone;
		}
		for (int32 i = 0; i < 2; ++i)
		{
			if (Idx[i].IsValid())
			{
				OutPose[Idx[i]] = NewLocal[i];
			}
		}
	}
	return true;
}

// ---------------------------------------------------------------- instance (game thread)

FAnimInstanceProxy* USHFPArmsAnimInstance::CreateAnimInstanceProxy()
{
	return new FSHFPArmsProxy(this);
}

void USHFPArmsAnimInstance::DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy)
{
	delete static_cast<FSHFPArmsProxy*>(InProxy);
}

void USHFPArmsAnimInstance::NativeInitializeAnimation()
{
	Super::NativeInitializeAnimation();
	StateWeights[0] = 1.f;
	for (int32 i = 1; i < 5; ++i)
	{
		StateWeights[i] = 0.f;
	}
	PendingAnchor = AuthoredEye;
	LoadMissingClips();
	SetHeldItem(HeldItem);
}

void USHFPArmsAnimInstance::LoadMissingClips()
{
	if (ClipFolder.IsEmpty())
	{
		return;
	}
	auto Fill = [this](TObjectPtr<UAnimSequenceBase>& Slot, const TCHAR* Name)
	{
		if (!Slot)
		{
			const FString Path = FString::Printf(TEXT("%s/%s.%s"), *ClipFolder, Name, Name);
			Slot = LoadObject<UAnimSequenceBase>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
		}
	};
	Fill(Idle, TEXT("A_FP_Idle"));
	Fill(Walk, TEXT("A_FP_Walk"));
	Fill(Run, TEXT("A_FP_Run"));
	Fill(JumpStart, TEXT("A_FP_JumpStart"));
	Fill(Fall, TEXT("A_FP_Fall"));
	Fill(Land, TEXT("A_FP_Land"));
	Fill(Swim, TEXT("A_FP_Swim"));
	Fill(SwimUnder, TEXT("A_FP_SwimUnder"));
	Fill(Dive, TEXT("A_FP_Dive"));
	Fill(Climb, TEXT("A_FP_Climb"));
	Fill(PickUp, TEXT("A_FP_PickUp"));
	Fill(Eat, TEXT("A_FP_Eat"));
	Fill(Drink, TEXT("A_FP_Drink"));
	Fill(Knife.Hold, TEXT("A_FP_Hold_Knife"));
	Fill(Knife.Strike, TEXT("A_FP_Strike_Knife"));
	Fill(Spear.Hold, TEXT("A_FP_Hold_Spear"));
	Fill(Spear.Strike, TEXT("A_FP_Strike_Spear"));
	Fill(Axe.Hold, TEXT("A_FP_Hold_Axe"));
	Fill(Axe.Strike, TEXT("A_FP_Strike_Axe"));
}

float USHFPArmsAnimInstance::LoopTime(const UAnimSequenceBase* Anim, float Phase)
{
	const float Len = Anim ? Anim->GetPlayLength() : 0.f;
	return Len > KINDA_SMALL_NUMBER ? FMath::Frac(Phase) * Len : 0.f;
}

const FSHArmsToolSet* USHFPArmsAnimInstance::FindToolSet(FName Item) const
{
	if (Item.IsNone())
	{
		return nullptr;
	}
	if (const FSHArmsToolSet* Found = ToolOverrides.Find(Item))
	{
		return Found;
	}
	const FString Name = Item.ToString().ToLower();
	if (Name.Contains(TEXT("spear")))
	{
		return &Spear;
	}
	if (Name.Contains(TEXT("axe")) || Name.Contains(TEXT("hammer")))
	{
		return &Axe;
	}
	if (Name.Contains(TEXT("knife")))
	{
		return &Knife;
	}
	return nullptr;
}

void USHFPArmsAnimInstance::SetHeldItem(FName Item)
{
	HeldItem = Item;
	const FSHArmsToolSet* Set = FindToolSet(Item);
	HoldAnim = Set ? Set->Hold : nullptr;
}

void USHFPArmsAnimInstance::PlayStrike(FName Item)
{
	const FSHArmsToolSet* Set = FindToolSet(Item.IsNone() ? HeldItem : Item);
	UAnimSequenceBase* Anim = Set && Set->Strike ? Set->Strike.Get() : Knife.Strike.Get();
	PlayAction(Anim, 1.f, 0.06f, 0.18f);
}

void USHFPArmsAnimInstance::PlayLand(float Strength)
{
	if (Strength > 0.05f)
	{
		PlayAction(Land, 1.f, 0.04f, 0.2f, FMath::Clamp(Strength, 0.f, 1.f));
	}
}

void USHFPArmsAnimInstance::PlayAction(UAnimSequenceBase* Anim, float PlayRate, float BlendIn, float BlendOut, float Weight)
{
	if (!Anim || Anim->GetPlayLength() <= KINDA_SMALL_NUMBER)
	{
		return;
	}
	ActionAnim = Anim;
	ActionTime = 0.f;
	ActionRate = FMath::Max(PlayRate, 0.05f);
	ActionBlendIn = FMath::Max(BlendIn, 0.01f);
	ActionBlendOut = FMath::Max(BlendOut, 0.01f);
	ActionWeight = FMath::Clamp(Weight, 0.f, 1.f);
}

void USHFPArmsAnimInstance::AddBase(UAnimSequenceBase* Anim, float Time, float Weight)
{
	if (Anim && Weight > KINDA_SMALL_NUMBER)
	{
		FSHArmsLayer L;
		L.Anim = Anim;
		L.Time = Time;
		L.Weight = Weight;
		PendingBase.Add(L);
	}
}

void USHFPArmsAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);
	UpdateState(DeltaSeconds);
	UpdateView();

	FSHFPArmsProxy& Proxy = GetProxyOnGameThread<FSHFPArmsProxy>();
	Proxy.Base = PendingBase;
	Proxy.Action = FSHArmsLayer();
	if (ActionAnim)
	{
		const float Len = ActionAnim->GetPlayLength();
		const float In = FMath::Clamp(ActionTime / ActionBlendIn, 0.f, 1.f);
		const float Out = FMath::Clamp((Len - ActionTime) / (ActionBlendOut * ActionRate), 0.f, 1.f);
		Proxy.Action.Anim = ActionAnim;
		Proxy.Action.Time = FMath::Clamp(ActionTime, 0.f, Len);
		Proxy.Action.Weight = ActionWeight * FMath::SmoothStep(0.f, 1.f, FMath::Min(In, Out));
	}
	Proxy.bAnchor = bFollowView;
	Proxy.Pivot = AuthoredEye;
	Proxy.Anchor = PendingAnchor;
	Proxy.ViewRot = PendingViewRot;
	Proxy.Bob = PendingBob;
}

void USHFPArmsAnimInstance::UpdateState(float Dt)
{
	PendingBase.Reset();
	PendingBob = FVector::ZeroVector;

	const ACharacter* Char = Cast<ACharacter>(TryGetPawnOwner());
	const UCharacterMovementComponent* Move = Char ? Char->GetCharacterMovement() : nullptr;
	const USHCharacterMovementComponent* SHMove = Cast<USHCharacterMovementComponent>(Move);
	const FVector Vel = Char ? Char->GetVelocity() : FVector::ZeroVector;
	const float Speed2D = Vel.Size2D();

	const bool bSwimming = SHMove ? SHMove->IsSwimmingInWater() : (Move && Move->IsSwimming());
	const bool bHeadUnder = SHMove && SHMove->IsHeadUnderwater();
	const bool bFalling = !bSwimming && Move && Move->IsFalling();

	// events the character does not report
	if (bFalling && !bWasFalling)
	{
		AirTime = 0.f;
		FallSpeed = 0.f;
		bJumped = Vel.Z > 50.f;
	}
	if (bFalling)
	{
		AirTime += Dt;
		FallSpeed = FMath::Max(FallSpeed, -Vel.Z);
	}
	if (!bFalling && bWasFalling && !bSwimming && FallSpeed > 220.f)
	{
		PlayLand(FMath::GetMappedRangeValueClamped(FVector2f(220.f, 900.f), FVector2f(0.35f, 1.f), FallSpeed));
	}
	if (bWasSwimming && !bSwimming && Vel.Z > 80.f)
	{
		PlayClimbOut();                                           // pulled up onto a raft or rock
	}
	if (bSwimming && bHeadUnder && !bWasHeadUnder && Vel.Z < -40.f)
	{
		PlayDive();                                               // duck dive from the surface
	}
	bWasFalling = bFalling;
	bWasSwimming = bSwimming;
	bWasHeadUnder = bHeadUnder;

	// base state cross-fade: Ground, Air, Swim, SwimUnder, Climb
	int32 Target = 0;
	if (bClimbing && Climb)
	{
		Target = 4;
	}
	else if (bSwimming)
	{
		Target = (bHeadUnder && SwimUnder) ? 3 : 2;
	}
	else if (bFalling && AirTime > 0.08f)
	{
		Target = 1;
	}
	const float Step = Dt / FMath::Max(StateBlendTime, 0.01f);
	float Total = 0.f;
	for (int32 i = 0; i < 5; ++i)
	{
		StateWeights[i] = SHArmsApproach(StateWeights[i], i == Target ? 1.f : 0.f, Step);
		Total += StateWeights[i];
	}
	if (Total > KINDA_SMALL_NUMBER)
	{
		for (int32 i = 0; i < 5; ++i)
		{
			StateWeights[i] /= Total;
		}
	}

	// ground: idle / walk / run on a shared phase, or the tool hold
	const float MoveTarget = (Target == 0) ? FMath::Clamp(Speed2D / (0.45f * WalkSpeed), 0.f, 1.f) : MoveAlpha;
	const float RunTarget = FMath::Clamp((Speed2D - WalkSpeed) / FMath::Max(RunSpeed - WalkSpeed, 1.f), 0.f, 1.f);
	MoveAlpha = SHArmsApproach(MoveAlpha, MoveTarget, Dt * 4.f);
	RunAlpha = SHArmsApproach(RunAlpha, RunTarget, Dt * 3.f);
	const float WalkLen = Walk ? Walk->GetPlayLength() : 1.f;
	const float RunLen = Run ? Run->GetPlayLength() : 0.7f;
	const float WalkCps = FMath::Clamp(Speed2D / WalkSpeed, 0.6f, 1.5f) / FMath::Max(WalkLen, 0.1f);
	const float RunCps = FMath::Clamp(Speed2D / RunSpeed, 0.6f, 1.4f) / FMath::Max(RunLen, 0.1f);
	LocoPhase = FMath::Frac(LocoPhase + Dt * FMath::Lerp(WalkCps, RunCps, RunAlpha));
	IdleTime += Dt;

	const float WG = StateWeights[0];
	if (WG > KINDA_SMALL_NUMBER)
	{
		if (HoldAnim)
		{
			AddBase(HoldAnim, FMath::Fmod(IdleTime, FMath::Max(HoldAnim->GetPlayLength(), 0.01f)), WG);
			const float Bob = ToolBobCm * (1.f + RunAlpha) * MoveAlpha * WG;
			const float S = FMath::Sin(2.f * PI * LocoPhase);
			PendingBob = FVector(0.35f * Bob * S, 0.f, -Bob * FMath::Abs(S));
		}
		else
		{
			AddBase(Idle, FMath::Fmod(IdleTime, FMath::Max(Idle ? Idle->GetPlayLength() : 1.f, 0.01f)), WG * (1.f - MoveAlpha));
			AddBase(Walk, LoopTime(Walk, LocoPhase), WG * MoveAlpha * (1.f - RunAlpha));
			AddBase(Run, LoopTime(Run, LocoPhase), WG * MoveAlpha * RunAlpha);
			if (!Walk && !Run)
			{
				AddBase(Idle, FMath::Fmod(IdleTime, FMath::Max(Idle ? Idle->GetPlayLength() : 1.f, 0.01f)), WG * MoveAlpha);
			}
		}
	}

	// air: take-off once, then the fall loop
	const float WA = StateWeights[1];
	if (bFalling || WA > KINDA_SMALL_NUMBER)
	{
		const float JumpLen = JumpStart ? JumpStart->GetPlayLength() : 0.f;
		if (bJumped && JumpStart && AirTime < JumpLen + 0.12f)
		{
			const float ToFall = FMath::Clamp((AirTime - (JumpLen - 0.12f)) / 0.24f, 0.f, 1.f);
			AddBase(JumpStart, FMath::Min(AirTime, JumpLen), WA * (1.f - ToFall));
			AddBase(Fall ? Fall.Get() : JumpStart.Get(), Fall ? LoopTime(Fall, AirTime / Fall->GetPlayLength()) : JumpLen, WA * ToFall);
		}
		else
		{
			AddBase(Fall, Fall ? LoopTime(Fall, AirTime / Fall->GetPlayLength()) : 0.f, WA);
		}
	}

	// water: stroke rate follows the swim speed
	if (StateWeights[2] > KINDA_SMALL_NUMBER || StateWeights[3] > KINDA_SMALL_NUMBER)
	{
		const float MaxSwim = Move ? FMath::Max(Move->MaxSwimSpeed, 1.f) : 300.f;
		SwimRate = FMath::Lerp(0.35f, 1.15f, FMath::Clamp(Vel.Size() / MaxSwim, 0.f, 1.f));
		SwimTime += Dt * SwimRate;
		AddBase(Swim, Swim ? LoopTime(Swim, SwimTime / Swim->GetPlayLength()) : 0.f, StateWeights[2]);
		AddBase(SwimUnder, SwimUnder ? LoopTime(SwimUnder, SwimTime / SwimUnder->GetPlayLength()) : 0.f, StateWeights[3]);
	}

	// climbing loop: hand over hand at the climb speed
	if (StateWeights[4] > KINDA_SMALL_NUMBER && Climb)
	{
		ClimbTime += Dt * FMath::Clamp(FMath::Abs(Vel.Z) / 120.f, 0.f, 1.5f);
		AddBase(Climb, LoopTime(Climb, ClimbTime / Climb->GetPlayLength()), StateWeights[4]);
	}

	// one-shot action
	if (ActionAnim)
	{
		ActionTime += Dt * ActionRate;
		if (ActionTime >= ActionAnim->GetPlayLength())
		{
			ActionAnim = nullptr;
		}
	}
}

void USHFPArmsAnimInstance::UpdateView()
{
	PendingAnchor = AuthoredEye;
	PendingViewRot = FQuat::Identity;
	if (!bFollowView)
	{
		return;
	}
	const USkeletalMeshComponent* Mesh = GetSkelMeshComponent();
	const APawn* Pawn = TryGetPawnOwner();
	if (!Mesh || !Pawn)
	{
		return;
	}
	if (!Camera.IsValid())
	{
		Camera = Pawn->FindComponentByClass<UCameraComponent>();
	}
	if (const UCameraComponent* Cam = Camera.Get())
	{
		PendingAnchor = Mesh->GetComponentTransform().InverseTransformPosition(Cam->GetComponentLocation());
	}
	const float Pitch = FRotator::NormalizeAxis(Pawn->GetBaseAimRotation().Pitch);
	const FVector Axis = PitchAxis.IsNearlyZero() ? FVector(1.f, 0.f, 0.f) : PitchAxis.GetSafeNormal();
	PendingViewRot = FQuat(Axis, FMath::DegreesToRadians(Pitch * PitchFollow));
}
