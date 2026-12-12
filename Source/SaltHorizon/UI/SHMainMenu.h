// Salt Horizon — R0 single-player main menu (new game, continue, settings, credits, quit), laid out in C++.

#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "GameFramework/PlayerController.h"
#include "SHMainMenu.generated.h"

class UButton;
class UTextBlock;
class UVerticalBox;
class UWidget;
class USHSettingsMenu;

/** One credits section: a heading and its lines (Content/SaltHorizon/Data/Credits.json). */
struct FSHCreditsSection
{
	FString Title;
	TArray<FString> Lines;
};

UCLASS()
class SALTHORIZON_API USHMainMenu : public UUserWidget
{
	GENERATED_BODY()

public:
	DECLARE_DELEGATE(FOnSettings);
	FOnSettings OnSettingsRequested;

	/** Map that "Новая игра" and "Продолжить" open. */
	static const TCHAR* GameMap;

	/** Parses Credits.json; unit-tested. Returns false on broken JSON. */
	static bool ParseCredits(const FString& Json, TArray<FSHCreditsSection>& OutSections);

	void ShowMain();

	/** Scripted smoke test (sh.Smoke): 0 new game, 1 continue, 2 credits, 3 back. */
	void DebugPress(int32 Action);

protected:
	virtual void NativeOnInitialized() override;
	virtual FReply NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent) override;

private:
	UFUNCTION()
	void HandleNewGame();
	UFUNCTION()
	void HandleContinue();
	UFUNCTION()
	void HandleSettings();
	UFUNCTION()
	void HandleCredits();
	UFUNCTION()
	void HandleQuit();
	UFUNCTION()
	void HandleBack();

	void BuildCredits();

	UPROPERTY(Transient)
	TObjectPtr<UWidget> MainPanel;
	UPROPERTY(Transient)
	TObjectPtr<UWidget> CreditsPanel;
	UPROPERTY(Transient)
	TObjectPtr<UVerticalBox> CreditsList;
	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> NewGameCaption;
	UPROPERTY(Transient)
	TObjectPtr<UButton> ContinueButton;

	/** "Новая игра" over an existing save asks once more before deleting it. */
	bool bConfirmNewGame = false;
};

/** Player controller of L_MainMenu: no pawn, mouse cursor, the menu above the live bay camera. */
UCLASS()
class SALTHORIZON_API ASHMainMenuController : public APlayerController
{
	GENERATED_BODY()

public:
	ASHMainMenuController();

protected:
	virtual void BeginPlay() override;

private:
	void OpenSettings();
	void BackFromSettings();
	void Focus(UUserWidget* Widget);

	UPROPERTY(Transient)
	TObjectPtr<USHMainMenu> Menu;
	UPROPERTY(Transient)
	TObjectPtr<USHSettingsMenu> Settings;
};
