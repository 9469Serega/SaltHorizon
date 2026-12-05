// Salt Horizon — T64 shared UI style: dark glass panels with rounded corners, light text, accent colour.
// Used by the C++ HUD (SHHUDWidgetLayout.cpp) and the menus (SHGameMenus.cpp).

#pragma once

#include "CoreMinimal.h"
#include "Blueprint/WidgetTree.h"
#include "Components/Border.h"
#include "Components/ProgressBar.h"
#include "Components/TextBlock.h"
#include "Engine/Texture2D.h"
#include "Styling/CoreStyle.h"

namespace SHHUDStyle
{
	inline const FLinearColor Glass(0.02f, 0.035f, 0.05f, 0.58f);
	inline const FLinearColor GlassEdge(1.f, 1.f, 1.f, 0.10f);
	inline const FLinearColor Text(0.96f, 0.95f, 0.92f, 1.f);
	inline const FLinearColor TextDim(0.80f, 0.82f, 0.84f, 0.85f);
	inline const FLinearColor Accent(1.f, 0.76f, 0.34f, 1.f);
	inline const FLinearColor Health(0.93f, 0.29f, 0.30f, 1.f);
	inline const FLinearColor Food(0.96f, 0.64f, 0.23f, 1.f);
	inline const FLinearColor Water(0.26f, 0.64f, 0.96f, 1.f);
	inline const FLinearColor Energy(0.48f, 0.85f, 0.55f, 1.f);
	inline const FLinearColor Oxygen(0.45f, 0.90f, 0.95f, 1.f);
	inline const FLinearColor Poison(0.70f, 0.48f, 0.95f, 1.f);

	inline FSlateBrush Rounded(float Radius, const FLinearColor& Fill, const FLinearColor& Outline = FLinearColor::Transparent, float OutlineWidth = 0.f)
	{
		FSlateBrush Brush;
		Brush.DrawAs = ESlateBrushDrawType::RoundedBox;
		Brush.TintColor = FSlateColor(Fill);
		Brush.OutlineSettings = FSlateBrushOutlineSettings(FVector4(Radius, Radius, Radius, Radius), FSlateColor(Outline), OutlineWidth);
		Brush.OutlineSettings.RoundingType = ESlateBrushRoundingType::FixedRadius;
		return Brush;
	}

	inline FSlateFontInfo Font(int32 Size, const FName Weight = FName("Bold"))
	{
		return FCoreStyle::GetDefaultFontStyle(Weight, Size);
	}

	inline UTexture2D* LoadUITexture(const TCHAR* Name)
	{
		const FString Path = FString::Printf(TEXT("/Game/SaltHorizon/UI/Textures/%s.%s"), Name, Name);
		return Cast<UTexture2D>(StaticLoadObject(UTexture2D::StaticClass(), nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet));
	}
}

namespace SHUI
{
	inline UTextBlock* MakeText(UWidgetTree* Tree, int32 Size, const FLinearColor& Color, FName Weight = FName("Bold"))
	{
		UTextBlock* Text = Tree->ConstructWidget<UTextBlock>();
		Text->SetFont(SHHUDStyle::Font(Size, Weight));
		Text->SetColorAndOpacity(FSlateColor(Color));
		Text->SetShadowOffset(FVector2D(1.f, 1.f));
		Text->SetShadowColorAndOpacity(FLinearColor(0.f, 0.f, 0.f, 0.55f));
		return Text;
	}

	inline UBorder* MakePanel(UWidgetTree* Tree, float Radius, const FLinearColor& Fill, const FMargin& Padding, const FLinearColor& Edge = SHHUDStyle::GlassEdge)
	{
		UBorder* Border = Tree->ConstructWidget<UBorder>();
		Border->SetBrush(SHHUDStyle::Rounded(Radius, FLinearColor::White, Edge, Edge.A > 0.f ? 1.f : 0.f));
		Border->SetBrushColor(Fill);
		Border->SetPadding(Padding);
		return Border;
	}

	inline UProgressBar* MakeBar(UWidgetTree* Tree, const FLinearColor& Color)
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
}

namespace SHUI
{
	/** Icon texture for an item (/Game/SaltHorizon/UI/Icons/T_Icon_<item>), or null when it has none yet. */
	inline UTexture2D* LoadItemIcon(FName Item)
	{
		if (Item.IsNone())
		{
			return nullptr;
		}
		const FString Name = FString::Printf(TEXT("T_Icon_%s"), *Item.ToString());
		const FString Path = FString::Printf(TEXT("/Game/SaltHorizon/UI/Icons/%s.%s"), *Name, *Name);
		return Cast<UTexture2D>(StaticLoadObject(UTexture2D::StaticClass(), nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet));
	}
}
