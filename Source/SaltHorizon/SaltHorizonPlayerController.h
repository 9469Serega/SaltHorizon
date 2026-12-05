// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "SaltHorizonPlayerController.generated.h"

class UInputMappingContext;
class UUserWidget;
class USHHUDWidget;

/**
 *  Simple first person Player Controller
 *  Manages the input mapping context.
 *  Overrides the Player Camera Manager class.
 */
UCLASS(abstract, config="Game")
class SALTHORIZON_API ASaltHorizonPlayerController : public APlayerController
{
	GENERATED_BODY()
	
public:

	/** Constructor */
	ASaltHorizonPlayerController();

	/** Owning client requests a server save of all connected player records. */
	UFUNCTION(BlueprintCallable, Server, Reliable, Category = "Salt Horizon|Save")
	void ServerRequestSave(const FString& SlotName);

	/** Owning client requests the server to load this player's record after possession. */
	UFUNCTION(BlueprintCallable, Server, Reliable, Category = "Salt Horizon|Save")
	void ServerRequestLoad(const FString& SlotName);

protected:

	/** Input Mapping Contexts */
	UPROPERTY(EditAnywhere, Category="Input|Input Mappings")
	TArray<UInputMappingContext*> DefaultMappingContexts;

	/** Input Mapping Contexts */
	UPROPERTY(EditAnywhere, Category="Input|Input Mappings")
	TArray<UInputMappingContext*> MobileExcludedMappingContexts;

	/** Mobile controls widget to spawn */
	UPROPERTY(EditAnywhere, Category="Input|Touch Controls")
	TSubclassOf<UUserWidget> MobileControlsWidgetClass;

	/** HUD class assigned by BP_FirstPersonPlayerController. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="UI")
	TSubclassOf<USHHUDWidget> HUDWidgetClass;

	/** T64: use the modern HUD laid out in C++ (USHHUDWidget builds its own tree) instead of HUDWidgetClass. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="UI")
	bool bUseNativeHUD = true;

	/** Pointer to the mobile controls widget */
	UPROPERTY()
	TObjectPtr<UUserWidget> MobileControlsWidget;

	/** Created HUD widget for the local player. */
	UPROPERTY(Transient)
	TObjectPtr<USHHUDWidget> HUDWidget;

	/** If true, the player will use UMG touch controls even if not playing on mobile platforms */
	UPROPERTY(EditAnywhere, Config, Category = "Input|Touch Controls")
	bool bForceTouchControls = false;

	/** Gameplay initialization */
	virtual void BeginPlay() override;

	/** Input mapping context setup */
	virtual void SetupInputComponent() override;

	/** Returns true if the player should use UMG touch controls */
	bool ShouldUseTouchControls() const;
	void CreateHUDWidget();

	UFUNCTION()
	void HandlePossessedPawnChanged(APawn* PreviousPawn, APawn* NewPawn);
};
