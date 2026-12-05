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

/** Pause menu: resume, back to the main menu, quit. Esc resumes. */
UCLASS()
class SALTHORIZON_API USHPauseMenu : public UUserWidget
{
	GENERATED_BODY()

public:
	DECLARE_DELEGATE(FOnResume);
	FOnResume OnResumeRequested;

protected:
	virtual void NativeOnInitialized() override;
	virtual FReply NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent) override;

private:
	UFUNCTION()
	void HandleResume();
	UFUNCTION()
	void HandleMainMenu();
	UFUNCTION()
	void HandleQuit();
};
