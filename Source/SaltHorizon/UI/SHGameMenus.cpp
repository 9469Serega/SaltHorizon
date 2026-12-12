// Salt Horizon — T64 inventory/crafting screen and pause menu, laid out in C++.

#include "UI/SHGameMenus.h"

#include "Blueprint/WidgetTree.h"
#include "Components/BackgroundBlur.h"
#include "Components/Border.h"
#include "Components/Button.h"
#include "Components/ButtonSlot.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/HorizontalBox.h"
#include "Components/HorizontalBoxSlot.h"
#include "Components/Image.h"
#include "Components/Overlay.h"
#include "Components/OverlaySlot.h"
#include "Components/ScrollBox.h"
#include "Components/ScrollBoxSlot.h"
#include "Components/SizeBox.h"
#include "Components/TextBlock.h"
#include "Components/UniformGridPanel.h"
#include "Components/UniformGridSlot.h"
#include "Components/VerticalBox.h"
#include "Components/VerticalBoxSlot.h"
#include "Inventory/SHCraftingComponent.h"
#include "Inventory/SHInventoryComponent.h"
#include "Items/SHItemTypes.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Player/SHCharacter.h"
#include "UI/SHUIStyle.h"
#include "UI/SHSettings.h"
#include "SaltHorizonPlayerController.h"
#include "GameFramework/GameUserSettings.h"

using namespace SHUI;

namespace
{
	const int32 GridColumns = 9;
	const float InvSlotSize = 64.f;

	FButtonStyle GlassButtonStyle(float Radius, const FLinearColor& Normal, const FLinearColor& Hovered, const FLinearColor& Pressed)
	{
		FButtonStyle Style;
		Style.SetNormal(SHHUDStyle::Rounded(Radius, Normal, SHHUDStyle::GlassEdge, 1.f));
		Style.SetHovered(SHHUDStyle::Rounded(Radius, Hovered, FLinearColor(1.f, 0.76f, 0.34f, 0.65f), 1.f));
		Style.SetPressed(SHHUDStyle::Rounded(Radius, Pressed, FLinearColor(1.f, 0.76f, 0.34f, 0.9f), 1.f));
		Style.SetDisabled(SHHUDStyle::Rounded(Radius, Normal * FLinearColor(1.f, 1.f, 1.f, 0.5f)));
		Style.SetNormalPadding(FMargin(0.f));
		Style.SetPressedPadding(FMargin(0.f));
		return Style;
	}

	UBackgroundBlur* MakeBackdrop(UWidgetTree* Tree, UCanvasPanel* Canvas)
	{
		UBackgroundBlur* Blur = Tree->ConstructWidget<UBackgroundBlur>();
		Blur->SetBlurStrength(7.f);
		UBorder* Dim = Tree->ConstructWidget<UBorder>();
		Dim->SetBrushColor(FLinearColor(0.01f, 0.02f, 0.03f, 0.45f));
		Blur->AddChild(Dim);
		UCanvasPanelSlot* BlurSlot = Canvas->AddChildToCanvas(Blur);
		BlurSlot->SetAnchors(FAnchors(0.f, 0.f, 1.f, 1.f));
		BlurSlot->SetOffsets(FMargin(0.f));
		return Blur;
	}

	UCanvasPanelSlot* Center(UCanvasPanel* Canvas, UWidget* Widget)
	{
		UCanvasPanelSlot* CanvasSlot = Canvas->AddChildToCanvas(Widget);
		CanvasSlot->SetAnchors(FAnchors(0.5f, 0.5f));
		CanvasSlot->SetAlignment(FVector2D(0.5f, 0.5f));
		CanvasSlot->SetAutoSize(true);
		return CanvasSlot;
	}

	FText CostText(const TMap<FName, int32>& Cost, const USHInventoryComponent* Inventory)
	{
		FString Out;
		for (const TPair<FName, int32>& Pair : Cost)
		{
			const FSHItemRow* Row = Inventory ? Inventory->FindItemRow(Pair.Key) : nullptr;
			const int32 Have = Inventory ? Inventory->CountItem(Pair.Key) : 0;
			if (!Out.IsEmpty())
			{
				Out += TEXT("   ");
			}
			Out += FString::Printf(TEXT("%s %d/%d"), Row ? *Row->DisplayName.ToString() : *Pair.Key.ToString(), Have, Pair.Value);
		}
		return FText::FromString(Out);
	}
}

void USHMenuClickTarget::HandleClicked()
{
	if (USHInventoryScreen* Target = Screen.Get())
	{
		if (SlotIndex != INDEX_NONE)
		{
			Target->OnSlotClicked(SlotIndex);
		}
		else
		{
			Target->OnRecipeClicked(Recipe);
		}
	}
}

// ---------------------------------------------------------------------------------------------------
// Inventory and crafting
// ---------------------------------------------------------------------------------------------------

void USHInventoryScreen::NativeOnInitialized()
{
	Super::NativeOnInitialized();
	SetIsFocusable(true);
	if (WidgetTree && !WidgetTree->RootWidget)
	{
		BuildTree();
	}
}

void USHInventoryScreen::BuildTree()
{
	using namespace SHHUDStyle;
	UWidgetTree* Tree = WidgetTree;
	UCanvasPanel* Canvas = Tree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("Root"));
	Tree->RootWidget = Canvas;
	MakeBackdrop(Tree, Canvas);

	UBorder* Panel = MakePanel(Tree, 18.f, FLinearColor(0.02f, 0.035f, 0.05f, 0.82f), FMargin(26.f, 22.f));
	Center(Canvas, Panel);
	UHorizontalBox* Columns = Tree->ConstructWidget<UHorizontalBox>();
	Panel->SetContent(Columns);

	// Left: inventory grid.
	UVerticalBox* Left = Tree->ConstructWidget<UVerticalBox>();
	UTextBlock* InvTitle = MakeText(Tree, 20, Text);
	InvTitle->SetText(NSLOCTEXT("SaltHorizonUI", "InventoryTitle", "Инвентарь"));
	Left->AddChildToVerticalBox(InvTitle)->SetPadding(FMargin(0.f, 0.f, 0.f, 12.f));
	SlotGrid = Tree->ConstructWidget<UUniformGridPanel>();
	SlotGrid->SetSlotPadding(FMargin(3.f));
	Left->AddChildToVerticalBox(SlotGrid);
	HintText = MakeText(Tree, 11, TextDim, FName("Regular"));
	HintText->SetText(NSLOCTEXT("SaltHorizonUI", "InventoryHint", "Щелчок по предмету, затем по другой ячейке, чтобы переложить.  Первый ряд это пояс (1–9)."));
	HintText->SetAutoWrapText(true);
	Left->AddChildToVerticalBox(HintText)->SetPadding(FMargin(0.f, 12.f, 0.f, 0.f));
	Columns->AddChildToHorizontalBox(Left)->SetPadding(FMargin(0.f, 0.f, 26.f, 0.f));

	// Right: recipes and queue.
	UVerticalBox* Right = Tree->ConstructWidget<UVerticalBox>();
	UTextBlock* CraftTitle = MakeText(Tree, 20, Text);
	CraftTitle->SetText(NSLOCTEXT("SaltHorizonUI", "CraftTitle", "Крафт"));
	Right->AddChildToVerticalBox(CraftTitle)->SetPadding(FMargin(0.f, 0.f, 0.f, 12.f));
	USizeBox* ListBox = Tree->ConstructWidget<USizeBox>();
	ListBox->SetWidthOverride(400.f);
	ListBox->SetHeightOverride(InvSlotSize * 4.f + 6.f * 4.f);
	RecipeList = Tree->ConstructWidget<UScrollBox>();
	ListBox->AddChild(RecipeList);
	Right->AddChildToVerticalBox(ListBox);
	QueueText = MakeText(Tree, 12, Accent, FName("Regular"));
	QueueText->SetAutoWrapText(true);
	Right->AddChildToVerticalBox(QueueText)->SetPadding(FMargin(0.f, 12.f, 0.f, 0.f));
	Columns->AddChildToHorizontalBox(Right);

	UTextBlock* CloseHint = MakeText(Tree, 11, TextDim, FName("Regular"));
	CloseHint->SetText(NSLOCTEXT("SaltHorizonUI", "CloseHint", "Tab или Esc: закрыть"));
	UCanvasPanelSlot* CloseSlot = Canvas->AddChildToCanvas(CloseHint);
	CloseSlot->SetAnchors(FAnchors(0.5f, 1.f));
	CloseSlot->SetAlignment(FVector2D(0.5f, 1.f));
	CloseSlot->SetPosition(FVector2D(0.f, -28.f));
	CloseSlot->SetAutoSize(true);
}

void USHInventoryScreen::SetCharacter(ASHCharacter* InCharacter)
{
	if (USHInventoryComponent* Old = Inventory.Get())
	{
		Old->OnInventoryChanged.RemoveDynamic(this, &USHInventoryScreen::HandleInventoryChanged);
	}
	if (USHCraftingComponent* OldCraft = Crafting.Get())
	{
		OldCraft->OnCraftQueueChanged.RemoveDynamic(this, &USHInventoryScreen::HandleQueueChanged);
	}
	Character = InCharacter;
	Inventory = InCharacter ? InCharacter->GetInventory() : nullptr;
	Crafting = InCharacter ? InCharacter->FindComponentByClass<USHCraftingComponent>() : nullptr;
	if (USHInventoryComponent* Inv = Inventory.Get())
	{
		Inv->OnInventoryChanged.AddUniqueDynamic(this, &USHInventoryScreen::HandleInventoryChanged);
	}
	if (USHCraftingComponent* Craft = Crafting.Get())
	{
		Craft->OnCraftQueueChanged.AddUniqueDynamic(this, &USHInventoryScreen::HandleQueueChanged);
	}
	PendingMoveFrom = INDEX_NONE;
	Refresh();
}

void USHInventoryScreen::NativeDestruct()
{
	SetCharacter(nullptr);
	Super::NativeDestruct();
}

void USHInventoryScreen::HandleInventoryChanged()
{
	Refresh();
}

void USHInventoryScreen::HandleQueueChanged()
{
	RebuildQueue();
}

void USHInventoryScreen::Refresh()
{
	ClickTargets.Reset();
	RebuildSlots();
	RebuildRecipes();
	RebuildQueue();
}

void USHInventoryScreen::RebuildSlots()
{
	using namespace SHHUDStyle;
	if (!SlotGrid)
	{
		return;
	}
	SlotGrid->ClearChildren();
	const USHInventoryComponent* Inv = Inventory.Get();
	if (!Inv)
	{
		return;
	}
	const TArray<FSHItemStack>& Slots = Inv->GetSlotsRef();
	for (int32 Index = 0; Index < Slots.Num(); ++Index)
	{
		const FSHItemStack& Stack = Slots[Index];
		const FSHItemRow* Row = Stack.IsEmpty() ? nullptr : Inv->FindItemRow(Stack.Item);
		const bool bHotbar = Index < Inv->HotbarSize;
		const bool bPicked = Index == PendingMoveFrom;

		UButton* Button = WidgetTree->ConstructWidget<UButton>();
		const FLinearColor Fill = bHotbar ? FLinearColor(0.06f, 0.08f, 0.10f, 0.75f) : FLinearColor(0.04f, 0.055f, 0.07f, 0.65f);
		FButtonStyle Style = GlassButtonStyle(10.f, Fill, Fill * 1.6f, Fill * 2.f);
		if (bPicked)
		{
			Style.SetNormal(Rounded(10.f, Fill, Accent, 2.f));
		}
		Button->SetStyle(Style);
		Button->SetToolTipText(Row ? SlotTooltip(*Row, Stack) : FText::GetEmpty());

		USizeBox* Box = WidgetTree->ConstructWidget<USizeBox>();
		Box->SetWidthOverride(InvSlotSize);
		Box->SetHeightOverride(InvSlotSize);
		UOverlay* Content = WidgetTree->ConstructWidget<UOverlay>();
		Box->AddChild(Content);
		Button->AddChild(Box);

		if (Row)
		{
			if (UTexture2D* Icon = LoadItemIcon(Stack.Item))
			{
				UImage* Image = WidgetTree->ConstructWidget<UImage>();
				Image->SetBrushFromTexture(Icon);
				Image->SetDesiredSizeOverride(FVector2D(50.f, 50.f));
				UOverlaySlot* ImageSlot = Content->AddChildToOverlay(Image);
				ImageSlot->SetHorizontalAlignment(HAlign_Center);
				ImageSlot->SetVerticalAlignment(VAlign_Center);
			}
			else
			{
				UTextBlock* Name = MakeText(WidgetTree, 9, Text);
				Name->SetText(Row->DisplayName);
				Name->SetJustification(ETextJustify::Center);
				Name->SetAutoWrapText(true);
				UOverlaySlot* NameSlot = Content->AddChildToOverlay(Name);
				NameSlot->SetVerticalAlignment(VAlign_Center);
				NameSlot->SetPadding(FMargin(3.f, 0.f));
			}
			// R1: wear of tools, freshness of food — a thin bar along the bottom of the slot.
			const bool bWear = Row->Uses > 0 && Stack.Durability < 1.f;
			const bool bFresh = Row->SpoilSeconds > 0.f && Stack.Freshness < 0.999f;
			if (bWear || bFresh)
			{
				const float Value = bWear ? Stack.Durability : Stack.Freshness;
				UProgressBar* Bar = MakeBar(WidgetTree, Value > 0.35f ? FLinearColor(0.48f, 0.85f, 0.55f, 1.f) : FLinearColor(0.93f, 0.45f, 0.25f, 1.f));
				Bar->SetPercent(FMath::Max(Value, 0.02f));
				USizeBox* BarBox = WidgetTree->ConstructWidget<USizeBox>();
				BarBox->SetHeightOverride(4.f);
				BarBox->AddChild(Bar);
				UOverlaySlot* BarSlot = Content->AddChildToOverlay(BarBox);
				BarSlot->SetHorizontalAlignment(HAlign_Fill);
				BarSlot->SetVerticalAlignment(VAlign_Bottom);
				BarSlot->SetPadding(FMargin(6.f, 0.f, 6.f, 4.f));
			}
			if (Stack.IsBroken())
			{
				UTextBlock* Broken = MakeText(WidgetTree, 9, FLinearColor(1.f, 0.55f, 0.4f, 1.f));
				Broken->SetText(NSLOCTEXT("SaltHorizonUI", "BrokenTag", "сломан"));
				UOverlaySlot* BrokenSlot = Content->AddChildToOverlay(Broken);
				BrokenSlot->SetHorizontalAlignment(HAlign_Center);
				BrokenSlot->SetVerticalAlignment(VAlign_Top);
				BrokenSlot->SetPadding(FMargin(0.f, 3.f));
			}
			if (Stack.Count > 1)
			{
				UTextBlock* Count = MakeText(WidgetTree, 11, Text);
				Count->SetText(FText::AsNumber(Stack.Count));
				UOverlaySlot* CountSlot = Content->AddChildToOverlay(Count);
				CountSlot->SetHorizontalAlignment(HAlign_Right);
				CountSlot->SetVerticalAlignment(VAlign_Bottom);
				CountSlot->SetPadding(FMargin(0.f, 0.f, 5.f, 2.f));
			}
		}
		if (bHotbar)
		{
			UTextBlock* Key = MakeText(WidgetTree, 9, TextDim, FName("Regular"));
			Key->SetText(FText::AsNumber(Index + 1));
			UOverlaySlot* KeySlot = Content->AddChildToOverlay(Key);
			KeySlot->SetHorizontalAlignment(HAlign_Left);
			KeySlot->SetVerticalAlignment(VAlign_Top);
			KeySlot->SetPadding(FMargin(5.f, 2.f));
		}

		USHMenuClickTarget* Target = NewObject<USHMenuClickTarget>(this);
		Target->SlotIndex = Index;
		Target->Screen = this;
		ClickTargets.Add(Target);
		Button->OnClicked.AddDynamic(Target, &USHMenuClickTarget::HandleClicked);

		UUniformGridSlot* GridSlot = SlotGrid->AddChildToUniformGrid(Button, Index / GridColumns, Index % GridColumns);
		GridSlot->SetHorizontalAlignment(HAlign_Fill);
		GridSlot->SetVerticalAlignment(VAlign_Fill);
	}
}

void USHInventoryScreen::RebuildRecipes()
{
	using namespace SHHUDStyle;
	if (!RecipeList)
	{
		return;
	}
	RecipeList->ClearChildren();
	const USHCraftingComponent* Craft = Crafting.Get();
	const USHInventoryComponent* Inv = Inventory.Get();
	if (!Craft || !Inv)
	{
		return;
	}

	// Craftable first, then the rest; recipes behind locked research are left out.
	TArray<TPair<FName, FSHRecipeRow>> Ready, Missing;
	for (const FName& Name : Craft->GetRecipeNames())
	{
		FSHRecipeRow Row;
		if (!Craft->GetRecipeData(Name, Row))
		{
			continue;
		}
		if (!Row.Research.IsNone() && !Craft->IsResearchUnlocked(Row.Research))
		{
			continue;
		}
		(Inv->HasItems(Row.Cost) ? Ready : Missing).Add(TPair<FName, FSHRecipeRow>(Name, Row));
	}

	auto AddRecipe = [&](const FName& Name, const FSHRecipeRow& Row, bool bCanCraft)
	{
		const FSHItemRow* OutRow = Inv->FindItemRow(Row.Output);
		UButton* Button = WidgetTree->ConstructWidget<UButton>();
		const FLinearColor Fill(0.05f, 0.07f, 0.09f, bCanCraft ? 0.85f : 0.45f);
		Button->SetStyle(GlassButtonStyle(10.f, Fill, Fill * 1.7f, Fill * 2.2f));

		UHorizontalBox* Line = WidgetTree->ConstructWidget<UHorizontalBox>();
		if (UButtonSlot* LineSlot = Cast<UButtonSlot>(Button->AddChild(Line)))
		{
			LineSlot->SetHorizontalAlignment(HAlign_Fill);
			LineSlot->SetVerticalAlignment(VAlign_Center);
		}
		USizeBox* IconBox = WidgetTree->ConstructWidget<USizeBox>();
		IconBox->SetWidthOverride(44.f);
		IconBox->SetHeightOverride(44.f);
		if (UTexture2D* Icon = LoadItemIcon(Row.Output))
		{
			UImage* Image = WidgetTree->ConstructWidget<UImage>();
			Image->SetBrushFromTexture(Icon);
			Image->SetColorAndOpacity(FLinearColor(1.f, 1.f, 1.f, bCanCraft ? 1.f : 0.45f));
			IconBox->AddChild(Image);
		}
		UHorizontalBoxSlot* IconSlot = Line->AddChildToHorizontalBox(IconBox);
		IconSlot->SetPadding(FMargin(6.f, 4.f, 10.f, 4.f));
		IconSlot->SetVerticalAlignment(VAlign_Center);

		UVerticalBox* Texts = WidgetTree->ConstructWidget<UVerticalBox>();
		UTextBlock* Title = MakeText(WidgetTree, 13, bCanCraft ? Text : TextDim);
		FText Name_ = OutRow ? OutRow->DisplayName : FText::FromName(Row.Output);
		Title->SetText(Row.OutputCount > 1 ? FText::Format(NSLOCTEXT("SaltHorizonUI", "RecipeCount", "{0} ×{1}"), Name_, FText::AsNumber(Row.OutputCount)) : Name_);
		Texts->AddChildToVerticalBox(Title);
		UTextBlock* Cost = MakeText(WidgetTree, 10, bCanCraft ? FLinearColor(0.62f, 0.86f, 0.62f, 1.f) : FLinearColor(0.85f, 0.55f, 0.5f, 0.9f), FName("Regular"));
		FText CostLine = CostText(Row.Cost, Inv);
		if (!Row.Station.IsNone())
		{
			const FSHItemRow* StationRow = Inv->FindItemRow(Row.Station);
			CostLine = FText::Format(NSLOCTEXT("SaltHorizonUI", "RecipeStation", "{0}   (у: {1})"), CostLine, StationRow ? StationRow->DisplayName : FText::FromName(Row.Station));
		}
		Cost->SetText(CostLine);
		Texts->AddChildToVerticalBox(Cost);
		UHorizontalBoxSlot* TextSlot = Line->AddChildToHorizontalBox(Texts);
		TextSlot->SetVerticalAlignment(VAlign_Center);
		TextSlot->SetSize(FSlateChildSize(ESlateSizeRule::Fill));

		USHMenuClickTarget* Target = NewObject<USHMenuClickTarget>(this);
		Target->Recipe = Name;
		Target->Screen = this;
		ClickTargets.Add(Target);
		Button->OnClicked.AddDynamic(Target, &USHMenuClickTarget::HandleClicked);
		Button->SetIsEnabled(bCanCraft);

		if (UScrollBoxSlot* ListSlot = Cast<UScrollBoxSlot>(RecipeList->AddChild(Button)))
		{
			ListSlot->SetPadding(FMargin(0.f, 0.f, 6.f, 6.f));
		}
	};
	for (const TPair<FName, FSHRecipeRow>& Pair : Ready)
	{
		AddRecipe(Pair.Key, Pair.Value, true);
	}
	for (const TPair<FName, FSHRecipeRow>& Pair : Missing)
	{
		AddRecipe(Pair.Key, Pair.Value, false);
	}
}

void USHInventoryScreen::RebuildQueue()
{
	if (!QueueText)
	{
		return;
	}
	const USHCraftingComponent* Craft = Crafting.Get();
	const USHInventoryComponent* Inv = Inventory.Get();
	const TArray<FSHCraftQueueEntry> Queue = Craft ? Craft->GetCraftQueue() : TArray<FSHCraftQueueEntry>();
	if (Queue.Num() == 0)
	{
		QueueText->SetText(FText::GetEmpty());
		return;
	}
	FString Line = NSLOCTEXT("SaltHorizonUI", "QueueTitle", "Делается: ").ToString();
	for (int32 Index = 0; Index < Queue.Num(); ++Index)
	{
		const FSHItemRow* Row = Inv ? Inv->FindItemRow(Queue[Index].Output) : nullptr;
		if (Index > 0)
		{
			Line += TEXT(", ");
		}
		Line += Row ? Row->DisplayName.ToString() : Queue[Index].Output.ToString();
		if (Index == 0 && Craft)
		{
			Line += FString::Printf(TEXT(" (%d с)"), FMath::CeilToInt(Craft->GetRemainingCraftTime(0)));
		}
	}
	QueueText->SetText(FText::FromString(Line));
}

FText USHInventoryScreen::SlotTooltip(const FSHItemRow& Row, const FSHItemStack& Stack)
{
	if (Row.Uses > 0)
	{
		return FText::Format(NSLOCTEXT("SaltHorizonUI", "TipWear", "{0}\nПрочность {1}%"), Row.DisplayName, FText::AsNumber(FMath::RoundToInt(Stack.Durability * 100.f)));
	}
	if (Row.SpoilSeconds > 0.f)
	{
		return FText::Format(NSLOCTEXT("SaltHorizonUI", "TipFresh", "{0}\nСвежесть {1}%"), Row.DisplayName, FText::AsNumber(FMath::RoundToInt(Stack.Freshness * 100.f)));
	}
	return Row.DisplayName;
}

void USHInventoryScreen::UpdateRepairHint()
{
	if (!HintText)
	{
		return;
	}
	const USHInventoryComponent* Inv = Inventory.Get();
	const USHCraftingComponent* Craft = Crafting.Get();
	const FText DefaultHint = NSLOCTEXT("SaltHorizonUI", "InventoryHint", "Щелчок по предмету, затем по другой ячейке, чтобы переложить.  Первый ряд это пояс (1–9).");
	if (!Inv || !Craft || PendingMoveFrom == INDEX_NONE)
	{
		HintText->SetText(DefaultHint);
		return;
	}
	const FSHItemStack Stack = Inv->GetSlot(PendingMoveFrom);
	TMap<FName, int32> Cost;
	if (Stack.IsEmpty() || Stack.Durability >= 1.f || !Craft->GetRepairCost(Stack.Item, Cost))
	{
		HintText->SetText(DefaultHint);
		return;
	}
	HintText->SetText(FText::Format(NSLOCTEXT("SaltHorizonUI", "RepairHint", "R — починить: {0}"), CostText(Cost, Inv)));
}

void USHInventoryScreen::OnRecipeClicked(FName Recipe)
{
	if (USHCraftingComponent* Craft = Crafting.Get())
	{
		Craft->QueueCraft(Recipe, 1);
		RebuildQueue();
	}
}

void USHInventoryScreen::OnSlotClicked(int32 SlotIndex)
{
	USHInventoryComponent* Inv = Inventory.Get();
	if (!Inv)
	{
		return;
	}
	if (PendingMoveFrom == INDEX_NONE)
	{
		if (Inv->GetSlotsRef().IsValidIndex(SlotIndex) && !Inv->GetSlotsRef()[SlotIndex].IsEmpty())
		{
			PendingMoveFrom = SlotIndex;
			RebuildSlots();
			UpdateRepairHint();
		}
		return;
	}
	const int32 From = PendingMoveFrom;
	PendingMoveFrom = INDEX_NONE;
	UpdateRepairHint();
	if (From != SlotIndex)
	{
		Inv->ServerMoveSlot(From, SlotIndex);
	}
	RebuildSlots();
}

FReply USHInventoryScreen::NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent)
{
	if (InKeyEvent.GetKey() == EKeys::Tab || InKeyEvent.GetKey() == EKeys::Escape || InKeyEvent.GetKey() == EKeys::I)
	{
		OnCloseRequested.ExecuteIfBound();
		return FReply::Handled();
	}
	if (InKeyEvent.GetKey() == EKeys::R && PendingMoveFrom != INDEX_NONE)
	{
		if (USHCraftingComponent* Craft = Crafting.Get())
		{
			Craft->RepairSlot(PendingMoveFrom);
		}
		PendingMoveFrom = INDEX_NONE;
		RebuildSlots();
		UpdateRepairHint();
		return FReply::Handled();
	}
	return Super::NativeOnKeyDown(InGeometry, InKeyEvent);
}

// ---------------------------------------------------------------------------------------------------
// Pause menu
// ---------------------------------------------------------------------------------------------------

void USHPauseMenu::NativeOnInitialized()
{
	Super::NativeOnInitialized();
	SetIsFocusable(true);
	if (!WidgetTree || WidgetTree->RootWidget)
	{
		return;
	}
	using namespace SHHUDStyle;
	UWidgetTree* Tree = WidgetTree;
	UCanvasPanel* Canvas = Tree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("Root"));
	Tree->RootWidget = Canvas;
	MakeBackdrop(Tree, Canvas);

	UBorder* Panel = MakePanel(Tree, 18.f, FLinearColor(0.02f, 0.035f, 0.05f, 0.82f), FMargin(34.f, 28.f));
	Center(Canvas, Panel);
	UVerticalBox* List = Tree->ConstructWidget<UVerticalBox>();
	Panel->SetContent(List);

	UTextBlock* Title = MakeText(Tree, 30, Text);
	Title->SetText(NSLOCTEXT("SaltHorizonUI", "PauseTitle", "Пауза"));
	UVerticalBoxSlot* TitleSlot = List->AddChildToVerticalBox(Title);
	TitleSlot->SetHorizontalAlignment(HAlign_Center);
	TitleSlot->SetPadding(FMargin(0.f, 0.f, 0.f, 22.f));

	auto AddButton = [&](const FText& Label, bool bPrimary) -> UButton*
	{
		UButton* Button = Tree->ConstructWidget<UButton>();
		const FLinearColor Fill = bPrimary ? FLinearColor(Accent.R, Accent.G, Accent.B, 0.92f) : FLinearColor(0.07f, 0.09f, 0.12f, 0.9f);
		Button->SetStyle(GlassButtonStyle(12.f, Fill, bPrimary ? FLinearColor(1.f, 0.84f, 0.5f, 1.f) : Fill * 1.8f, Fill * 0.8f));
		USizeBox* Box = Tree->ConstructWidget<USizeBox>();
		Box->SetWidthOverride(300.f);
		Box->SetHeightOverride(48.f);
		UTextBlock* Caption = MakeText(Tree, 15, bPrimary ? FLinearColor(0.08f, 0.06f, 0.03f, 1.f) : Text);
		Caption->SetShadowColorAndOpacity(FLinearColor::Transparent);
		Caption->SetText(Label);
		Caption->SetJustification(ETextJustify::Center);
		if (UButtonSlot* CaptionSlot = Cast<UButtonSlot>(Button->AddChild(Caption)))
		{
			CaptionSlot->SetHorizontalAlignment(HAlign_Center);
			CaptionSlot->SetVerticalAlignment(VAlign_Center);
		}
		Box->AddChild(Button);
		UVerticalBoxSlot* ButtonSlot = List->AddChildToVerticalBox(Box);
		ButtonSlot->SetPadding(FMargin(0.f, 6.f));
		return Button;
	};
	AddButton(NSLOCTEXT("SaltHorizonUI", "Resume", "Продолжить"), true)->OnClicked.AddDynamic(this, &USHPauseMenu::HandleResume);
	AddButton(NSLOCTEXT("SaltHorizonUI", "SaveGame", "Сохранить игру"), false)->OnClicked.AddDynamic(this, &USHPauseMenu::HandleSave);
	AddButton(NSLOCTEXT("SaltHorizonUI", "Settings", "Настройки"), false)->OnClicked.AddDynamic(this, &USHPauseMenu::HandleSettings);
	AddButton(NSLOCTEXT("SaltHorizonUI", "MainMenu", "Главное меню"), false)->OnClicked.AddDynamic(this, &USHPauseMenu::HandleMainMenu);
	AddButton(NSLOCTEXT("SaltHorizonUI", "Quit", "Выйти из игры"), false)->OnClicked.AddDynamic(this, &USHPauseMenu::HandleQuit);
}

FReply USHPauseMenu::NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent)
{
	if (InKeyEvent.GetKey() == EKeys::Escape)
	{
		HandleResume();
		return FReply::Handled();
	}
	return Super::NativeOnKeyDown(InGeometry, InKeyEvent);
}

void USHPauseMenu::HandleResume()
{
	OnResumeRequested.ExecuteIfBound();
}

void USHPauseMenu::HandleSettings()
{
	OnSettingsRequested.ExecuteIfBound();
}

void USHPauseMenu::HandleSave()
{
	if (ASaltHorizonPlayerController* PC = Cast<ASaltHorizonPlayerController>(GetOwningPlayer()))
	{
		PC->ShSave();
	}
}

void USHPauseMenu::HandleMainMenu()
{
	if (ASaltHorizonPlayerController* PC = Cast<ASaltHorizonPlayerController>(GetOwningPlayer()))
	{
		PC->SaveGame(ASaltHorizonPlayerController::WorldSlot);
	}
	UGameplayStatics::SetGamePaused(this, false);
	UGameplayStatics::OpenLevel(this, FName(TEXT("/Game/SaltHorizon/Maps/L_MainMenu")));
}

void USHPauseMenu::HandleQuit()
{
	if (ASaltHorizonPlayerController* PC = Cast<ASaltHorizonPlayerController>(GetOwningPlayer()))
	{
		PC->SaveGame(ASaltHorizonPlayerController::WorldSlot);
	}
	UKismetSystemLibrary::QuitGame(this, GetOwningPlayer(), EQuitPreference::Quit, false);
}

// ---------------------------------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------------------------------

namespace
{
	const int32 FrameLimits[] = { 30, 60, 120, 144, 0 };
	FText OnOff(bool b)
	{
		return b ? NSLOCTEXT("SaltHorizonUI", "On", "Вкл") : NSLOCTEXT("SaltHorizonUI", "Off", "Выкл");
	}
}

void USHSettingsClick::HandleClicked()
{
	if (USHSettingsMenu* Target = Menu.Get())
	{
		Target->StepRow(Row, Direction);
	}
}

void USHSettingsMenu::LoadWorkingCopy()
{
	UGameUserSettings* GS = GEngine ? GEngine->GetGameUserSettings() : nullptr;
	if (GS)
	{
		Quality = FMath::Clamp(GS->GetOverallScalabilityLevel(), 0, 3);
		if (Quality < 0)
		{
			Quality = 3;
		}
		WindowMode = (int32)GS->GetFullscreenMode();
		bVSync = GS->IsVSyncEnabled();
		const int32 Limit = FMath::RoundToInt(GS->GetFrameRateLimit());
		FrameLimitIndex = 4;
		for (int32 Index = 0; Index < UE_ARRAY_COUNT(FrameLimits); ++Index)
		{
			if (FrameLimits[Index] == Limit)
			{
				FrameLimitIndex = Index;
			}
		}
	}
	Resolutions.Reset();
	UKismetSystemLibrary::GetSupportedFullscreenResolutions(Resolutions);
	if (Resolutions.Num() == 0)
	{
		Resolutions = { FIntPoint(1280, 720), FIntPoint(1600, 900), FIntPoint(1920, 1080), FIntPoint(2560, 1440) };
	}
	const FIntPoint Current = GS ? GS->GetScreenResolution() : FIntPoint(1920, 1080);
	ResolutionIndex = Resolutions.Num() - 1;
	for (int32 Index = 0; Index < Resolutions.Num(); ++Index)
	{
		if (Resolutions[Index] == Current)
		{
			ResolutionIndex = Index;
		}
	}
	const FSHPlayerSettings& PS = FSHPlayerSettings::Get();
	bShowFPS = PS.bShowFPS;
	Sensitivity = PS.MouseSensitivity;
	bInvertY = PS.bInvertY;
	FieldOfView = PS.FieldOfView;
	Volume = PS.MasterVolume;
	RefreshValues();
}

void USHSettingsMenu::BuildRows()
{
	Rows.Reset();
	auto Cycle = [](int32& Value, int32 Count, int32 Dir) { Value = (Value + Dir + Count) % Count; };
	Rows.Add({ NSLOCTEXT("SaltHorizonUI", "SetQuality", "Качество графики"),
		[this]() {
			static const FText Names[] = { NSLOCTEXT("SaltHorizonUI", "Q0", "Низкое"), NSLOCTEXT("SaltHorizonUI", "Q1", "Среднее"), NSLOCTEXT("SaltHorizonUI", "Q2", "Высокое"), NSLOCTEXT("SaltHorizonUI", "Q3", "Эпическое") };
			return Names[FMath::Clamp(Quality, 0, 3)]; },
		[this, Cycle](int32 Dir) { Cycle(Quality, 4, Dir); } });
	Rows.Add({ NSLOCTEXT("SaltHorizonUI", "SetResolution", "Разрешение"),
		[this]() { const FIntPoint R = Resolutions.IsValidIndex(ResolutionIndex) ? Resolutions[ResolutionIndex] : FIntPoint(0, 0); return FText::FromString(FString::Printf(TEXT("%d × %d"), R.X, R.Y)); },
		[this, Cycle](int32 Dir) { Cycle(ResolutionIndex, FMath::Max(1, Resolutions.Num()), Dir); } });
	Rows.Add({ NSLOCTEXT("SaltHorizonUI", "SetWindow", "Режим экрана"),
		[this]() {
			static const FText Names[] = { NSLOCTEXT("SaltHorizonUI", "W0", "Полный экран"), NSLOCTEXT("SaltHorizonUI", "W1", "Окно без рамки"), NSLOCTEXT("SaltHorizonUI", "W2", "Окно") };
			return Names[FMath::Clamp(WindowMode, 0, 2)]; },
		[this, Cycle](int32 Dir) { Cycle(WindowMode, 3, Dir); } });
	Rows.Add({ NSLOCTEXT("SaltHorizonUI", "SetVSync", "Вертикальная синхронизация"),
		[this]() { return OnOff(bVSync); }, [this](int32) { bVSync = !bVSync; } });
	Rows.Add({ NSLOCTEXT("SaltHorizonUI", "SetFrameLimit", "Ограничение кадров"),
		[this]() { const int32 L = FrameLimits[FrameLimitIndex]; return L > 0 ? FText::AsNumber(L) : NSLOCTEXT("SaltHorizonUI", "NoLimit", "Без ограничения"); },
		[this, Cycle](int32 Dir) { Cycle(FrameLimitIndex, UE_ARRAY_COUNT(FrameLimits), Dir); } });
	Rows.Add({ NSLOCTEXT("SaltHorizonUI", "SetFPS", "Счётчик кадров"),
		[this]() { return OnOff(bShowFPS); }, [this](int32) { bShowFPS = !bShowFPS; } });
	Rows.Add({ NSLOCTEXT("SaltHorizonUI", "SetSens", "Чувствительность мыши"),
		[this]() { return FText::FromString(FString::Printf(TEXT("%.1f"), Sensitivity)); },
		[this](int32 Dir) { Sensitivity = FMath::Clamp(FMath::RoundToFloat((Sensitivity + 0.1f * Dir) * 10.f) / 10.f, 0.2f, 3.f); } });
	Rows.Add({ NSLOCTEXT("SaltHorizonUI", "SetInvert", "Инверсия мыши по вертикали"),
		[this]() { return OnOff(bInvertY); }, [this](int32) { bInvertY = !bInvertY; } });
	Rows.Add({ NSLOCTEXT("SaltHorizonUI", "SetFOV", "Угол обзора"),
		[this]() { return FText::FromString(FString::Printf(TEXT("%d°"), FMath::RoundToInt(FieldOfView))); },
		[this](int32 Dir) { FieldOfView = FMath::Clamp(FieldOfView + 5.f * Dir, 70.f, 110.f); } });
	Rows.Add({ NSLOCTEXT("SaltHorizonUI", "SetVolume", "Громкость"),
		[this]() { return FText::FromString(FString::Printf(TEXT("%d%%"), FMath::RoundToInt(Volume * 100.f))); },
		[this](int32 Dir) { Volume = FMath::Clamp(FMath::RoundToFloat((Volume + 0.1f * Dir) * 10.f) / 10.f, 0.f, 1.f); } });
}

void USHSettingsMenu::NativeOnInitialized()
{
	Super::NativeOnInitialized();
	SetIsFocusable(true);
	if (!WidgetTree || WidgetTree->RootWidget)
	{
		return;
	}
	using namespace SHHUDStyle;
	BuildRows();
	UWidgetTree* Tree = WidgetTree;
	UCanvasPanel* Canvas = Tree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("Root"));
	Tree->RootWidget = Canvas;
	MakeBackdrop(Tree, Canvas);

	UBorder* Panel = MakePanel(Tree, 18.f, FLinearColor(0.02f, 0.035f, 0.05f, 0.86f), FMargin(32.f, 26.f));
	Center(Canvas, Panel);
	UVerticalBox* List = Tree->ConstructWidget<UVerticalBox>();
	Panel->SetContent(List);

	UTextBlock* Title = MakeText(Tree, 26, Text);
	Title->SetText(NSLOCTEXT("SaltHorizonUI", "SettingsTitle", "Настройки"));
	List->AddChildToVerticalBox(Title)->SetPadding(FMargin(0.f, 0.f, 0.f, 14.f));

	auto Section = [&](const FText& Name)
	{
		UTextBlock* Header = MakeText(Tree, 12, Accent);
		Header->SetText(Name);
		List->AddChildToVerticalBox(Header)->SetPadding(FMargin(0.f, 12.f, 0.f, 4.f));
	};
	auto Arrow = [&](int32 Row, int32 Dir) -> UButton*
	{
		UButton* Button = Tree->ConstructWidget<UButton>();
		const FLinearColor Fill(0.08f, 0.1f, 0.13f, 0.9f);
		Button->SetStyle(GlassButtonStyle(8.f, Fill, Fill * 1.8f, Fill * 0.8f));
		UTextBlock* Glyph = MakeText(Tree, 14, Text);
		Glyph->SetText(FText::FromString(Dir < 0 ? TEXT("‹") : TEXT("›")));
		if (UButtonSlot* GlyphSlot = Cast<UButtonSlot>(Button->AddChild(Glyph)))
		{
			GlyphSlot->SetHorizontalAlignment(HAlign_Center);
			GlyphSlot->SetVerticalAlignment(VAlign_Center);
			GlyphSlot->SetPadding(FMargin(10.f, 2.f));
		}
		USHSettingsClick* Click = NewObject<USHSettingsClick>(this);
		Click->Row = Row;
		Click->Direction = Dir;
		Click->Menu = this;
		Clicks.Add(Click);
		Button->OnClicked.AddDynamic(Click, &USHSettingsClick::HandleClicked);
		return Button;
	};

	ValueTexts.Reset();
	for (int32 Index = 0; Index < Rows.Num(); ++Index)
	{
		if (Index == 0)
		{
			Section(NSLOCTEXT("SaltHorizonUI", "SecGraphics", "ГРАФИКА И ЭКРАН"));
		}
		else if (Index == 6)
		{
			Section(NSLOCTEXT("SaltHorizonUI", "SecControls", "УПРАВЛЕНИЕ"));
		}
		else if (Index == 9)
		{
			Section(NSLOCTEXT("SaltHorizonUI", "SecSound", "ЗВУК"));
		}
		UHorizontalBox* Line = Tree->ConstructWidget<UHorizontalBox>();
		USizeBox* LabelBox = Tree->ConstructWidget<USizeBox>();
		LabelBox->SetWidthOverride(300.f);
		UTextBlock* Label = MakeText(Tree, 14, Text, FName("Regular"));
		Label->SetText(Rows[Index].Label);
		LabelBox->AddChild(Label);
		Line->AddChildToHorizontalBox(LabelBox)->SetVerticalAlignment(VAlign_Center);
		Line->AddChildToHorizontalBox(Arrow(Index, -1))->SetVerticalAlignment(VAlign_Center);
		USizeBox* ValueBox = Tree->ConstructWidget<USizeBox>();
		ValueBox->SetWidthOverride(190.f);
		UTextBlock* Value = MakeText(Tree, 14, Text);
		Value->SetJustification(ETextJustify::Center);
		ValueBox->AddChild(Value);
		ValueTexts.Add(Value);
		Line->AddChildToHorizontalBox(ValueBox)->SetVerticalAlignment(VAlign_Center);
		Line->AddChildToHorizontalBox(Arrow(Index, 1))->SetVerticalAlignment(VAlign_Center);
		List->AddChildToVerticalBox(Line)->SetPadding(FMargin(0.f, 3.f));
	}

	UHorizontalBox* Buttons = Tree->ConstructWidget<UHorizontalBox>();
	auto Bottom = [&](const FText& Label, bool bPrimary) -> UButton*
	{
		UButton* Button = Tree->ConstructWidget<UButton>();
		const FLinearColor Fill = bPrimary ? FLinearColor(Accent.R, Accent.G, Accent.B, 0.92f) : FLinearColor(0.07f, 0.09f, 0.12f, 0.9f);
		Button->SetStyle(GlassButtonStyle(12.f, Fill, bPrimary ? FLinearColor(1.f, 0.84f, 0.5f, 1.f) : Fill * 1.8f, Fill * 0.8f));
		UTextBlock* Caption = MakeText(Tree, 14, bPrimary ? FLinearColor(0.08f, 0.06f, 0.03f, 1.f) : Text);
		Caption->SetShadowColorAndOpacity(FLinearColor::Transparent);
		Caption->SetText(Label);
		if (UButtonSlot* CaptionSlot = Cast<UButtonSlot>(Button->AddChild(Caption)))
		{
			CaptionSlot->SetPadding(FMargin(22.f, 10.f));
		}
		Buttons->AddChildToHorizontalBox(Button)->SetPadding(FMargin(0.f, 0.f, 10.f, 0.f));
		return Button;
	};
	Bottom(NSLOCTEXT("SaltHorizonUI", "Apply", "Применить"), true)->OnClicked.AddDynamic(this, &USHSettingsMenu::HandleApply);
	Bottom(NSLOCTEXT("SaltHorizonUI", "Defaults", "По умолчанию"), false)->OnClicked.AddDynamic(this, &USHSettingsMenu::HandleDefaults);
	Bottom(NSLOCTEXT("SaltHorizonUI", "Back", "Назад"), false)->OnClicked.AddDynamic(this, &USHSettingsMenu::HandleBack);
	List->AddChildToVerticalBox(Buttons)->SetPadding(FMargin(0.f, 22.f, 0.f, 0.f));

	LoadWorkingCopy();
}

void USHSettingsMenu::RefreshValues()
{
	for (int32 Index = 0; Index < Rows.Num() && Index < ValueTexts.Num(); ++Index)
	{
		if (ValueTexts[Index])
		{
			ValueTexts[Index]->SetText(Rows[Index].Value());
		}
	}
}

void USHSettingsMenu::StepRow(int32 Row, int32 Direction)
{
	if (Rows.IsValidIndex(Row))
	{
		Rows[Row].Step(Direction);
		RefreshValues();
	}
}

void USHSettingsMenu::HandleApply()
{
	if (UGameUserSettings* GS = GEngine ? GEngine->GetGameUserSettings() : nullptr)
	{
		GS->SetOverallScalabilityLevel(Quality);
		if (Resolutions.IsValidIndex(ResolutionIndex))
		{
			GS->SetScreenResolution(Resolutions[ResolutionIndex]);
		}
		GS->SetFullscreenMode((EWindowMode::Type)WindowMode);
		GS->SetVSyncEnabled(bVSync);
		GS->SetFrameRateLimit((float)FrameLimits[FrameLimitIndex]);
		GS->ApplySettings(false);
		GS->SaveSettings();
	}
	FSHPlayerSettings& PS = FSHPlayerSettings::Get();
	PS.bShowFPS = bShowFPS;
	PS.MouseSensitivity = Sensitivity;
	PS.bInvertY = bInvertY;
	PS.FieldOfView = FieldOfView;
	PS.MasterVolume = Volume;
	PS.Save();
	PS.Apply(this);
}

void USHSettingsMenu::HandleDefaults()
{
	Quality = 3;
	WindowMode = 0;
	bVSync = false;
	FrameLimitIndex = 4;
	bShowFPS = false;
	Sensitivity = 1.f;
	bInvertY = false;
	FieldOfView = 90.f;
	Volume = 1.f;
	RefreshValues();
}

void USHSettingsMenu::HandleBack()
{
	OnBackRequested.ExecuteIfBound();
}

FReply USHSettingsMenu::NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent)
{
	if (InKeyEvent.GetKey() == EKeys::Escape)
	{
		HandleBack();
		return FReply::Handled();
	}
	return Super::NativeOnKeyDown(InGeometry, InKeyEvent);
}
