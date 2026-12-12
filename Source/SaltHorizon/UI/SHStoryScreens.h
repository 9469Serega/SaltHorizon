// Salt Horizon — R5 screens: the journal (J) and the radio beacon's ending choice.

#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "SHStoryScreens.generated.h"

class UVerticalBox;
class UTextBlock;

/** The survivor's journal: day and time, the tide table, the three trials, found camp pages and bottle notes. */
UCLASS()
class SALTHORIZON_API USHJournalScreen : public UUserWidget
{
	GENERATED_BODY()

public:
	DECLARE_DELEGATE(FOnClose);
	FOnClose OnCloseRequested;

	void Refresh();

	/** "03:00 — прилив" lines for the tide table (tests). */
	static FString TideLine(double Hours, bool bHigh);

protected:
	virtual void NativeOnInitialized() override;
	virtual FReply NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent) override;

private:
	UPROPERTY(Transient)
	TObjectPtr<UVerticalBox> Body;
	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> Header;
};

/** The radio beacon works: call for help (epilogue, back to the main menu) or stay on the islands. */
UCLASS()
class SALTHORIZON_API USHEndingScreen : public UUserWidget
{
	GENERATED_BODY()

public:
	DECLARE_DELEGATE(FOnClose);
	FOnClose OnCloseRequested;

	UFUNCTION()
	void HandleRescue();
	UFUNCTION()
	void HandleStay();
	UFUNCTION()
	void HandleMainMenu();

protected:
	virtual void NativeOnInitialized() override;
	virtual FReply NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent) override;

private:
	void ShowEpilogue(bool bRescue);

	UPROPERTY(Transient)
	TObjectPtr<UVerticalBox> List;
};
