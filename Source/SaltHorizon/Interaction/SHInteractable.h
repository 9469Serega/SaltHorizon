// Salt Horizon — anything the player can use with the interact key (E):
// pick up, open, sit, cut down... Implement in C++ or in Blueprint.

#pragma once

#include "CoreMinimal.h"
#include "UObject/Interface.h"
#include "SHInteractable.generated.h"

UINTERFACE(MinimalAPI, Blueprintable)
class USHInteractable : public UInterface
{
	GENERATED_BODY()
};

class SALTHORIZON_API ISHInteractable
{
	GENERATED_BODY()

public:
	/** Hint under the crosshair, e.g. "E — подобрать кокос". Called on the local client. */
	UFUNCTION(BlueprintNativeEvent, BlueprintCallable, Category = "Interaction")
	FText GetInteractionPrompt(AActor* Interactor) const;

	/** Can this interactor use it right now. Called on the client (hint) and on the server (check). */
	UFUNCTION(BlueprintNativeEvent, BlueprintCallable, Category = "Interaction")
	bool CanInteract(AActor* Interactor) const;

	/** Do it. Called on the server only. */
	UFUNCTION(BlueprintNativeEvent, BlueprintCallable, Category = "Interaction")
	void Interact(AActor* Interactor);

	virtual FText GetInteractionPrompt_Implementation(AActor* Interactor) const;
	virtual bool CanInteract_Implementation(AActor* Interactor) const;
	virtual void Interact_Implementation(AActor* Interactor);
};
