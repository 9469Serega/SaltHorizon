// Salt Horizon — pure swim rules (entering/leaving the water, wading, float height, climbing out).
// Kept free of engine state so they can be unit tested (SaltHorizon.Player.SwimRules).

#pragma once

#include "CoreMinimal.h"

namespace SHSwimRules
{
	/**
	 * Should a walking/falling character switch to swimming?
	 * @param WaterDepth       sea surface minus sea floor under the character (cm), <0 if no floor was found within reach.
	 * @param FeetImmersion    sea surface minus the bottom of the capsule (cm).
	 * @param CapsuleHeight    full capsule height (cm).
	 * @param EnterWaterDepth  swim when the water is at least this deep (cm), e.g. chest-deep.
	 * @param EnterImmersionFraction swim when this part of the body is under water (falling in, steep drop).
	 */
	inline bool ShouldStartSwimming(float WaterDepth, float FeetImmersion, float CapsuleHeight,
		float EnterWaterDepth, float EnterImmersionFraction)
	{
		if (!FMath::IsFinite(FeetImmersion) || !FMath::IsFinite(CapsuleHeight) || CapsuleHeight <= 0.f
			|| FeetImmersion <= 0.f)
		{
			return false; // feet are dry
		}
		const bool bBodyUnder = FeetImmersion >= CapsuleHeight * EnterImmersionFraction;
		if (!FMath::IsFinite(WaterDepth) || WaterDepth < 0.f)
		{
			// No floor within reach (open sea): swim as soon as the legs are in the water.
			return bBodyUnder || FeetImmersion >= CapsuleHeight * 0.35f;
		}
		return WaterDepth >= EnterWaterDepth || bBodyUnder;
	}

	/**
	 * Should a swimmer stand up and walk? Needs walkable ground in reach and shallow water.
	 * Use a smaller ExitWaterDepth than EnterWaterDepth so the state does not flicker.
	 */
	inline bool ShouldStopSwimming(bool bWalkableFloorInReach, float WaterDepth, float ExitWaterDepth)
	{
		return bWalkableFloorInReach && FMath::IsFinite(WaterDepth) && WaterDepth >= 0.f && WaterDepth < ExitWaterDepth;
	}

	/**
	 * Walking speed scale while wading: 1 on dry land, falls linearly to MinScale
	 * between WadeStart and WadeFull cm of water above the feet.
	 */
	inline float WadeSpeedScale(float FeetImmersion, float WadeStart, float WadeFull, float MinScale)
	{
		if (!FMath::IsFinite(FeetImmersion) || FeetImmersion <= WadeStart || WadeFull <= WadeStart)
		{
			return 1.f;
		}
		const float Alpha = FMath::Clamp((FeetImmersion - WadeStart) / (WadeFull - WadeStart), 0.f, 1.f);
		return FMath::Lerp(1.f, FMath::Clamp(MinScale, 0.05f, 1.f), Alpha);
	}

	/** Capsule-centre height that keeps the eyes EyesAboveWater cm above the (wavy) surface. */
	inline float FloatCenterZ(float SurfaceZ, float EyeOffsetFromCenter, float EyesAboveWater)
	{
		return SurfaceZ + EyesAboveWater - EyeOffsetFromCenter;
	}

	/**
	 * Can a swimmer climb onto a ledge (raft deck, rock) in front of them?
	 * @param LedgeHeightAboveWater top of the ledge minus the water surface (cm).
	 */
	inline bool CanClimbOut(float LedgeHeightAboveWater, float MaxClimbHeight, float LedgeNormalZ, float WalkableNormalZ)
	{
		return FMath::IsFinite(LedgeHeightAboveWater) && LedgeHeightAboveWater >= -20.f
			&& LedgeHeightAboveWater <= MaxClimbHeight && LedgeNormalZ >= WalkableNormalZ;
	}

	/** Upward launch speed (cm/s) to lift the feet from FeetZ to TargetZ + Clearance under gravity |GravityZ|. */
	inline float ClimbLaunchSpeed(float FeetZ, float TargetZ, float Clearance, float GravityZ)
	{
		const float Rise = FMath::Max(TargetZ + Clearance - FeetZ, 0.f);
		const float G = FMath::Abs(GravityZ);
		return G > KINDA_SMALL_NUMBER ? FMath::Sqrt(2.f * G * Rise) : 0.f;
	}
}
