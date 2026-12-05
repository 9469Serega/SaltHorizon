// Salt Horizon — bounded pure rules for barracuda targeting and steering.

#pragma once

#include "CoreMinimal.h"

namespace SHBarracudaRules
{
	inline bool IsFiniteVector(const FVector& Value)
	{
		return FMath::IsFinite(Value.X) && FMath::IsFinite(Value.Y) && FMath::IsFinite(Value.Z);
	}

	inline bool CanAcquireTarget(bool bTargetAlive, bool bTargetSwimming, float DistanceSquared, float SearchRadius)
	{
		if (!bTargetAlive || !bTargetSwimming || !FMath::IsFinite(DistanceSquared) || DistanceSquared < 0.f
			|| !FMath::IsFinite(SearchRadius) || SearchRadius <= 0.f)
		{
			return false;
		}

		const float SearchRadiusSquared = FMath::Square(SearchRadius);
		return FMath::IsFinite(SearchRadiusSquared) && DistanceSquared <= SearchRadiusSquared;
	}

	inline bool CanAttack(bool bTargetAlive, bool bTargetSwimming, float DistanceSquared, float AttackRadius,
		float Now, float NextAttackTime)
	{
		return CanAcquireTarget(bTargetAlive, bTargetSwimming, DistanceSquared, AttackRadius)
			&& FMath::IsFinite(Now) && FMath::IsFinite(NextAttackTime) && Now >= NextAttackTime;
	}

	inline FVector SteerToward(const FVector& Velocity, const FVector& From, const FVector& Target,
		float Speed, float TurnRate, float DeltaSeconds)
	{
		if (!IsFiniteVector(Velocity) || !IsFiniteVector(From) || !IsFiniteVector(Target)
			|| !FMath::IsFinite(Speed) || Speed <= 0.f || !FMath::IsFinite(TurnRate) || TurnRate < 0.f
			|| !FMath::IsFinite(DeltaSeconds) || DeltaSeconds <= 0.f)
		{
			return FVector::ZeroVector;
		}

		const FVector Want = (Target - From).GetSafeNormal();
		if (Want.IsNearlyZero())
		{
			return FVector::ZeroVector;
		}

		const FVector Current = Velocity.IsNearlyZero() ? Want : Velocity.GetSafeNormal();
		const float Angle = FMath::Acos(FMath::Clamp(FVector::DotProduct(Current, Want), -1.f, 1.f));
		const float MaxTurn = TurnRate * DeltaSeconds;
		FVector Direction = Want;
		if (Angle > MaxTurn && Angle > KINDA_SMALL_NUMBER)
		{
			const float Alpha = FMath::Clamp(MaxTurn / Angle, 0.f, 1.f);
			Direction = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(Current, Want), Alpha).RotateVector(Current);
		}

		return Direction.GetSafeNormal() * Speed;
	}
}