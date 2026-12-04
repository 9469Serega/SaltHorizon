// Salt Horizon — pure validation rules for saved raft state.

#pragma once

#include "CoreMinimal.h"
#include "Building/SHRaft.h"

namespace FSHRaftSaveRules
{
	inline constexpr int32 MaxRaftPieces = 2048;
	inline constexpr int32 MaxSavedRafts = 64;
	inline constexpr int32 MaxCellCoordinate = 1000;
	inline constexpr float MaxWorldCoordinateCm = 10000000.f;
	inline constexpr float MaxPieceOffsetCm = 100.f;
	inline constexpr float MaxDriftSpeedCmPerSecond = 1000.f;
	inline constexpr float MaxDeckAboveWaterCm = 300.f;

	inline bool IsSafeCell(const FIntVector& Cell)
	{
		return Cell.X >= -MaxCellCoordinate && Cell.X <= MaxCellCoordinate
			&& Cell.Y >= -MaxCellCoordinate && Cell.Y <= MaxCellCoordinate
			&& Cell.Z >= 0 && Cell.Z <= 6;
	}

	inline bool IsSafeTransform(const FTransform& Transform)
	{
		const FVector Location = Transform.GetLocation();
		const FQuat Rotation = Transform.GetRotation();
		const FVector Scale = Transform.GetScale3D();
		const float RotationSizeSquared = Rotation.SizeSquared();
		const auto IsFiniteVector = [](const FVector& Value)
		{
			return FMath::IsFinite(Value.X) && FMath::IsFinite(Value.Y) && FMath::IsFinite(Value.Z);
		};

		if (!IsFiniteVector(Location) || !IsFiniteVector(Scale)
			|| !FMath::IsFinite(Rotation.X) || !FMath::IsFinite(Rotation.Y)
			|| !FMath::IsFinite(Rotation.Z) || !FMath::IsFinite(Rotation.W)
			|| !FMath::IsFinite(RotationSizeSquared))
		{
			return false;
		}

		const float MinScale = 0.1f;
		const float MaxScale = 10.f;
		return FMath::Abs(Location.X) <= MaxWorldCoordinateCm
			&& FMath::Abs(Location.Y) <= MaxWorldCoordinateCm
			&& FMath::Abs(Location.Z) <= MaxWorldCoordinateCm
			&& FMath::IsNearlyEqual(RotationSizeSquared, 1.f, 0.01f)
			&& FMath::Abs(Scale.X) >= MinScale && FMath::Abs(Scale.X) <= MaxScale
			&& FMath::Abs(Scale.Y) >= MinScale && FMath::Abs(Scale.Y) <= MaxScale
			&& FMath::Abs(Scale.Z) >= MinScale && FMath::Abs(Scale.Z) <= MaxScale;
	}

	inline FSHRaftPiece NormalizePiece(FSHRaftPiece Piece, float MaxHealth, bool bSupportsDoor)
	{
		const float SafeMaxHealth = FMath::IsFinite(MaxHealth) ? FMath::Max(MaxHealth, 1.f) : 100.f;
		Piece.Health = FMath::IsFinite(Piece.Health) && Piece.Health > 0.f
			? FMath::Clamp(Piece.Health, 0.f, SafeMaxHealth)
			: SafeMaxHealth;

		const auto ClampOffset = [](float Value)
		{
			return FMath::IsFinite(Value) ? FMath::Clamp(Value, -MaxPieceOffsetCm, MaxPieceOffsetCm) : 0.f;
		};
		Piece.Offset = FVector(ClampOffset(Piece.Offset.X), ClampOffset(Piece.Offset.Y), ClampOffset(Piece.Offset.Z));
		Piece.Yaw = FMath::IsFinite(Piece.Yaw) ? FMath::UnwindDegrees(Piece.Yaw) : 0.f;
		Piece.bDoorOpen = bSupportsDoor && Piece.bDoorOpen;
		return Piece;
	}

	inline FVector NormalizeDrift(const FVector& Drift)
	{
		const auto ClampSpeed = [](float Value)
		{
			return FMath::IsFinite(Value) ? FMath::Clamp(Value, -MaxDriftSpeedCmPerSecond, MaxDriftSpeedCmPerSecond) : 0.f;
		};
		return FVector(ClampSpeed(Drift.X), ClampSpeed(Drift.Y), ClampSpeed(Drift.Z));
	}

	inline float NormalizeDeckAboveWater(float Value)
	{
		return FMath::IsFinite(Value) ? FMath::Clamp(Value, 0.f, MaxDeckAboveWaterCm) : 18.f;
	}
}
