// Copyright Epic Games, Inc. All Rights Reserved.


#include "SaltHorizonPlayerController.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/LocalPlayer.h"
#include "InputMappingContext.h"
#include "Player/SHCharacter.h"
#include "UI/SHHUDWidget.h"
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

	if (IsLocalPlayerController())
	{
		OnPossessedPawnChanged.AddUniqueDynamic(this, &ASaltHorizonPlayerController::HandlePossessedPawnChanged);
		CreateHUDWidget();
	}

	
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

void ASaltHorizonPlayerController::CreateHUDWidget()
{
	const TSubclassOf<USHHUDWidget> ClassToUse = bUseNativeHUD ? TSubclassOf<USHHUDWidget>(USHHUDWidget::StaticClass()) : HUDWidgetClass;
	if (!IsLocalPlayerController() || HUDWidget || !ClassToUse)
	{
		return;
	}

	HUDWidget = CreateWidget<USHHUDWidget>(this, ClassToUse);
	if (!HUDWidget)
	{
		UE_LOG(LogSaltHorizon, Warning, TEXT("Could not create the HUD widget."));
		return;
	}

	HUDWidget->AddToPlayerScreen(0);
	HUDWidget->SetCharacter(Cast<ASHCharacter>(GetPawn()));
}

void ASaltHorizonPlayerController::HandlePossessedPawnChanged(APawn* PreviousPawn, APawn* NewPawn)
{
	static_cast<void>(PreviousPawn);
	if (!IsLocalPlayerController())
	{
		return;
	}

	CreateHUDWidget();
	if (HUDWidget)
	{
		HUDWidget->SetCharacter(Cast<ASHCharacter>(NewPawn));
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
		SaveSubsystem->SaveRafts(this, SlotName);
		SaveSubsystem->SaveBuildables(this, SlotName);
		SaveSubsystem->SavePickups(this, SlotName);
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
		SaveSubsystem->LoadRafts(this, SlotName);
		SaveSubsystem->LoadBuildables(this, SlotName);
		SaveSubsystem->LoadPickups(this, SlotName);
		SaveSubsystem->LoadPlayer(this, SlotName);
	}
}
