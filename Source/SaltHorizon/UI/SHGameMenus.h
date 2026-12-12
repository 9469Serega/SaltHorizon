// Salt Horizon — T64 in-game screens built in C++ with the shared glass style (SHUIStyle.h):
// the inventory with crafting (Tab) and the pause menu (Esc).

#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "SHGameMenus.generated.h"

class ASHCharacter;
class UBorder;
class UImage;
class UScrollBox;
class UTextBlock;
class UUniformGridPanel;
class USHCraftingComponent;
class USHInventoryComponent;

/** Click target for a crafting row or an inventory slot (UButton::OnClicked has no parameters). */
UCLASS()
class SALTHORIZON_API USHMenuClickTarget : public UObject
{
	GENERATED_BODY()

public:
	FName Recipe;
	int32 SlotIndex = INDEX_NONE;
	TWeakObjectPtr<class USHInventoryScreen> Screen;

	UFUNCTION()
	void HandleClicked();
};

/** Inventory grid on the left, recipe list on the right, craft queue below. Tab or Esc closes it. */
UCLASS()
class SALTHORIZON_API USHInventoryScreen : public UUserWidget
{
	GENERATED_BODY()

public:
	void SetCharacter(ASHCharacter* InCharacter);
	void Refresh();
	void OnRecipeClicked(FName Recipe);
	void OnSlotClicked(int32 SlotIndex);

	/** Close request (Tab/Esc); the controller restores game input. */
	DECLARE_DELEGATE(FOnCloseRequested);
	FOnCloseRequested OnCloseRequested;

protected:
	virtual void NativeOnInitialized() override;
	virtual void NativeDestruct() override;
	virtual FReply NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent) override;

private:
	void BuildTree();
	void RebuildSlots();
	void RebuildRecipes();
	void RebuildQueue();
	/** R1: "R — починить: …" when a worn tool is picked. */
	void UpdateRepairHint();
	static FText SlotTooltip(const struct FSHItemRow& Row, const struct FSHItemStack& Stack);
	UFUNCTION()
	void HandleInventoryChanged();
	UFUNCTION()
	void HandleQueueChanged();

	TWeakObjectPtr<ASHCharacter> Character;
	TWeakObjectPtr<USHInventoryComponent> Inventory;
	TWeakObjectPtr<USHCraftingComponent> Crafting;

	UPROPERTY(Transient)
	TObjectPtr<UUniformGridPanel> SlotGrid;
	UPROPERTY(Transient)
	TObjectPtr<UScrollBox> RecipeList;
	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> QueueText;
	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> HintText;
	UPROPERTY(Transient)
	TArray<TObjectPtr<USHMenuClickTarget>> ClickTargets;
	int32 PendingMoveFrom = INDEX_NONE;
};

/** Click target for a settings arrow (row, direction). */
UCLASS()
class SALTHORIZON_API USHSettingsClick : public UObject
{
	GENERATED_BODY()

public:
	int32 Row = 0;
	int32 Direction = 0;
	TWeakObjectPtr<class USHSettingsMenu> Menu;

	UFUNCTION()
	void HandleClicked();
};

/** Settings: graphics (UGameUserSettings), mouse, field of view, volume. Apply saves; Back/Esc discards. */
UCLASS()
class SALTHORIZON_API USHSettingsMenu : public UUserWidget
{
	GENERATED_BODY()

public:
	DECLARE_DELEGATE(FOnBack);
	FOnBack OnBackRequested;

	/** Re-read the stored settings into the working copy (called each time the screen opens). */
	void LoadWorkingCopy();
	void StepRow(int32 Row, int32 Direction);

protected:
	virtual void NativeOnInitialized() override;
	virtual FReply NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent) override;

private:
	struct FRow
	{
		FText Label;
		TFunction<FText()> Value;
		TFunction<void(int32)> Step;
	};
	void BuildRows();
	void RefreshValues();
	UFUNCTION()
	void HandleApply();
	UFUNCTION()
	void HandleBack();
	UFUNCTION()
	void HandleDefaults();

	TArray<FRow> Rows;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UTextBlock>> ValueTexts;
	UPROPERTY(Transient)
	TArray<TObjectPtr<USHSettingsClick>> Clicks;

	// Working copy
	int32 Quality = 3;
	int32 ResolutionIndex = 0;
	TArray<FIntPoint> Resolutions;
	int32 WindowMode = 0;
	bool bVSync = false;
	int32 FrameLimitIndex = 4;
	bool bShowFPS = false;
	float Sensitivity = 1.f;
	bool bInvertY = false;
	float FieldOfView = 90.f;
	float Volume = 1.f;
};

/** Pause menu: resume, save, settings, back to the main menu (saves), quit (saves). Esc resumes. */
UCLASS()
class SALTHORIZON_API USHPauseMenu : public UUserWidget
{
	GENERATED_BODY()

public:
	DECLARE_DELEGATE(FOnResume);
	FOnResume OnResumeRequested;
	DECLARE_DELEGATE(FOnSettings);
	FOnSettings OnSettingsRequested;

protected:
	virtual void NativeOnInitialized() override;
	virtual FReply NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent) override;

private:
	UFUNCTION()
	void HandleResume();
	UFUNCTION()
	void HandleSettings();
	UFUNCTION()
	void HandleSave();
	UFUNCTION()
	void HandleMainMenu();
	UFUNCTION()
	void HandleQuit();
};
