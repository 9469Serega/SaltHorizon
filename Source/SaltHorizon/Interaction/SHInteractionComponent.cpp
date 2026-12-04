#include "Interaction/SHInteractionComponent.h"
#include "Interaction/SHInteractable.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/Controller.h"
#include "Engine/World.h"
#include "CollisionQueryParams.h"
#include "CollisionShape.h"

USHInteractionComponent::USHInteractionComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickInterval = 0.1f;
	SetIsReplicatedByDefault(true);
}

bool USHInteractionComponent::GetEyes(FVector& OutLocation, FRotator& OutRotation) const
{
	const APawn* Pawn = Cast<APawn>(GetOwner());
	if (!Pawn)
	{
		return false;
	}
	if (const AController* Controller = Pawn->GetController())
	{
		Controller->GetPlayerViewPoint(OutLocation, OutRotation);
		return true;
	}
	OutLocation = Pawn->GetPawnViewLocation();
	OutRotation = Pawn->GetViewRotation();
	return true;
}

AActor* USHInteractionComponent::TraceForInteractable() const
{
	FVector Eyes;
	FRotator Rot;
	if (!GetEyes(Eyes, Rot))
	{
		return nullptr;
	}
	const FVector End = Eyes + Rot.Vector() * InteractDistance;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHInteract), false, GetOwner());
	FHitResult Hit;
	if (!GetWorld()->SweepSingleByChannel(Hit, Eyes, End, FQuat::Identity, TraceChannel, FCollisionShape::MakeSphere(TraceRadius), Params))
	{
		return nullptr;
	}
	AActor* Actor = Hit.GetActor();
	return (Actor && Actor->Implements<USHInteractable>()) ? Actor : nullptr;
}

void USHInteractionComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	const APawn* Pawn = Cast<APawn>(GetOwner());
	if (Pawn && Pawn->IsLocallyControlled())
	{
		UpdateFocus();
	}
}

void USHInteractionComponent::UpdateFocus()
{
	AActor* NewFocus = TraceForInteractable();
	AActor* Owner = GetOwner();
	if (NewFocus && !ISHInteractable::Execute_CanInteract(NewFocus, Owner))
	{
		NewFocus = nullptr;
	}
	const FText NewPrompt = NewFocus ? ISHInteractable::Execute_GetInteractionPrompt(NewFocus, Owner) : FText::GetEmpty();

	if (NewFocus != FocusedActor.Get() || !NewPrompt.EqualTo(FocusedPrompt))
	{
		FocusedActor = NewFocus;
		FocusedPrompt = NewPrompt;
		OnFocusChanged.Broadcast(NewFocus, NewPrompt);
	}
}

void USHInteractionComponent::TryInteract()
{
	AActor* Target = FocusedActor.Get();
	if (!Target)
	{
		return;
	}
	if (GetOwner()->HasAuthority())
	{
		PerformInteract(Target);
	}
	else
	{
		ServerInteract(Target);
	}
}

void USHInteractionComponent::ServerInteract_Implementation(AActor* Target)
{
	PerformInteract(Target);
}

bool USHInteractionComponent::CanInteractWith(AActor* Target) const
{
	if (!IsValid(Target) || !Target->Implements<USHInteractable>())
	{
		return false;
	}
	FVector Eyes;
	FRotator Rot;
	if (!GetEyes(Eyes, Rot))
	{
		return false;
	}
	// Generous on the server: lag and the target's size.
	FVector Origin, Extent;
	Target->GetActorBounds(true, Origin, Extent);
	const float Allowed = InteractDistance + Extent.Size() + 100.f;
	if (FVector::DistSquared(Eyes, Origin) > FMath::Square(Allowed))
	{
		return false;
	}
	return ISHInteractable::Execute_CanInteract(Target, GetOwner());
}

void USHInteractionComponent::PerformInteract(AActor* Target)
{
	if (CanInteractWith(Target))
	{
		ISHInteractable::Execute_Interact(Target, GetOwner());
	}
}
