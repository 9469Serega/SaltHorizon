// Salt Horizon — local HUD bindings and lightweight timed indicators.

#include "UI/SHHUDWidget.h"

#include "Building/SHBuildComponent.h"
#include "Components/Border.h"
#include "Components/HorizontalBox.h"
#include "Components/Image.h"
#include "Components/ProgressBar.h"
#include "Components/SizeBox.h"
#include "Components/TextBlock.h"
#include "Interaction/SHInteractionComponent.h"
#include "Inventory/SHInventoryComponent.h"
#include "Items/SHItemTypes.h"
#include "Player/SHCharacter.h"
#include "Player/SHCharacterMovementComponent.h"
#include "TimerManager.h"
#include "World/SHWeatherSubsystem.h"

namespace
{
	void SetMeter(UProgressBar* Bar, float Value)
	{
		if (Bar)
		{
			Bar->SetPercent(FMath::Clamp(Value / 100.f, 0.f, 1.f));
		}
	}

	void SetWholeNumber(UTextBlock* TextWidget, float Value)
	{
		if (TextWidget)
		{
			TextWidget->SetText(FText::AsNumber(FMath::Clamp(FMath::RoundToInt(Value), 0, 100)));
		}
	}

	void SetWidgetVisible(UWidget* Widget, bool bVisible)
	{
		if (Widget)
		{
			Widget->SetVisibility(bVisible ? ESlateVisibility::Visible : ESlateVisibility::Collapsed);
		}
	}

	FText DeathCauseText(FName Cause)
	{
		if (Cause == USHSurvivalComponent::CauseStarvation)
		{
			return NSLOCTEXT("SaltHorizonHUD", "DeathStarvation", "Голод");
		}
		if (Cause == USHSurvivalComponent::CauseThirst)
		{
			return NSLOCTEXT("SaltHorizonHUD", "DeathThirst", "Обезвоживание");
		}
		if (Cause == USHSurvivalComponent::CauseDrowned)
		{
			return NSLOCTEXT("SaltHorizonHUD", "DeathDrowned", "Утопление");
		}
		if (Cause == USHSurvivalComponent::CausePoison)
		{
			return NSLOCTEXT("SaltHorizonHUD", "DeathPoison", "Отравление");
		}
		if (Cause == USHSurvivalComponent::CauseBarracuda)
		{
			return NSLOCTEXT("SaltHorizonHUD", "DeathBarracuda", "Барракуда");
		}
		if (Cause == USHSurvivalComponent::CauseShark)
		{
			return NSLOCTEXT("SaltHorizonHUD", "DeathShark", "Акула");
		}
		if (Cause == USHSurvivalComponent::CauseCrab)
		{
			return NSLOCTEXT("SaltHorizonHUD", "DeathCrab", "Краб");
		}
		if (Cause == USHSurvivalComponent::CauseOctopus)
		{
			return NSLOCTEXT("SaltHorizonHUD", "DeathOctopus", "Осьминог");
		}
		if (Cause == USHSurvivalComponent::CauseHypothermia)
		{
			return NSLOCTEXT("SaltHorizonHUD", "DeathHypothermia", "Переохлаждение");
		}
		if (Cause == USHSurvivalComponent::CauseHeatstroke)
		{
			return NSLOCTEXT("SaltHorizonHUD", "DeathHeatstroke", "Тепловой удар");
		}
		if (Cause == USHSurvivalComponent::CauseBleeding)
		{
			return NSLOCTEXT("SaltHorizonHUD", "DeathBleeding", "Кровопотеря");
		}
		return NSLOCTEXT("SaltHorizonHUD", "DeathUnknown", "Вы погибли");
	}
}

void USHHUDWidget::NativeConstruct()
{
	Super::NativeConstruct();
	bWidgetConstructed = true;

	if (UWorld* World = GetWorld())
	{
		World->GetTimerManager().SetTimer(RefreshTimerHandle, this, &USHHUDWidget::RefreshTransientIndicators, 0.1f, true);
	}
	BindCharacterEvents();
	RefreshFromCharacter();
}

void USHHUDWidget::NativeDestruct()
{
	if (UWorld* World = GetWorld())
	{
		World->GetTimerManager().ClearTimer(RefreshTimerHandle);
	}
	UnbindCharacterEvents();
	bWidgetConstructed = false;
	Super::NativeDestruct();
}

void USHHUDWidget::SetCharacter(ASHCharacter* NewCharacter)
{
	if (Character.Get() == NewCharacter)
	{
		RefreshFromCharacter();
		return;
	}

	UnbindCharacterEvents();
	Character = NewCharacter;
	if (bWidgetConstructed)
	{
		BindCharacterEvents();
	}
	RefreshFromCharacter();
}

void USHHUDWidget::BindCharacterEvents()
{
	ASHCharacter* CurrentCharacter = Character.Get();
	if (!CurrentCharacter)
	{
		return;
	}

	if (USHSurvivalComponent* SurvivalComponent = CurrentCharacter->GetSurvival())
	{
		SurvivalComponent->OnVitalsChanged.AddUniqueDynamic(this, &USHHUDWidget::HandleVitalsChanged);
		SurvivalComponent->OnDied.AddUniqueDynamic(this, &USHHUDWidget::HandleDied);
		SurvivalComponent->OnRevived.AddUniqueDynamic(this, &USHHUDWidget::HandleRevived);
	}
	if (USHInventoryComponent* InventoryComponent = CurrentCharacter->GetInventory())
	{
		InventoryComponent->OnInventoryChanged.AddUniqueDynamic(this, &USHHUDWidget::HandleInventoryChanged);
		InventoryComponent->OnSelectedSlotChanged.AddUniqueDynamic(this, &USHHUDWidget::HandleSelectedSlotChanged);
	}
	if (USHInteractionComponent* InteractionComponent = CurrentCharacter->GetInteraction())
	{
		InteractionComponent->OnFocusChanged.AddUniqueDynamic(this, &USHHUDWidget::HandleFocusChanged);
	}
	if (USHBuildComponent* BuildComponent = CurrentCharacter->GetBuild())
	{
		BuildComponent->OnBuildModeChanged.AddUniqueDynamic(this, &USHHUDWidget::HandleBuildModeChanged);
	}
}

void USHHUDWidget::UnbindCharacterEvents()
{
	ASHCharacter* PreviousCharacter = Character.Get();
	if (!PreviousCharacter)
	{
		return;
	}

	if (USHSurvivalComponent* SurvivalComponent = PreviousCharacter->GetSurvival())
	{
		SurvivalComponent->OnVitalsChanged.RemoveDynamic(this, &USHHUDWidget::HandleVitalsChanged);
		SurvivalComponent->OnDied.RemoveDynamic(this, &USHHUDWidget::HandleDied);
		SurvivalComponent->OnRevived.RemoveDynamic(this, &USHHUDWidget::HandleRevived);
	}
	if (USHInventoryComponent* InventoryComponent = PreviousCharacter->GetInventory())
	{
		InventoryComponent->OnInventoryChanged.RemoveDynamic(this, &USHHUDWidget::HandleInventoryChanged);
		InventoryComponent->OnSelectedSlotChanged.RemoveDynamic(this, &USHHUDWidget::HandleSelectedSlotChanged);
	}
	if (USHInteractionComponent* InteractionComponent = PreviousCharacter->GetInteraction())
	{
		InteractionComponent->OnFocusChanged.RemoveDynamic(this, &USHHUDWidget::HandleFocusChanged);
	}
	if (USHBuildComponent* BuildComponent = PreviousCharacter->GetBuild())
	{
		BuildComponent->OnBuildModeChanged.RemoveDynamic(this, &USHHUDWidget::HandleBuildModeChanged);
	}
}

void USHHUDWidget::RefreshFromCharacter()
{
	ASHCharacter* CurrentCharacter = Character.Get();
	if (!CurrentCharacter)
	{
		ClearHUD();
		return;
	}

	if (USHSurvivalComponent* SurvivalComponent = CurrentCharacter->GetSurvival())
	{
		UpdateVitals(SurvivalComponent->GetVitals());
		if (SurvivalComponent->IsDead())
		{
			if (!bDeathVisible || CurrentDeathCause != SurvivalComponent->GetDeathCause())
			{
				HandleDied(SurvivalComponent->GetDeathCause());
			}
		}
		else
		{
			HandleRevived();
		}
	}
	else
	{
		HandleRevived();
		SetWidgetVisible(Box_Oxygen, false);
		SetWidgetVisible(Box_Poison, false);
	}
	UpdateInventory();
	if (USHInteractionComponent* InteractionComponent = CurrentCharacter->GetInteraction())
	{
		UpdatePrompt(InteractionComponent->GetFocusedActor(), InteractionComponent->GetFocusedPrompt());
	}
	else
	{
		UpdatePrompt(nullptr, FText::GetEmpty());
	}
	if (USHBuildComponent* BuildComponent = CurrentCharacter->GetBuild())
	{
		UpdateBuildMode(BuildComponent->IsBuilding(), BuildComponent->GetSelectedPiece());
	}
	else
	{
		UpdateBuildMode(false, NAME_None);
	}
	RefreshTransientIndicators();
}

FText USHHUDWidget::ClockText(int32 Day, float Hour)
{
	const int32 Minutes = FMath::Clamp(FMath::FloorToInt(Hour * 60.f), 0, 24 * 60 - 1);
	return FText::FromString(FString::Printf(TEXT("День %d · %02d:%02d"), FMath::Max(1, Day), Minutes / 60, Minutes % 60));
}

FText USHHUDWidget::SeaText(uint8 Weather, bool bTideRising, bool bStormSeason, bool bCurrent)
{
	static const TCHAR* Names[] = { TEXT("Ясно"), TEXT("Облачно"), TEXT("Дождь"), TEXT("Шторм") };
	FString Line = Names[FMath::Min<int32>(Weather, 3)];
	Line += bTideRising ? TEXT(" · прилив") : TEXT(" · отлив");
	if (bCurrent)
	{
		Line += TEXT(" · течение");
	}
	if (bStormSeason)
	{
		Line += TEXT(" · сезон штормов");
	}
	return FText::FromString(Line);
}

void USHHUDWidget::RefreshClock()
{
	UWorld* World = GetWorld();
	const USHWeatherSubsystem* Weather = World ? World->GetSubsystem<USHWeatherSubsystem>() : nullptr;
	if (!Weather || !Txt_Clock || !Txt_Sea)
	{
		return;
	}
	const ASHCharacter* CurrentCharacter = Character.Get();
	const bool bCurrent = CurrentCharacter && CurrentCharacter->GetCurrentPush().Size() > 25.f;
	const FText Clock = ClockText(Weather->GetDay(), Weather->GetHourOfDay());
	const FText Sea = SeaText(static_cast<uint8>(Weather->GetWeather()), Weather->IsTideRising(), Weather->IsStormSeason(), bCurrent);
	if (Clock.ToString() != LastClockString)
	{
		LastClockString = Clock.ToString();
		Txt_Clock->SetText(Clock);
	}
	if (Sea.ToString() != LastSeaString)
	{
		LastSeaString = Sea.ToString();
		Txt_Sea->SetText(Sea);
	}
}

void USHHUDWidget::RefreshTransientIndicators()
{
	RefreshClock();
	ASHCharacter* CurrentCharacter = Character.Get();
	if (!CurrentCharacter)
	{
		SetWidgetVisible(Box_HookCharge, false);
		return;
	}

	const float HookCharge = CurrentCharacter->GetHookCharge();
	SetWidgetVisible(Box_HookCharge, HookCharge > 0.01f);
	if (Bar_HookCharge)
	{
		Bar_HookCharge->SetPercent(FMath::Clamp(HookCharge, 0.f, 1.f));
	}
	if (USHSurvivalComponent* SurvivalComponent = CurrentCharacter->GetSurvival())
	{
		const FSHVitals Vitals = SurvivalComponent->GetVitals();
		const USHCharacterMovementComponent* MovementComponent = CurrentCharacter->GetSHMovement();
		const bool bHeadUnderwater = MovementComponent && MovementComponent->IsHeadUnderwater();
		SetWidgetVisible(Box_Oxygen, Vitals.Oxygen < 99.5f || bHeadUnderwater);
	}
	else
	{
		SetWidgetVisible(Box_Oxygen, false);
	}
	if (bDeathVisible)
	{
		UpdateDeathCountdown();
	}
}

void USHHUDWidget::UpdateVitals(const FSHVitals& NewVitals)
{
	SetMeter(Bar_Health, NewVitals.Health);
	SetWholeNumber(Txt_Health, NewVitals.Health);
	SetMeter(Bar_Food, NewVitals.Food);
	SetWholeNumber(Txt_Food, NewVitals.Food);
	SetMeter(Bar_Water, NewVitals.Water);
	SetWholeNumber(Txt_Water, NewVitals.Water);
	SetMeter(Bar_Energy, NewVitals.Energy);
	SetWholeNumber(Txt_Energy, NewVitals.Energy);
	SetMeter(Bar_Oxygen, NewVitals.Oxygen);
	SetWholeNumber(Txt_Oxygen, NewVitals.Oxygen);

	ASHCharacter* CurrentCharacter = Character.Get();
	const USHCharacterMovementComponent* MovementComponent = CurrentCharacter ? CurrentCharacter->GetSHMovement() : nullptr;
	const bool bHeadUnderwater = MovementComponent && MovementComponent->IsHeadUnderwater();
	SetWidgetVisible(Box_Oxygen, NewVitals.Oxygen < 99.5f || bHeadUnderwater);

	const FText Status = BodyStatusText(NewVitals);
	SetWidgetVisible(Box_Status, !Status.IsEmpty());
	if (Txt_Status)
	{
		Txt_Status->SetText(Status);
	}

	const bool bPoisoned = NewVitals.PoisonSeconds > 0.f;
	SetWidgetVisible(Box_Poison, bPoisoned);
	if (bPoisoned && Txt_Poison)
	{
		FFormatNamedArguments FormatArgs;
		FormatArgs.Add(TEXT("Seconds"), FText::AsNumber(FMath::CeilToInt(NewVitals.PoisonSeconds)));
		Txt_Poison->SetText(FText::Format(
			NSLOCTEXT("SaltHorizonHUD", "PoisonTimer", "Отравление ({Seconds} с) — выпей травяной чай"),
			FormatArgs));
	}
}

FText USHHUDWidget::BodyStatusText(const FSHVitals& V)
{
	TArray<FText> Parts;
	const FText Temp = FText::AsNumber(FMath::RoundToFloat(V.BodyTemp * 10.f) / 10.f);
	if (V.IsHypothermic())
	{
		Parts.Add(FText::Format(NSLOCTEXT("SaltHorizonHUD", "StatusHypo", "Переохлаждение {0}° — к костру, в сухое"), Temp));
	}
	else if (V.IsCold())
	{
		Parts.Add(FText::Format(NSLOCTEXT("SaltHorizonHUD", "StatusCold", "Холодно {0}°"), Temp));
	}
	else if (V.BodyTemp > 39.2f)
	{
		Parts.Add(FText::Format(NSLOCTEXT("SaltHorizonHUD", "StatusHeatstroke", "Тепловой удар {0}° — в тень или в воду"), Temp));
	}
	else if (V.IsOverheated())
	{
		Parts.Add(FText::Format(NSLOCTEXT("SaltHorizonHUD", "StatusHot", "Перегрев {0}° — жажда сильнее"), Temp));
	}
	if (V.Wetness >= 30.f)
	{
		Parts.Add(FText::Format(NSLOCTEXT("SaltHorizonHUD", "StatusWet", "Мокрый {0}%"), FText::AsNumber(FMath::RoundToInt(V.Wetness))));
	}
	if (V.BleedSeconds > 0.f)
	{
		Parts.Add(NSLOCTEXT("SaltHorizonHUD", "StatusBleeding", "Кровотечение — нужен бинт"));
	}
	return FText::Join(FText::FromString(TEXT(" · ")), Parts);
}

void USHHUDWidget::UpdateInventory()
{
	ASHCharacter* CurrentCharacter = Character.Get();
	USHInventoryComponent* InventoryComponent = CurrentCharacter ? CurrentCharacter->GetInventory() : nullptr;
	if (!InventoryComponent)
	{
		if (Txt_HeldItem)
		{
			Txt_HeldItem->SetText(FText::GetEmpty());
		}
		SetWidgetVisible(Box_Hotbar, false);
		return;
	}
	SetWidgetVisible(Box_Hotbar, true);

	UBorder* SlotBorders[] = {
		Border_Slot_0, Border_Slot_1, Border_Slot_2, Border_Slot_3, Border_Slot_4,
		Border_Slot_5, Border_Slot_6, Border_Slot_7, Border_Slot_8
	};
	UTextBlock* SlotNames[] = {
		Txt_SlotName_0, Txt_SlotName_1, Txt_SlotName_2, Txt_SlotName_3, Txt_SlotName_4,
		Txt_SlotName_5, Txt_SlotName_6, Txt_SlotName_7, Txt_SlotName_8
	};
	UTextBlock* SlotCounts[] = {
		Txt_SlotCount_0, Txt_SlotCount_1, Txt_SlotCount_2, Txt_SlotCount_3, Txt_SlotCount_4,
		Txt_SlotCount_5, Txt_SlotCount_6, Txt_SlotCount_7, Txt_SlotCount_8
	};

	// Native (T64) HUD: the slot border is a thin frame, accent when selected. Designer HUD: wooden tint.
	const FLinearColor SelectedColor = bNativeTree ? FLinearColor(1.f, 0.76f, 0.34f, 1.f) : FLinearColor(0.95f, 0.68f, 0.25f, 1.f);
	const FLinearColor DefaultColor = bNativeTree ? FLinearColor(1.f, 1.f, 1.f, 0.10f) : FLinearColor(0.45f, 0.34f, 0.22f, 0.85f);
	const TArray<FSHItemStack>& Slots = InventoryComponent->GetSlotsRef();
	const int32 SelectedSlot = InventoryComponent->GetSelectedSlot();
	for (int32 Index = 0; Index < 9; ++Index)
	{
		const FSHItemStack SlotStack = Slots.IsValidIndex(Index) ? Slots[Index] : FSHItemStack();
		const FSHItemRow* ItemRow = SlotStack.IsEmpty() ? nullptr : InventoryComponent->FindItemRow(SlotStack.Item);
		if (SlotBorders[Index])
		{
			SlotBorders[Index]->SetBrushColor(Index == SelectedSlot ? SelectedColor : DefaultColor);
		}
		UTexture2D* Icon = ItemRow && SlotIcons.IsValidIndex(Index) ? FindItemIcon(SlotStack.Item) : nullptr;
		if (SlotIcons.IsValidIndex(Index) && SlotIcons[Index])
		{
			if (Icon)
			{
				SlotIcons[Index]->SetBrushFromTexture(Icon);
				SlotIcons[Index]->SetDesiredSizeOverride(FVector2D(52.f, 52.f));
			}
			SlotIcons[Index]->SetVisibility(Icon ? ESlateVisibility::HitTestInvisible : ESlateVisibility::Collapsed);
		}
		if (SlotNames[Index])
		{
			// With an icon the name moves to the held-item caption; without one the slot shows the name.
			SlotNames[Index]->SetText(ItemRow && !Icon ? ItemRow->DisplayName : FText::GetEmpty());
		}
		if (SlotCounts[Index])
		{
			SlotCounts[Index]->SetText(SlotStack.Count > 1 ? FText::AsNumber(SlotStack.Count) : FText::GetEmpty());
		}
	}
	if (Txt_HeldItem)
	{
		const FSHItemRow* HeldItemRow = InventoryComponent->FindItemRow(InventoryComponent->GetHeldItem());
		Txt_HeldItem->SetText(HeldItemRow ? HeldItemRow->DisplayName : FText::GetEmpty());
	}
}

void USHHUDWidget::UpdatePrompt(AActor* FocusedActor, const FText& Prompt)
{
	const bool bShowPrompt = IsValid(FocusedActor) && !Prompt.IsEmpty();
	SetWidgetVisible(Box_Prompt, bShowPrompt);
	if (Txt_Prompt)
	{
		Txt_Prompt->SetText(bShowPrompt ? Prompt : FText::GetEmpty());
	}
}

void USHHUDWidget::UpdateBuildMode(bool bBuildMode, FName Piece)
{
	SetWidgetVisible(Box_BuildMode, bBuildMode);
	if (!bBuildMode || !Txt_BuildPiece)
	{
		return;
	}

	ASHCharacter* CurrentCharacter = Character.Get();
	USHBuildComponent* BuildComponent = CurrentCharacter ? CurrentCharacter->GetBuild() : nullptr;
	const FSHBuildPieceRow* BuildPieceRow = BuildComponent && BuildComponent->PieceTable
		? BuildComponent->PieceTable->FindRow<FSHBuildPieceRow>(Piece, TEXT("SHHUDWidget"), false)
		: nullptr;
	FText PieceText = BuildPieceRow ? BuildPieceRow->DisplayName : FText::FromString(Piece.ToString());
	if (PieceText.IsEmpty())
	{
		PieceText = FText::FromString(Piece.ToString());
	}

	FString CostSummary;
	if (BuildPieceRow)
	{
		USHInventoryComponent* InventoryComponent = CurrentCharacter ? CurrentCharacter->GetInventory() : nullptr;
		for (const TPair<FName, int32>& ItemCost : BuildPieceRow->Cost)
		{
			if (!CostSummary.IsEmpty())
			{
				CostSummary += TEXT(", ");
			}
			const FSHItemRow* ItemRow = InventoryComponent ? InventoryComponent->FindItemRow(ItemCost.Key) : nullptr;
			const FString ItemName = ItemRow ? ItemRow->DisplayName.ToString() : ItemCost.Key.ToString();
			CostSummary += FString::Printf(TEXT("%d × %s"), ItemCost.Value, *ItemName);
		}
	}
	if (CostSummary.IsEmpty())
	{
		CostSummary = NSLOCTEXT("SaltHorizonHUD", "FreeBuildPiece", "Бесплатно").ToString();
	}

	FFormatNamedArguments FormatArgs;
	FormatArgs.Add(TEXT("Piece"), PieceText);
	FormatArgs.Add(TEXT("Cost"), FText::FromString(CostSummary));
	FormatArgs.Add(TEXT("Keys"), NSLOCTEXT("SaltHorizonHUD", "BuildKeys", "Колесо • R • ЛКМ • G"));
	Txt_BuildPiece->SetText(FText::Format(
		NSLOCTEXT("SaltHorizonHUD", "BuildModeHint", "{Piece} — {Cost}  |  {Keys}"),
		FormatArgs));
}

void USHHUDWidget::UpdateDeathCountdown()
{
	if (!bDeathVisible || !Txt_RespawnHint)
	{
		return;
	}
	const UWorld* World = GetWorld();
	const float Remaining = World ? FMath::Max(0.f, DeathEndTime - World->GetTimeSeconds()) : 0.f;
	FFormatNamedArguments FormatArgs;
	FormatArgs.Add(TEXT("Seconds"), FText::AsNumber(FMath::CeilToInt(Remaining)));
	Txt_RespawnHint->SetText(FText::Format(
		NSLOCTEXT("SaltHorizonHUD", "RespawnCountdown", "Возрождение на берегу через {Seconds} сек..."),
		FormatArgs));
}

void USHHUDWidget::HandleVitalsChanged(const FSHVitals& NewVitals)
{
	UpdateVitals(NewVitals);
}

void USHHUDWidget::HandleDied(FName Cause)
{
	bDeathVisible = true;
	CurrentDeathCause = Cause;
	const UWorld* World = GetWorld();
	const ASHCharacter* CurrentCharacter = Character.Get();
	const float RespawnDelay = CurrentCharacter ? FMath::Max(0.f, CurrentCharacter->RespawnDelay) : 0.f;
	DeathEndTime = World ? World->GetTimeSeconds() + RespawnDelay : RespawnDelay;
	if (Txt_DeathCause)
	{
		Txt_DeathCause->SetText(DeathCauseText(Cause));
	}
	SetWidgetVisible(Overlay_Death, true);
	UpdateDeathCountdown();
}

void USHHUDWidget::HandleRevived()
{
	bDeathVisible = false;
	CurrentDeathCause = NAME_None;
	DeathEndTime = 0.f;
	SetWidgetVisible(Overlay_Death, false);
}

void USHHUDWidget::HandleInventoryChanged()
{
	UpdateInventory();
}

void USHHUDWidget::HandleSelectedSlotChanged(int32 SlotIndex)
{
	static_cast<void>(SlotIndex);
	UpdateInventory();
}

void USHHUDWidget::HandleFocusChanged(AActor* FocusedActor, FText Prompt)
{
	UpdatePrompt(FocusedActor, Prompt);
}

void USHHUDWidget::HandleBuildModeChanged(bool bBuildMode, FName Piece)
{
	UpdateBuildMode(bBuildMode, Piece);
}

void USHHUDWidget::ClearHUD()
{
	bDeathVisible = false;
	CurrentDeathCause = NAME_None;
	DeathEndTime = 0.f;
	SetWidgetVisible(Box_Oxygen, false);
	SetWidgetVisible(Box_Poison, false);
	SetWidgetVisible(Box_HookCharge, false);
	SetWidgetVisible(Box_BuildMode, false);
	SetWidgetVisible(Box_Prompt, false);
	SetWidgetVisible(Overlay_Death, false);
	SetWidgetVisible(Box_Hotbar, false);

	UProgressBar* VitalBars[] = { Bar_Health, Bar_Food, Bar_Water, Bar_Energy, Bar_Oxygen };
	UTextBlock* VitalLabels[] = { Txt_Health, Txt_Food, Txt_Water, Txt_Energy, Txt_Oxygen };
	for (UProgressBar* VitalBar : VitalBars)
	{
		if (VitalBar)
		{
			VitalBar->SetPercent(0.f);
		}
	}
	for (UTextBlock* VitalLabel : VitalLabels)
	{
		if (VitalLabel)
		{
			VitalLabel->SetText(FText::GetEmpty());
		}
	}

	UBorder* SlotBorders[] = {
		Border_Slot_0, Border_Slot_1, Border_Slot_2, Border_Slot_3, Border_Slot_4,
		Border_Slot_5, Border_Slot_6, Border_Slot_7, Border_Slot_8
	};
	UTextBlock* SlotNames[] = {
		Txt_SlotName_0, Txt_SlotName_1, Txt_SlotName_2, Txt_SlotName_3, Txt_SlotName_4,
		Txt_SlotName_5, Txt_SlotName_6, Txt_SlotName_7, Txt_SlotName_8
	};
	UTextBlock* SlotCounts[] = {
		Txt_SlotCount_0, Txt_SlotCount_1, Txt_SlotCount_2, Txt_SlotCount_3, Txt_SlotCount_4,
		Txt_SlotCount_5, Txt_SlotCount_6, Txt_SlotCount_7, Txt_SlotCount_8
	};
	for (int32 Index = 0; Index < 9; ++Index)
	{
		if (SlotBorders[Index])
		{
			SlotBorders[Index]->SetBrushColor(bNativeTree ? FLinearColor(1.f, 1.f, 1.f, 0.10f) : FLinearColor::White);
		}
		if (SlotNames[Index])
		{
			SlotNames[Index]->SetText(FText::GetEmpty());
		}
		if (SlotCounts[Index])
		{
			SlotCounts[Index]->SetText(FText::GetEmpty());
		}
	}
	if (Txt_HeldItem)
	{
		Txt_HeldItem->SetText(FText::GetEmpty());
	}
	if (Txt_Prompt)
	{
		Txt_Prompt->SetText(FText::GetEmpty());
	}
	if (Txt_BuildPiece)
	{
		Txt_BuildPiece->SetText(FText::GetEmpty());
	}
	if (Txt_DeathCause)
	{
		Txt_DeathCause->SetText(FText::GetEmpty());
	}
	if (Txt_RespawnHint)
	{
		Txt_RespawnHint->SetText(FText::GetEmpty());
	}
}

void USHHUDWidget::ShowNotice(const FText& Message, float Seconds)
{
	if (!Box_Notice || !Txt_Notice)
	{
		return;
	}
	Txt_Notice->SetText(Message);
	Box_Notice->SetVisibility(ESlateVisibility::HitTestInvisible);
	if (UWorld* World = GetWorld())
	{
		TWeakObjectPtr<UBorder> Box = Box_Notice;
		World->GetTimerManager().SetTimer(NoticeTimerHandle, FTimerDelegate::CreateLambda([Box]()
		{
			if (Box.IsValid())
			{
				Box->SetVisibility(ESlateVisibility::Collapsed);
			}
		}), FMath::Max(0.5f, Seconds), false);
	}
}
