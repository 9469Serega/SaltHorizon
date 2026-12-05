// Salt Horizon — cosmetic swimming for fish (T66): drives the tail wave of M_FishSwim through
// custom primitive data (0 = wave phase, 1 = amplitude scale), banks the body into turns
// and gives every fish its own size. Runs on server and clients (pure visuals).
#pragma once

#include "CoreMinimal.h"
#include "Components/StaticMeshComponent.h"

struct FSHSwimVisual
{
	float Phase = 0.f;
	float Amp = 1.f;
	float Bank = 0.f;
	FVector LastLocation = FVector::ZeroVector;
	float LastYaw = 0.f;
	bool bInit = false;

	/** Deterministic size for an actor (same on server and clients for level-placed fish). */
	static float PickScale(const AActor* Actor, const FVector2D& Range)
	{
		if (Range.Y <= Range.X)
		{
			return FMath::Max(Range.X, 0.05f);
		}
		const uint32 H = GetTypeHash(Actor->GetFName().ToString()) ^ GetTypeHash(Actor->GetClass()->GetFName());
		const float U = float(H % 10007u) / 10006.f;
		// Bias toward the middle: most fish average, some big ones.
		const float Bell = 0.5f * (U + float((H / 10007u) % 997u) / 996.f);
		return FMath::Lerp(Range.X, Range.Y, Bell);
	}

	/**
	 * Update the tail wave. CruiseSpeed..FastSpeed maps TailHz.X..TailHz.Y.
	 * Returns the bank (roll, degrees) to apply on the authority.
	 */
	float Update(UStaticMeshComponent* Mesh, const AActor* Actor, float Dt, float CruiseSpeed, float FastSpeed, const FVector2D& TailHz)
	{
		if (!Mesh || !Actor || Dt <= 0.f)
		{
			return Bank;
		}
		const FVector Loc = Actor->GetActorLocation();
		const float Yaw = Actor->GetActorRotation().Yaw;
		if (!bInit)
		{
			bInit = true;
			LastLocation = Loc;
			LastYaw = Yaw;
			Phase = float(GetTypeHash(Actor->GetFName()) % 628u) / 100.f;
		}
		const float Speed = (Loc - LastLocation).Size() / Dt;
		const float YawRate = FMath::FindDeltaAngleDegrees(LastYaw, Yaw) / Dt;
		LastLocation = Loc;
		LastYaw = Yaw;

		const float SpeedN = FMath::Clamp((Speed - CruiseSpeed * 0.3f) / FMath::Max(FastSpeed - CruiseSpeed * 0.3f, 1.f), 0.f, 1.f);
		const float TurnN = FMath::Clamp(FMath::Abs(YawRate) / 120.f, 0.f, 1.f);
		// Idle fish still fin gently; fast or turning fish beat hard.
		const float Hz = FMath::Lerp(TailHz.X, TailHz.Y, FMath::Max(SpeedN, TurnN * 0.6f));
		Phase = FMath::Fmod(Phase + Dt * 2.f * PI * Hz, 2.f * PI * 64.f);
		const float WantAmp = 0.55f + 0.55f * SpeedN + 0.35f * TurnN;
		Amp = FMath::FInterpTo(Amp, WantAmp, Dt, 4.f);
		Bank = FMath::FInterpTo(Bank, FMath::Clamp(-YawRate * 0.18f, -30.f, 30.f), Dt, 3.f);

		Mesh->SetCustomPrimitiveDataFloat(0, Phase);
		Mesh->SetCustomPrimitiveDataFloat(1, Amp);
		return Bank;
	}
};
