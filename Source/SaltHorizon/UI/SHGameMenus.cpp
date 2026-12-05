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

using namespace SHUI;

namespace
{
	const int32 GridColumns = 9;
	const float SlotSize = 64.f;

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
	ListBox->SetHeightOverride(SlotSize * 4.f + 6.f * 4.f);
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
		Button->SetToolTipText(Row ? Row->DisplayName : FText::GetEmpty());

		USizeBox* Box = WidgetTree->ConstructWidget<USizeBox>();
		Box->SetWidthOverride(SlotSize);
		Box->SetHeightOverride(SlotSize);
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
		}
		return;
	}
	const int32 From = PendingMoveFrom;
	PendingMoveFrom = INDEX_NONE;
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

void USHPauseMenu::HandleMainMenu()
{
	UGameplayStatics::SetGamePaused(this, false);
	UGameplayStatics::OpenLevel(this, FName(TEXT("/Game/SaltHorizon/Maps/L_MainMenu")));
}

void USHPauseMenu::HandleQuit()
{
	UKismetSystemLibrary::QuitGame(this, GetOwningPlayer(), EQuitPreference::Quit, false);
}
