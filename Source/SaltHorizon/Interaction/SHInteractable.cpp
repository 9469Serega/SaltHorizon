#include "Interaction/SHInteractable.h"

FText ISHInteractable::GetInteractionPrompt_Implementation(AActor* Interactor) const
{
	return FText::GetEmpty();
}

bool ISHInteractable::CanInteract_Implementation(AActor* Interactor) const
{
	return true;
}

void ISHInteractable::Interact_Implementation(AActor* Interactor)
{
}
