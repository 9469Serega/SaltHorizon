// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "SaltHorizonPlayerController.generated.h"

class UInputMappingContext;
class UUserWidget;
class USHHUDWidget;
class UInputAction;
class USHInventoryScreen;
class USHPauseMenu;
class USHSettingsMenu;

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

	/** Single player (R0): the one save slot of the game. */
	static const FString WorldSlot;

	/** Saves the player, rafts, buildings and dropped items into SlotName (default: WorldSlot). */
	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|Save")
	bool SaveGame(const FString& SlotName);

	/** Loads SlotName into the running world (call after the pawn is possessed). */
	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|Save")
	bool LoadGame(const FString& SlotName);

	/** Console: sh.Save / sh.Load (WorldSlot). */
	UFUNCTION(Exec)
	void ShSave();
	UFUNCTION(Exec)
	void ShLoad();

	/** Minutes between autosaves; 0 turns autosave off. */
	UPROPERTY(EditDefaultsOnly, Category = "Salt Horizon|Save")
	float AutosaveMinutes = 5.f;

	/** T64 menus: inventory with crafting (Tab), pause (Esc). */
	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|UI")
	void ToggleInventory();
	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|UI")
	void OpenPauseMenu();
	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|UI")
	void CloseMenus();
	/** Settings screen, opened from the pause menu; Back returns to the pause menu. */
	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|UI")
	void OpenSettings();
	/** R5: the journal (J) and the radio beacon's ending choice. */
	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|UI")
	void ToggleJournal();
	void OpenEndingChoice();
	bool IsJournalOpen() const;
	bool IsEndingOpen() const;

	/** True while a full-screen menu has the mouse (inventory or pause). */
	UFUNCTION(BlueprintPure, Category = "Salt Horizon|UI")
	bool IsMenuOpen() const;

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

	/** T64: Tab opens the inventory with crafting, Esc the pause menu (actions in /Game/Input/Actions). */
	UPROPERTY(EditDefaultsOnly, Category="UI")
	TObjectPtr<UInputAction> InventoryAction;
	UPROPERTY(EditDefaultsOnly, Category="UI")
	TObjectPtr<UInputAction> PauseAction;
	UPROPERTY(Transient)
	TObjectPtr<USHInventoryScreen> InventoryScreen;
	UPROPERTY(Transient)
	TObjectPtr<USHPauseMenu> PauseMenu;
	UPROPERTY(Transient)
	TObjectPtr<USHSettingsMenu> SettingsMenu;
	UPROPERTY(Transient)
	TObjectPtr<class USHJournalScreen> JournalScreen;
	UPROPERTY(Transient)
	TObjectPtr<class USHEndingScreen> EndingScreen;
	/** R5: J is mapped at runtime (no asset needed). */
	UPROPERTY(Transient)
	TObjectPtr<UInputAction> JournalAction;
	UPROPERTY(Transient)
	TObjectPtr<UInputMappingContext> StoryMappingContext;
	void FocusMenu(class UUserWidget* Widget);
	void BackFromSettings();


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

	void Autosave();
	/** Main menu "Продолжить" opens the island with ?SHLoad: load once the pawn is there. */
	void LoadFromMenuIfRequested();
	bool bLoadRequested = false;
	FTimerHandle AutosaveTimer;
	FTimerHandle LoadTimer;
public:
	void ShowToast(const FText& Message, float Seconds = 3.5f);
};
