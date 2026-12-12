// Salt Horizon — local HUD bindings for survival, inventory, interaction and building.

#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "Survival/SHSurvivalComponent.h"
#include "SHHUDWidget.generated.h"

class ASHCharacter;
class UBorder;
class UHorizontalBox;
class UImage;
class UProgressBar;
class USizeBox;
class UTextBlock;
class UTexture2D;

UCLASS()
class SALTHORIZON_API USHHUDWidget : public UUserWidget
{
	GENERATED_BODY()

public:
	/** Bind this local HUD to the pawn controlled by its owning PlayerController. */
	void SetCharacter(ASHCharacter* NewCharacter);

	/** Short message in the top-right corner for a few seconds (saves, findings, warnings). */
	void ShowNotice(const FText& Message, float Seconds = 3.5f);

	/** R1: "Холодно 35.2° · Мокрый 80% · Кровотечение"; empty when all is well. Unit-tested. */
	static FText BodyStatusText(const FSHVitals& V);

	/** R2: "День 3 · 14:20". Unit-tested. */
	static FText ClockText(int32 Day, float Hour);

	/** R2: "Дождь · прилив · течение", Weather is ESHWeather as a byte. Unit-tested. */
	static FText SeaText(uint8 Weather, bool bTideRising, bool bStormSeason, bool bCurrent);

protected:
	virtual void NativeOnInitialized() override;
	virtual void NativeConstruct() override;
	virtual void NativeDestruct() override;

	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UProgressBar> Bar_Health;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_Health;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UProgressBar> Bar_Food;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_Food;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UProgressBar> Bar_Water;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_Water;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UProgressBar> Bar_Energy;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_Energy;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UHorizontalBox> Box_Oxygen;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UProgressBar> Bar_Oxygen;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_Oxygen;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UHorizontalBox> Box_Poison;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_Poison;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_HeldItem;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UHorizontalBox> Box_Hotbar;

	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Border_Slot_0;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Border_Slot_1;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Border_Slot_2;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Border_Slot_3;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Border_Slot_4;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Border_Slot_5;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Border_Slot_6;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Border_Slot_7;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Border_Slot_8;

	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotName_0;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotName_1;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotName_2;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotName_3;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotName_4;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotName_5;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotName_6;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotName_7;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotName_8;

	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotCount_0;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotCount_1;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotCount_2;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotCount_3;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotCount_4;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotCount_5;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotCount_6;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotCount_7;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_SlotCount_8;

	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UImage> Img_Crosshair;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Box_Prompt;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_Prompt;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<USizeBox> Box_HookCharge;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UProgressBar> Bar_HookCharge;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Box_BuildMode;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_BuildPiece;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Overlay_Death;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_DeathCause;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_RespawnHint;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UHorizontalBox> Box_Status;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_Status;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UBorder> Box_Notice;
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> Txt_Notice;
	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> Txt_Clock;
	UPROPERTY(Transient)
	TObjectPtr<UTextBlock> Txt_Sea;
	FString LastClockString;
	FString LastSeaString;
	void RefreshClock();

	UFUNCTION()
	void HandleVitalsChanged(const FSHVitals& NewVitals);
	UFUNCTION()
	void HandleDied(FName Cause);
	UFUNCTION()
	void HandleRevived();
	UFUNCTION()
	void HandleInventoryChanged();
	UFUNCTION()
	void HandleSelectedSlotChanged(int32 SlotIndex);
	UFUNCTION()
	void HandleFocusChanged(AActor* FocusedActor, FText Prompt);
	UFUNCTION()
	void HandleBuildModeChanged(bool bBuildMode, FName Piece);

private:
	/** T64: lay out the modern HUD in C++ when the widget has no designer tree (native class). */
	void BuildNativeTree();
	/** Icon texture for an item (/Game/SaltHorizon/UI/Icons/T_Icon_<item>), or null when it has none yet. */
	UTexture2D* FindItemIcon(FName Item);

	UPROPERTY(Transient)
	TArray<TObjectPtr<UImage>> SlotIcons;
	UPROPERTY(Transient)
	TMap<FName, TObjectPtr<UTexture2D>> IconCache;
	TSet<FName> MissingIcons;
	bool bNativeTree = false;

	void BindCharacterEvents();
	void UnbindCharacterEvents();
	void RefreshFromCharacter();
	void RefreshTransientIndicators();
	void UpdateVitals(const FSHVitals& NewVitals);
	void UpdateInventory();
	void UpdatePrompt(AActor* FocusedActor, const FText& Prompt);
	void UpdateBuildMode(bool bBuildMode, FName Piece);
	void UpdateDeathCountdown();
	void ClearHUD();

	TWeakObjectPtr<ASHCharacter> Character;
	FTimerHandle RefreshTimerHandle;
	FTimerHandle NoticeTimerHandle;
	float DeathEndTime = 0.f;
	FName CurrentDeathCause;
	bool bDeathVisible = false;
	bool bWidgetConstructed = false;
};
