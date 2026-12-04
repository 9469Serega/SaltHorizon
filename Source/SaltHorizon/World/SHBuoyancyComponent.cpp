#include "World/SHBuoyancyComponent.h"
#include "World/SHWaterSubsystem.h"
#include "Components/PrimitiveComponent.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"

USHBuoyancyComponent::USHBuoyancyComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickGroup = TG_PrePhysics;
}

float USHBuoyancyComponent::SubmergedFraction(float Depth, float Radius)
{
	if (Radius <= 0.f)
	{
		return Depth > 0.f ? 1.f : 0.f;
	}
	return FMath::Clamp((Depth + Radius) / (2.f * Radius), 0.f, 1.f);
}

FRotator USHBuoyancyComponent::CalculateWaveTilt(const TArray<FSHPontoon>& Samples, const TArray<float>& SurfaceHeights, float InMaxTiltDegrees)
{
	if (Samples.Num() < 3 || Samples.Num() != SurfaceHeights.Num())
	{
		return FRotator::ZeroRotator;
	}

	FVector2D Centre = FVector2D::ZeroVector;
	float MeanHeight = 0.f;
	for (int32 Index = 0; Index < Samples.Num(); ++Index)
	{
		Centre += FVector2D(Samples[Index].Offset.X, Samples[Index].Offset.Y);
		MeanHeight += SurfaceHeights[Index];
	}
	Centre /= static_cast<float>(Samples.Num());
	MeanHeight /= static_cast<float>(Samples.Num());

	float XX = 0.f;
	float XY = 0.f;
	float YY = 0.f;
	float XZ = 0.f;
	float YZ = 0.f;
	for (int32 Index = 0; Index < Samples.Num(); ++Index)
	{
		const float X = Samples[Index].Offset.X - Centre.X;
		const float Y = Samples[Index].Offset.Y - Centre.Y;
		const float Z = SurfaceHeights[Index] - MeanHeight;
		XX += X * X;
		XY += X * Y;
		YY += Y * Y;
		XZ += X * Z;
		YZ += Y * Z;
	}

	const float Determinant = XX * YY - XY * XY;
	if (FMath::Abs(Determinant) <= KINDA_SMALL_NUMBER)
	{
		return FRotator::ZeroRotator;
	}

	const float SlopeX = (XZ * YY - YZ * XY) / Determinant;
	const float SlopeY = (YZ * XX - XZ * XY) / Determinant;
	const float MaxTilt = FMath::Max(0.f, InMaxTiltDegrees);
	const float Pitch = FMath::Clamp(-FMath::RadiansToDegrees(FMath::Atan(SlopeX)), -MaxTilt, MaxTilt);
	const float Roll = FMath::Clamp(FMath::RadiansToDegrees(FMath::Atan(SlopeY)), -MaxTilt, MaxTilt);
	return FRotator(Pitch, 0.f, Roll);
}

UPrimitiveComponent* USHBuoyancyComponent::GetBody() const
{
	return GetOwner() ? Cast<UPrimitiveComponent>(GetOwner()->GetRootComponent()) : nullptr;
}

void USHBuoyancyComponent::BeginPlay()
{
	Super::BeginPlay();
	if (UPrimitiveComponent* Body = GetBody())
	{
		DryLinearDamping = Body->GetLinearDamping();
		DryAngularDamping = Body->GetAngularDamping();
		if (Pontoons.IsEmpty())
		{
			FSHPontoon Centre;
			Centre.Radius = FMath::Max(Body->Bounds.SphereRadius * 0.6f, 5.f);
			Pontoons.Add(Centre);
		}
	}
}

void USHBuoyancyComponent::SetInWater(UPrimitiveComponent* Body, bool bNowInWater)
{
	if (bNowInWater == bInWater)
	{
		return;
	}
	bInWater = bNowInWater;
	Body->SetLinearDamping(bInWater ? WaterLinearDamping : DryLinearDamping);
	Body->SetAngularDamping(bInWater ? WaterAngularDamping : DryAngularDamping);
}

void USHBuoyancyComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	AActor* OwnerActor = GetOwner();
	if (!OwnerActor || !OwnerActor->HasAuthority())
	{
		return;
	}
	const USHWaterSubsystem* Water = GetWorld()->GetSubsystem<USHWaterSubsystem>();
	if (!Water || !Water->HasSea())
	{
		return;
	}

	if (bFollowSurfaceKinematically)
	{
		if (Pontoons.IsEmpty())
		{
			return;
		}
		TArray<float> SurfaceHeights;
		SurfaceHeights.Reserve(Pontoons.Num());
		float MeanSurfaceZ = 0.f;
		const FTransform OwnerTransform = OwnerActor->GetActorTransform();
		for (const FSHPontoon& Pontoon : Pontoons)
		{
			const FVector SampleLocation = OwnerTransform.TransformPosition(Pontoon.Offset);
			const float SurfaceZ = Water->GetWaveSurfaceZ(SampleLocation);
			SurfaceHeights.Add(SurfaceZ);
			MeanSurfaceZ += SurfaceZ;
		}
		MeanSurfaceZ /= static_cast<float>(SurfaceHeights.Num());

		const FRotator WaveTilt = CalculateWaveTilt(Pontoons, SurfaceHeights, MaxTiltDegrees);
		FRotator TargetRotation = OwnerActor->GetActorRotation();
		TargetRotation.Pitch = WaveTilt.Pitch;
		TargetRotation.Roll = WaveTilt.Roll;
		FVector TargetLocation = OwnerActor->GetActorLocation();
		TargetLocation.Z = MeanSurfaceZ + SurfaceOffset;

		const float FollowSpeed = FMath::Max(0.f, KinematicFollowSpeed);
		const FVector NewLocation = FollowSpeed > 0.f ? FMath::VInterpTo(OwnerActor->GetActorLocation(), TargetLocation, DeltaTime, FollowSpeed) : TargetLocation;
		const FRotator NewRotation = FollowSpeed > 0.f ? FMath::RInterpTo(OwnerActor->GetActorRotation(), TargetRotation, DeltaTime, FollowSpeed) : TargetRotation;
		OwnerActor->SetActorLocationAndRotation(NewLocation, NewRotation, false, nullptr, ETeleportType::None);
		return;
	}

	UPrimitiveComponent* Body = GetBody();
	if (!Body || !Body->IsSimulatingPhysics() || Pontoons.IsEmpty())
	{
		return;
	}

	// Each pontoon carries an equal share of Buoyancy x weight when fully under.
	const float Weight = Body->GetMass() * -GetWorld()->GetGravityZ();
	const float PerPontoon = Weight * Buoyancy / Pontoons.Num();
	const FTransform& Xf = Body->GetComponentTransform();

	bool bAnyWet = false;
	for (const FSHPontoon& Pontoon : Pontoons)
	{
		const FVector At = Xf.TransformPosition(Pontoon.Offset);
		const float Depth = Water->GetWaveSurfaceZ(At) - At.Z;
		const float Fraction = SubmergedFraction(Depth, Pontoon.Radius);
		if (Fraction > 0.f)
		{
			bAnyWet = true;
			Body->AddForceAtLocation(FVector(0.f, 0.f, PerPontoon * Fraction), At);
		}
	}
	SetInWater(Body, bAnyWet);
}
