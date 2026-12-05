// Salt Horizon — T64 modern HUD laid out in C++: dark glass panels with rounded corners, thin coloured
// vital bars with icons, a 9-slot hotbar with item icons, a dot crosshair, prompt pill, build banner and
// death overlay. Used when USHHUDWidget is created as a native class (no designer tree).

#include "UI/SHHUDWidget.h"

#include "Blueprint/WidgetTree.h"
#include "Components/Border.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/HorizontalBox.h"
#include "Components/HorizontalBoxSlot.h"
#include "Components/Image.h"
#include "Components/Overlay.h"
#include "Components/OverlaySlot.h"
#include "Components/ProgressBar.h"
#include "Components/SizeBox.h"
#include "Components/TextBlock.h"
#include "Components/VerticalBox.h"
#include "Components/VerticalBoxSlot.h"
#include "Engine/Texture2D.h"
#include "Styling/CoreStyle.h"

namespace SHHUDStyle
{
	const FLinearColor Glass(0.02f, 0.035f, 0.05f, 0.58f);
	const FLinearColor GlassEdge(1.f, 1.f, 1.f, 0.10f);
	const FLinearColor Text(0.96f, 0.95f, 0.92f, 1.f);
	const FLinearColor TextDim(0.80f, 0.82f, 0.84f, 0.85f);
	const FLinearColor Accent(1.f, 0.76f, 0.34f, 1.f);
	const FLinearColor Health(0.93f, 0.29f, 0.30f, 1.f);
	const FLinearColor Food(0.96f, 0.64f, 0.23f, 1.f);
	const FLinearColor Water(0.26f, 0.64f, 0.96f, 1.f);
	const FLinearColor Energy(0.48f, 0.85f, 0.55f, 1.f);
	const FLinearColor Oxygen(0.45f, 0.90f, 0.95f, 1.f);
	const FLinearColor Poison(0.70f, 0.48f, 0.95f, 1.f);

	FSlateBrush Rounded(float Radius, const FLinearColor& Fill, const FLinearColor& Outline = FLinearColor::Transparent, float OutlineWidth = 0.f)
	{
		FSlateBrush Brush;
		Brush.DrawAs = ESlateBrushDrawType::RoundedBox;
		Brush.TintColor = FSlateColor(Fill);
		Brush.OutlineSettings = FSlateBrushOutlineSettings(FVector4(Radius, Radius, Radius, Radius), FSlateColor(Outline), OutlineWidth);
		Brush.OutlineSettings.RoundingType = ESlateBrushRoundingType::FixedRadius;
		return Brush;
	}

	FSlateFontInfo Font(int32 Size, const FName Weight = FName("Bold"))
	{
		return FCoreStyle::GetDefaultFontStyle(Weight, Size);
	}

	UTexture2D* LoadUITexture(const TCHAR* Name)
	{
		const FString Path = FString::Printf(TEXT("/Game/SaltHorizon/UI/Textures/%s.%s"), Name, Name);
		return Cast<UTexture2D>(StaticLoadObject(UTexture2D::StaticClass(), nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet));
	}
}

namespace
{
	UTextBlock* MakeText(UWidgetTree* Tree, int32 Size, const FLinearColor& Color, FName Weight = FName("Bold"))
	{
		UTextBlock* Text = Tree->ConstructWidget<UTextBlock>();
		Text->SetFont(SHHUDStyle::Font(Size, Weight));
		Text->SetColorAndOpacity(FSlateColor(Color));
		Text->SetShadowOffset(FVector2D(1.f, 1.f));
		Text->SetShadowColorAndOpacity(FLinearColor(0.f, 0.f, 0.f, 0.55f));
		return Text;
	}

	UBorder* MakePanel(UWidgetTree* Tree, float Radius, const FLinearColor& Fill, const FMargin& Padding, const FLinearColor& Edge = SHHUDStyle::GlassEdge)
	{
		UBorder* Border = Tree->ConstructWidget<UBorder>();
		Border->SetBrush(SHHUDStyle::Rounded(Radius, FLinearColor::White, Edge, Edge.A > 0.f ? 1.f : 0.f));
		Border->SetBrushColor(Fill);
		Border->SetPadding(Padding);
		return Border;
	}

	UProgressBar* MakeBar(UWidgetTree* Tree, const FLinearColor& Color)
	{
		UProgressBar* Bar = Tree->ConstructWidget<UProgressBar>();
		FProgressBarStyle Style;
		Style.BackgroundImage = SHHUDStyle::Rounded(3.f, FLinearColor(1.f, 1.f, 1.f, 0.13f));
		Style.FillImage = SHHUDStyle::Rounded(3.f, FLinearColor::White);
		Style.MarqueeImage = Style.FillImage;
		Bar->SetWidgetStyle(Style);
		Bar->SetFillColorAndOpacity(Color);
		Bar->SetPercent(1.f);
		return Bar;
	}

	UCanvasPanelSlot* Place(UCanvasPanel* Canvas, UWidget* Widget, const FAnchors& Anchors, const FVector2D& Alignment, const FVector2D& Position)
	{
		UCanvasPanelSlot* CanvasSlot = Canvas->AddChildToCanvas(Widget);
		CanvasSlot->SetAnchors(Anchors);
		CanvasSlot->SetAlignment(Alignment);
		CanvasSlot->SetPosition(Position);
		CanvasSlot->SetAutoSize(true);
		return CanvasSlot;
	}

	/** One vital row: [icon] [bar] [value]. Returns the row box. */
	UHorizontalBox* MakeVitalRow(UWidgetTree* Tree, const TCHAR* IconName, const FLinearColor& Color, UProgressBar*& OutBar, UTextBlock*& OutValue)
	{
		UHorizontalBox* Row = Tree->ConstructWidget<UHorizontalBox>();

		UImage* Icon = Tree->ConstructWidget<UImage>();
		if (UTexture2D* Texture = SHHUDStyle::LoadUITexture(IconName))
		{
			Icon->SetBrushFromTexture(Texture);
		}
		Icon->SetDesiredSizeOverride(FVector2D(20.f, 20.f));
		Icon->SetColorAndOpacity(Color);
		UHorizontalBoxSlot* IconSlot = Row->AddChildToHorizontalBox(Icon);
		IconSlot->SetVerticalAlignment(VAlign_Center);
		IconSlot->SetPadding(FMargin(0.f, 0.f, 10.f, 0.f));

		USizeBox* BarBox = Tree->ConstructWidget<USizeBox>();
		BarBox->SetWidthOverride(190.f);
		BarBox->SetHeightOverride(7.f);
		OutBar = MakeBar(Tree, Color);
		BarBox->AddChild(OutBar);
		UHorizontalBoxSlot* BarSlot = Row->AddChildToHorizontalBox(BarBox);
		BarSlot->SetVerticalAlignment(VAlign_Center);

		USizeBox* ValueBox = Tree->ConstructWidget<USizeBox>();
		ValueBox->SetWidthOverride(38.f);
		OutValue = MakeText(Tree, 12, SHHUDStyle::TextDim);
		OutValue->SetJustification(ETextJustify::Right);
		ValueBox->AddChild(OutValue);
		UHorizontalBoxSlot* ValueSlot = Row->AddChildToHorizontalBox(ValueBox);
		ValueSlot->SetVerticalAlignment(VAlign_Center);
		return Row;
	}
}

void USHHUDWidget::NativeOnInitialized()
{
	Super::NativeOnInitialized();
	if (WidgetTree && !WidgetTree->RootWidget)
	{
		BuildNativeTree();
	}
}

void USHHUDWidget::BuildNativeTree()
{
	using namespace SHHUDStyle;
	UWidgetTree* Tree = WidgetTree;
	bNativeTree = true;

	UCanvasPanel* Canvas = Tree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("Root"));
	Tree->RootWidget = Canvas;

	// --- Vitals, bottom left -------------------------------------------------------------------------
	UBorder* VitalsPanel = MakePanel(Tree, 14.f, Glass, FMargin(16.f, 12.f));
	UVerticalBox* VitalsList = Tree->ConstructWidget<UVerticalBox>();
	VitalsPanel->SetContent(VitalsList);
	auto AddRow = [&](UWidget* Row)
	{
		UVerticalBoxSlot* RowSlot = VitalsList->AddChildToVerticalBox(Row);
		RowSlot->SetPadding(FMargin(0.f, 3.f));
	};
	UProgressBar* Bar = nullptr;
	UTextBlock* Value = nullptr;
	AddRow(MakeVitalRow(Tree, TEXT("T_Icon_Health"), Health, Bar, Value)); Bar_Health = Bar; Txt_Health = Value;
	AddRow(MakeVitalRow(Tree, TEXT("T_Icon_Food"), Food, Bar, Value)); Bar_Food = Bar; Txt_Food = Value;
	AddRow(MakeVitalRow(Tree, TEXT("T_Icon_Water"), Water, Bar, Value)); Bar_Water = Bar; Txt_Water = Value;
	AddRow(MakeVitalRow(Tree, TEXT("T_Icon_Energy"), Energy, Bar, Value)); Bar_Energy = Bar; Txt_Energy = Value;
	Box_Oxygen = MakeVitalRow(Tree, TEXT("T_Icon_Air"), Oxygen, Bar, Value); Bar_Oxygen = Bar; Txt_Oxygen = Value;
	AddRow(Box_Oxygen);

	Box_Poison = Tree->ConstructWidget<UHorizontalBox>();
	UImage* PoisonIcon = Tree->ConstructWidget<UImage>();
	if (UTexture2D* PoisonTexture = LoadUITexture(TEXT("T_Icon_Poison")))
	{
		PoisonIcon->SetBrushFromTexture(PoisonTexture);
	}
	PoisonIcon->SetDesiredSizeOverride(FVector2D(20.f, 20.f));
	PoisonIcon->SetColorAndOpacity(Poison);
	UHorizontalBoxSlot* PoisonIconSlot = Box_Poison->AddChildToHorizontalBox(PoisonIcon);
	PoisonIconSlot->SetPadding(FMargin(0.f, 0.f, 10.f, 0.f));
	PoisonIconSlot->SetVerticalAlignment(VAlign_Center);
	Txt_Poison = MakeText(Tree, 12, Poison);
	Box_Poison->AddChildToHorizontalBox(Txt_Poison)->SetVerticalAlignment(VAlign_Center);
	AddRow(Box_Poison);
	Place(Canvas, VitalsPanel, FAnchors(0.f, 1.f), FVector2D(0.f, 1.f), FVector2D(32.f, -32.f));

	// --- Hotbar, bottom centre -----------------------------------------------------------------------
	Box_Hotbar = Tree->ConstructWidget<UHorizontalBox>();
	TObjectPtr<UBorder>* Borders[] = { &Border_Slot_0, &Border_Slot_1, &Border_Slot_2, &Border_Slot_3, &Border_Slot_4, &Border_Slot_5, &Border_Slot_6, &Border_Slot_7, &Border_Slot_8 };
	TObjectPtr<UTextBlock>* Names[] = { &Txt_SlotName_0, &Txt_SlotName_1, &Txt_SlotName_2, &Txt_SlotName_3, &Txt_SlotName_4, &Txt_SlotName_5, &Txt_SlotName_6, &Txt_SlotName_7, &Txt_SlotName_8 };
	TObjectPtr<UTextBlock>* Counts[] = { &Txt_SlotCount_0, &Txt_SlotCount_1, &Txt_SlotCount_2, &Txt_SlotCount_3, &Txt_SlotCount_4, &Txt_SlotCount_5, &Txt_SlotCount_6, &Txt_SlotCount_7, &Txt_SlotCount_8 };
	SlotIcons.Reset();
	for (int32 Index = 0; Index < 9; ++Index)
	{
		USizeBox* SlotSize = Tree->ConstructWidget<USizeBox>();
		SlotSize->SetWidthOverride(68.f);
		SlotSize->SetHeightOverride(68.f);

		// Outer border is the frame (its colour marks the selected slot), inner border is the glass fill.
		UBorder* Frame = MakePanel(Tree, 12.f, GlassEdge, FMargin(2.f), FLinearColor::Transparent);
		UBorder* Fill = MakePanel(Tree, 10.f, Glass, FMargin(0.f), FLinearColor::Transparent);
		Frame->SetContent(Fill);
		SlotSize->AddChild(Frame);

		UOverlay* Content = Tree->ConstructWidget<UOverlay>();
		Fill->SetContent(Content);

		UImage* Icon = Tree->ConstructWidget<UImage>();
		Icon->SetDesiredSizeOverride(FVector2D(52.f, 52.f));
		Icon->SetVisibility(ESlateVisibility::Collapsed);
		UOverlaySlot* IconSlot = Content->AddChildToOverlay(Icon);
		IconSlot->SetHorizontalAlignment(HAlign_Center);
		IconSlot->SetVerticalAlignment(VAlign_Center);
		SlotIcons.Add(Icon);

		UTextBlock* Name = MakeText(Tree, 9, Text);
		Name->SetJustification(ETextJustify::Center);
		Name->SetAutoWrapText(true);
		UOverlaySlot* NameSlot = Content->AddChildToOverlay(Name);
		NameSlot->SetHorizontalAlignment(HAlign_Fill);
		NameSlot->SetVerticalAlignment(VAlign_Center);
		NameSlot->SetPadding(FMargin(4.f, 0.f));

		UTextBlock* Key = MakeText(Tree, 9, TextDim, FName("Regular"));
		Key->SetText(FText::AsNumber(Index + 1));
		UOverlaySlot* KeySlot = Content->AddChildToOverlay(Key);
		KeySlot->SetHorizontalAlignment(HAlign_Left);
		KeySlot->SetVerticalAlignment(VAlign_Top);
		KeySlot->SetPadding(FMargin(6.f, 3.f));

		UTextBlock* Count = MakeText(Tree, 12, Text);
		UOverlaySlot* CountSlot = Content->AddChildToOverlay(Count);
		CountSlot->SetHorizontalAlignment(HAlign_Right);
		CountSlot->SetVerticalAlignment(VAlign_Bottom);
		CountSlot->SetPadding(FMargin(0.f, 0.f, 6.f, 3.f));

		*Borders[Index] = Frame;
		*Names[Index] = Name;
		*Counts[Index] = Count;
		UHorizontalBoxSlot* HotbarSlot = Box_Hotbar->AddChildToHorizontalBox(SlotSize);
		HotbarSlot->SetPadding(FMargin(4.f, 0.f));
	}
	Place(Canvas, Box_Hotbar, FAnchors(0.5f, 1.f), FVector2D(0.5f, 1.f), FVector2D(0.f, -28.f));

	Txt_HeldItem = MakeText(Tree, 15, Text);
	Txt_HeldItem->SetJustification(ETextJustify::Center);
	Place(Canvas, Txt_HeldItem, FAnchors(0.5f, 1.f), FVector2D(0.5f, 1.f), FVector2D(0.f, -108.f));

	// --- Crosshair, prompt and hook charge, screen centre ------------------------------------------
	Img_Crosshair = Tree->ConstructWidget<UImage>();
	FSlateBrush Dot = Rounded(3.f, FLinearColor(1.f, 1.f, 1.f, 0.85f), FLinearColor(0.f, 0.f, 0.f, 0.35f), 1.f);
	Dot.ImageSize = FVector2D(6.f, 6.f);
	Img_Crosshair->SetBrush(Dot);
	Place(Canvas, Img_Crosshair, FAnchors(0.5f, 0.5f), FVector2D(0.5f, 0.5f), FVector2D::ZeroVector);

	Box_Prompt = MakePanel(Tree, 16.f, Glass, FMargin(16.f, 7.f));
	Txt_Prompt = MakeText(Tree, 13, Text);
	Box_Prompt->SetContent(Txt_Prompt);
	Box_Prompt->SetVisibility(ESlateVisibility::Collapsed);
	Place(Canvas, Box_Prompt, FAnchors(0.5f, 0.5f), FVector2D(0.5f, 0.f), FVector2D(0.f, 42.f));

	Box_HookCharge = Tree->ConstructWidget<USizeBox>();
	Box_HookCharge->SetWidthOverride(150.f);
	Box_HookCharge->SetHeightOverride(5.f);
	Bar_HookCharge = MakeBar(Tree, Accent);
	Box_HookCharge->AddChild(Bar_HookCharge);
	Box_HookCharge->SetVisibility(ESlateVisibility::Collapsed);
	Place(Canvas, Box_HookCharge, FAnchors(0.5f, 0.5f), FVector2D(0.5f, 0.f), FVector2D(0.f, 26.f));

	// --- Build mode banner, top centre ---------------------------------------------------------------
	Box_BuildMode = MakePanel(Tree, 14.f, Glass, FMargin(18.f, 9.f), FLinearColor(Accent.R, Accent.G, Accent.B, 0.55f));
	Txt_BuildPiece = MakeText(Tree, 13, Text);
	Box_BuildMode->SetContent(Txt_BuildPiece);
	Box_BuildMode->SetVisibility(ESlateVisibility::Collapsed);
	Place(Canvas, Box_BuildMode, FAnchors(0.5f, 0.f), FVector2D(0.5f, 0.f), FVector2D(0.f, 28.f));

	// --- Death overlay, full screen ------------------------------------------------------------------
	Overlay_Death = Tree->ConstructWidget<UBorder>();
	Overlay_Death->SetBrushColor(FLinearColor(0.f, 0.f, 0.f, 0.62f));
	Overlay_Death->SetHorizontalAlignment(HAlign_Center);
	Overlay_Death->SetVerticalAlignment(VAlign_Center);
	UVerticalBox* DeathBox = Tree->ConstructWidget<UVerticalBox>();
	Overlay_Death->SetContent(DeathBox);
	Txt_DeathCause = MakeText(Tree, 40, FLinearColor(0.97f, 0.88f, 0.80f, 1.f));
	Txt_DeathCause->SetJustification(ETextJustify::Center);
	DeathBox->AddChildToVerticalBox(Txt_DeathCause)->SetHorizontalAlignment(HAlign_Center);
	Txt_RespawnHint = MakeText(Tree, 15, TextDim, FName("Regular"));
	Txt_RespawnHint->SetJustification(ETextJustify::Center);
	UVerticalBoxSlot* HintSlot = DeathBox->AddChildToVerticalBox(Txt_RespawnHint);
	HintSlot->SetHorizontalAlignment(HAlign_Center);
	HintSlot->SetPadding(FMargin(0.f, 12.f, 0.f, 0.f));
	Overlay_Death->SetVisibility(ESlateVisibility::Collapsed);
	UCanvasPanelSlot* DeathSlot = Canvas->AddChildToCanvas(Overlay_Death);
	DeathSlot->SetAnchors(FAnchors(0.f, 0.f, 1.f, 1.f));
	DeathSlot->SetOffsets(FMargin(0.f));
}

UTexture2D* USHHUDWidget::FindItemIcon(FName Item)
{
	if (Item.IsNone() || MissingIcons.Contains(Item))
	{
		return nullptr;
	}
	if (const TObjectPtr<UTexture2D>* Cached = IconCache.Find(Item))
	{
		return Cached->Get();
	}
	const FString Name = FString::Printf(TEXT("T_Icon_%s"), *Item.ToString());
	const FString Path = FString::Printf(TEXT("/Game/SaltHorizon/UI/Icons/%s.%s"), *Name, *Name);
	UTexture2D* Texture = Cast<UTexture2D>(StaticLoadObject(UTexture2D::StaticClass(), nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet));
	if (Texture)
	{
		IconCache.Add(Item, Texture);
	}
	else
	{
		MissingIcons.Add(Item);
	}
	return Texture;
}
