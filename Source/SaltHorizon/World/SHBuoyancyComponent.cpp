#include "World/SHBuoyancyComponent.h"
#include "World/SHWaterSubsystem.h"
#include "Components/PrimitiveComponent.h"
#include "Engine/World.h"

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

	if (!GetOwner() || !GetOwner()->HasAuthority())
	{
		return;
	}
	UPrimitiveComponent* Body = GetBody();
	const USHWaterSubsystem* Water = GetWorld()->GetSubsystem<USHWaterSubsystem>();
	if (!Body || !Water || !Body->IsSimulatingPhysics() || Pontoons.IsEmpty())
	{
		return;
	}

	// Each pontoon carries an equal share of Buoyancy x weight when fully under.
	const float Weight = Body->GetMass() * -GetWorld()->GetGravityZ();
	const float PerPontoon = Weight * Buoyancy / Pontoons.Num();
	const FTransform& Xf = Body->GetComponentTransform();

	bool bAnyWet = false;
	for (const FSHPontoon& P : Pontoons)
	{
		const FVector At = Xf.TransformPosition(P.Offset);
		const float Depth = Water->GetWaterSurfaceZ(At) - At.Z;
		const float Fraction = SubmergedFraction(Depth, P.Radius);
		if (Fraction > 0.f)
		{
			bAnyWet = true;
			Body->AddForceAtLocation(FVector(0.f, 0.f, PerPontoon * Fraction), At);
		}
	}
	SetInWater(Body, bAnyWet);
}
