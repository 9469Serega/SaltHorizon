// Salt Horizon — finds what the player looks at and uses it.
// The local player traces from the camera ten times a second; the hint goes to the HUD
// through OnFocusChanged. TryInteract asks the server, which checks distance and CanInteract.

#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "Engine/EngineTypes.h"
#include "SHInteractionComponent.generated.h"

DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FSHOnFocusChanged, AActor*, FocusedActor, FText, Prompt);

UCLASS(ClassGroup = (SaltHorizon), meta = (BlueprintSpawnableComponent))
class SALTHORIZON_API USHInteractionComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	USHInteractionComponent();

	/** Reach from the eyes, cm. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Interaction")
	float InteractDistance = 250.f;

	/** Radius of the trace, cm: small things are easier to hit. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Interaction")
	float TraceRadius = 10.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Interaction")
	TEnumAsByte<ECollisionChannel> TraceChannel = ECC_Visibility;

	/** Local player only: focus moved to another actor (or None), with its hint. */
	UPROPERTY(BlueprintAssignable, Category = "Interaction")
	FSHOnFocusChanged OnFocusChanged;

	UFUNCTION(BlueprintPure, Category = "Interaction")
	AActor* GetFocusedActor() const { return FocusedActor.Get(); }

	UFUNCTION(BlueprintPure, Category = "Interaction")
	FText GetFocusedPrompt() const { return FocusedPrompt; }

	/** Use the focused actor (local player). */
	UFUNCTION(BlueprintCallable, Category = "Interaction")
	void TryInteract();

	/** Server-side check: close enough and allowed. */
	bool CanInteractWith(AActor* Target) const;

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

protected:
	UFUNCTION(Server, Reliable)
	void ServerInteract(AActor* Target);

	void PerformInteract(AActor* Target);
	void UpdateFocus();
	AActor* TraceForInteractable() const;
	bool GetEyes(FVector& OutLocation, FRotator& OutRotation) const;

	TWeakObjectPtr<AActor> FocusedActor;
	FText FocusedPrompt;
};
