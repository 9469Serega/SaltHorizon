// Copyright Epic Games, Inc. All Rights Reserved.


#include "SaltHorizonPlayerController.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/LocalPlayer.h"
#include "InputMappingContext.h"
#include "Player/SHCharacter.h"
#include "UI/SHHUDWidget.h"
#include "UI/SHGameMenus.h"
#include "UI/SHSettings.h"
#include "EnhancedInputComponent.h"
#include "InputAction.h"
#include "Kismet/GameplayStatics.h"
#include "SaltHorizonCameraManager.h"
#include "UObject/ConstructorHelpers.h"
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

	static ConstructorHelpers::FObjectFinder<UInputAction> InventoryFinder(TEXT("/Game/Input/Actions/IA_Inventory.IA_Inventory"));
	static ConstructorHelpers::FObjectFinder<UInputAction> PauseFinder(TEXT("/Game/Input/Actions/IA_Pause.IA_Pause"));
	InventoryAction = InventoryFinder.Object;
	PauseAction = PauseFinder.Object;
}

void ASaltHorizonPlayerController::BeginPlay()
{
	Super::BeginPlay();

	if (IsLocalPlayerController())
	{
		OnPossessedPawnChanged.AddUniqueDynamic(this, &ASaltHorizonPlayerController::HandlePossessedPawnChanged);
		CreateHUDWidget();
		FSHPlayerSettings::Get().Apply(this);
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

		if (UEnhancedInputComponent* Enhanced = Cast<UEnhancedInputComponent>(InputComponent))
		{
			if (InventoryAction)
			{
				Enhanced->BindAction(InventoryAction, ETriggerEvent::Started, this, &ASaltHorizonPlayerController::ToggleInventory);
			}
			if (PauseAction)
			{
				Enhanced->BindAction(PauseAction, ETriggerEvent::Started, this, &ASaltHorizonPlayerController::OpenPauseMenu);
			}
		}
	}
	
}

bool ASaltHorizonPlayerController::IsMenuOpen() const
{
	return (InventoryScreen && InventoryScreen->IsInViewport()) || (PauseMenu && PauseMenu->IsInViewport())
		|| (SettingsMenu && SettingsMenu->IsInViewport());
}

void ASaltHorizonPlayerController::ToggleInventory()
{
	if (IsMenuOpen())
	{
		CloseMenus();
		return;
	}
	if (!InventoryScreen)
	{
		InventoryScreen = CreateWidget<USHInventoryScreen>(this, USHInventoryScreen::StaticClass());
		InventoryScreen->OnCloseRequested.BindUObject(this, &ASaltHorizonPlayerController::CloseMenus);
	}
	InventoryScreen->SetCharacter(Cast<ASHCharacter>(GetPawn()));
	InventoryScreen->AddToPlayerScreen(10);
	FInputModeUIOnly Mode;
	Mode.SetWidgetToFocus(InventoryScreen->TakeWidget());
	Mode.SetLockMouseToViewportBehavior(EMouseLockMode::LockAlways);
	SetInputMode(Mode);
	SetShowMouseCursor(true);
}

void ASaltHorizonPlayerController::OpenPauseMenu()
{
	if (IsMenuOpen())
	{
		CloseMenus();
		return;
	}
	if (!PauseMenu)
	{
		PauseMenu = CreateWidget<USHPauseMenu>(this, USHPauseMenu::StaticClass());
		PauseMenu->OnResumeRequested.BindUObject(this, &ASaltHorizonPlayerController::CloseMenus);
		PauseMenu->OnSettingsRequested.BindUObject(this, &ASaltHorizonPlayerController::OpenSettings);
	}
	PauseMenu->AddToPlayerScreen(20);
	FocusMenu(PauseMenu);
	// Pause only when nobody else shares the world (listen-server games keep running).
	if (GetNetMode() == NM_Standalone)
	{
		UGameplayStatics::SetGamePaused(this, true);
	}
}

void ASaltHorizonPlayerController::FocusMenu(UUserWidget* Widget)
{
	FInputModeUIOnly Mode;
	Mode.SetWidgetToFocus(Widget->TakeWidget());
	Mode.SetLockMouseToViewportBehavior(EMouseLockMode::LockAlways);
	SetInputMode(Mode);
	SetShowMouseCursor(true);
}

void ASaltHorizonPlayerController::OpenSettings()
{
	if (!SettingsMenu)
	{
		SettingsMenu = CreateWidget<USHSettingsMenu>(this, USHSettingsMenu::StaticClass());
		SettingsMenu->OnBackRequested.BindUObject(this, &ASaltHorizonPlayerController::BackFromSettings);
	}
	if (PauseMenu && PauseMenu->IsInViewport())
	{
		PauseMenu->RemoveFromParent();
	}
	if (!SettingsMenu->IsInViewport())
	{
		SettingsMenu->AddToPlayerScreen(30);
	}
	SettingsMenu->LoadWorkingCopy();
	FocusMenu(SettingsMenu);
	if (GetNetMode() == NM_Standalone)
	{
		UGameplayStatics::SetGamePaused(this, true);
	}
}

void ASaltHorizonPlayerController::BackFromSettings()
{
	if (SettingsMenu && SettingsMenu->IsInViewport())
	{
		SettingsMenu->RemoveFromParent();
	}
	if (PauseMenu)
	{
		PauseMenu->AddToPlayerScreen(20);
		FocusMenu(PauseMenu);
	}
	else
	{
		CloseMenus();
	}
}

void ASaltHorizonPlayerController::CloseMenus()
{
	if (SettingsMenu && SettingsMenu->IsInViewport())
	{
		SettingsMenu->RemoveFromParent();
	}
	if (InventoryScreen && InventoryScreen->IsInViewport())
	{
		InventoryScreen->RemoveFromParent();
		InventoryScreen->SetCharacter(nullptr);
	}
	if (PauseMenu && PauseMenu->IsInViewport())
	{
		PauseMenu->RemoveFromParent();
	}
	UGameplayStatics::SetGamePaused(this, false);
	SetInputMode(FInputModeGameOnly());
	SetShowMouseCursor(false);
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
