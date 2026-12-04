// Copyright Epic Games, Inc. All Rights Reserved.


#include "SaltHorizonPlayerController.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/LocalPlayer.h"
#include "InputMappingContext.h"
#include "SaltHorizonCameraManager.h"
#include "Blueprint/UserWidget.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "SaltHorizon.h"
#include "Save/SHPlayerSaveSubsystem.h"
#include "Widgets/Input/SVirtualJoystick.h"

ASaltHorizonPlayerController::ASaltHorizonPlayerController()
{
	// set the player camera manager class
	PlayerCameraManagerClass = ASaltHorizonCameraManager::StaticClass();
}

void ASaltHorizonPlayerController::BeginPlay()
{
	Super::BeginPlay();

	
	// only spawn touch controls on local player controllers
	if (IsLocalPlayerController() && ShouldUseTouchControls())
	{
		// spawn the mobile controls widget
		MobileControlsWidget = CreateWidget<UUserWidget>(this, MobileControlsWidgetClass);

		if (MobileControlsWidget)
		{
			// add the controls to the player screen
			MobileControlsWidget->AddToPlayerScreen(0);

		} else {

			UE_LOG(LogSaltHorizon, Error, TEXT("Could not spawn mobile controls widget."));

		}

	}
}

void ASaltHorizonPlayerController::SetupInputComponent()
{
	Super::SetupInputComponent();

	// only add IMCs for local player controllers
	if (IsLocalPlayerController())
	{
		// Add Input Mapping Context
		if (UEnhancedInputLocalPlayerSubsystem* Subsystem = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(GetLocalPlayer()))
		{
			for (UInputMappingContext* CurrentContext : DefaultMappingContexts)
			{
				Subsystem->AddMappingContext(CurrentContext, 0);
			}

			// only add these IMCs if we're not using mobile touch input
			if (!ShouldUseTouchControls())
			{
				for (UInputMappingContext* CurrentContext : MobileExcludedMappingContexts)
				{
					Subsystem->AddMappingContext(CurrentContext, 0);
				}
			}
		}
	}
	
}

bool ASaltHorizonPlayerController::ShouldUseTouchControls() const
{
	// are we on a mobile platform? Should we force touch?
	return SVirtualJoystick::ShouldDisplayTouchInterface() || bForceTouchControls;
}

void ASaltHorizonPlayerController::ServerRequestSave_Implementation(const FString& SlotName)
{
	if (!HasAuthority() || SlotName.Len() > 64)
	{
		return;
	}

	UWorld* World = GetWorld();
	UGameInstance* GameInstance = World ? World->GetGameInstance() : nullptr;
	USHPlayerSaveSubsystem* SaveSubsystem = GameInstance ? GameInstance->GetSubsystem<USHPlayerSaveSubsystem>() : nullptr;
	if (SaveSubsystem)
	{
		SaveSubsystem->SavePlayers(this, SlotName);
	}
}

void ASaltHorizonPlayerController::ServerRequestLoad_Implementation(const FString& SlotName)
{
	if (!HasAuthority() || SlotName.Len() > 64)
	{
		return;
	}

	UWorld* World = GetWorld();
	UGameInstance* GameInstance = World ? World->GetGameInstance() : nullptr;
	USHPlayerSaveSubsystem* SaveSubsystem = GameInstance ? GameInstance->GetSubsystem<USHPlayerSaveSubsystem>() : nullptr;
	if (SaveSubsystem)
	{
		SaveSubsystem->LoadPlayer(this, SlotName);
	}
}
