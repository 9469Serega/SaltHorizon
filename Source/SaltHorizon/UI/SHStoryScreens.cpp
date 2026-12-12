#include "UI/SHStoryScreens.h"
#include "UI/SHUIStyle.h"
#include "World/SHStoryRules.h"
#include "World/SHStorySubsystem.h"
#include "World/SHWeatherSubsystem.h"
#include "Player/SHCharacter.h"
#include "SaltHorizonPlayerController.h"
#include "Blueprint/WidgetTree.h"
#include "Components/BackgroundBlur.h"
#include "Components/Border.h"
#include "Components/Button.h"
#include "Components/ButtonSlot.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/ScrollBox.h"
#include "Components/SizeBox.h"
#include "Components/TextBlock.h"
#include "Components/VerticalBox.h"
#include "Components/VerticalBoxSlot.h"
#include "Kismet/GameplayStatics.h"

using namespace SHUI;

namespace SHStoryUI
{
	UCanvasPanel* MakeRoot(UWidgetTree* Tree)
	{
		UCanvasPanel* Canvas = Tree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("Root"));
		Tree->RootWidget = Canvas;
		UBackgroundBlur* Blur = Tree->ConstructWidget<UBackgroundBlur>();
		Blur->SetBlurStrength(7.f);
		UBorder* Dim = Tree->ConstructWidget<UBorder>();
		Dim->SetBrushColor(FLinearColor(0.01f, 0.02f, 0.03f, 0.5f));
		Blur->AddChild(Dim);
		UCanvasPanelSlot* BlurSlot = Canvas->AddChildToCanvas(Blur);
		BlurSlot->SetAnchors(FAnchors(0.f, 0.f, 1.f, 1.f));
		BlurSlot->SetOffsets(FMargin(0.f));
		return Canvas;
	}

	UCanvasPanelSlot* PutCentre(UCanvasPanel* Canvas, UWidget* Widget)
	{
		UCanvasPanelSlot* CanvasSlot = Canvas->AddChildToCanvas(Widget);
		CanvasSlot->SetAnchors(FAnchors(0.5f, 0.5f));
		CanvasSlot->SetAlignment(FVector2D(0.5f, 0.5f));
		CanvasSlot->SetAutoSize(true);
		return CanvasSlot;
	}

	UButton* AddButton(UWidgetTree* Tree, UVerticalBox* List, const FText& Label, bool bPrimary)
	{
		using namespace SHHUDStyle;
		UButton* Button = Tree->ConstructWidget<UButton>();
		const FLinearColor Fill = bPrimary ? FLinearColor(Accent.R, Accent.G, Accent.B, 0.92f) : FLinearColor(0.07f, 0.09f, 0.12f, 0.9f);
		FButtonStyle Style;
		Style.SetNormal(Rounded(12.f, Fill, GlassEdge, 1.f));
		Style.SetHovered(Rounded(12.f, bPrimary ? FLinearColor(1.f, 0.84f, 0.5f, 1.f) : Fill * 1.8f, FLinearColor(1.f, 0.76f, 0.34f, 0.65f), 1.f));
		Style.SetPressed(Rounded(12.f, Fill * 0.8f, FLinearColor(1.f, 0.76f, 0.34f, 0.9f), 1.f));
		Style.SetNormalPadding(FMargin(0.f));
		Style.SetPressedPadding(FMargin(0.f));
		Button->SetStyle(Style);
		USizeBox* Box = Tree->ConstructWidget<USizeBox>();
		Box->SetWidthOverride(320.f);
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
		ButtonSlot->SetHorizontalAlignment(HAlign_Center);
		return Button;
	}

	UTextBlock* AddLine(UWidgetTree* Tree, UVerticalBox* List, const FText& Value, int32 Size, const FLinearColor& Color, float Top = 2.f, FName Weight = FName("Regular"))
	{
		UTextBlock* Line = MakeText(Tree, Size, Color, Weight);
		Line->SetText(Value);
		Line->SetAutoWrapText(true);
		Line->SetWrapTextAt(760.f);
		UVerticalBoxSlot* LineSlot = List->AddChildToVerticalBox(Line);
		LineSlot->SetPadding(FMargin(0.f, Top, 0.f, 2.f));
		return Line;
	}
}

// ------------------------------------------------------------------------------------------- journal

FString USHJournalScreen::TideLine(double Hours, bool bHigh)
{
	const double HourOfDay = FMath::Fmod(Hours, 24.0);
	const int32 H = FMath::FloorToInt(HourOfDay);
	const int32 M = FMath::FloorToInt((HourOfDay - H) * 60.0 + 0.5) % 60;
	return FString::Printf(TEXT("День %d, %02d:%02d — %s"), USHWeatherSubsystem::DayFromHours(Hours), H, M,
		bHigh ? TEXT("прилив, вода выше на 80 см") : TEXT("отлив, открываются рифы и лужи"));
}

void USHJournalScreen::NativeOnInitialized()
{
	Super::NativeOnInitialized();
	SetIsFocusable(true);
	if (!WidgetTree || WidgetTree->RootWidget)
	{
		return;
	}
	UWidgetTree* Tree = WidgetTree;
	UCanvasPanel* Canvas = SHStoryUI::MakeRoot(Tree);
	UBorder* Panel = MakePanel(Tree, 18.f, FLinearColor(0.02f, 0.035f, 0.05f, 0.86f), FMargin(34.f, 26.f));
	SHStoryUI::PutCentre(Canvas, Panel);
	USizeBox* Size = Tree->ConstructWidget<USizeBox>();
	Size->SetWidthOverride(820.f);
	Size->SetHeightOverride(620.f);
	Panel->SetContent(Size);
	UVerticalBox* Outer = Tree->ConstructWidget<UVerticalBox>();
	Size->AddChild(Outer);
	Header = MakeText(Tree, 26, SHHUDStyle::Text);
	Outer->AddChildToVerticalBox(Header)->SetPadding(FMargin(0.f, 0.f, 0.f, 10.f));
	UScrollBox* Scroll = Tree->ConstructWidget<UScrollBox>();
	UVerticalBoxSlot* ScrollSlot = Outer->AddChildToVerticalBox(Scroll);
	ScrollSlot->SetSize(FSlateChildSize(ESlateSizeRule::Fill));
	Body = Tree->ConstructWidget<UVerticalBox>();
	Scroll->AddChild(Body);
	UTextBlock* Hint = MakeText(Tree, 12, SHHUDStyle::TextDim, FName("Regular"));
	Hint->SetText(NSLOCTEXT("SaltHorizonUI", "JournalHint", "J или Esc — закрыть"));
	Outer->AddChildToVerticalBox(Hint)->SetPadding(FMargin(0.f, 10.f, 0.f, 0.f));
}

void USHJournalScreen::Refresh()
{
	if (!Body || !WidgetTree)
	{
		return;
	}
	using namespace SHHUDStyle;
	UWidgetTree* Tree = WidgetTree;
	Body->ClearChildren();
	UWorld* World = GetWorld();
	const USHWeatherSubsystem* Weather = World ? World->GetSubsystem<USHWeatherSubsystem>() : nullptr;
	const USHStorySubsystem* Story = World ? World->GetSubsystem<USHStorySubsystem>() : nullptr;
	const ASHCharacter* Survivor = Cast<ASHCharacter>(GetOwningPlayerPawn());
	const double Hours = Weather ? Weather->GetWorldHours() : 9.5;
	const int32 Day = USHWeatherSubsystem::DayFromHours(Hours);
	const float HourOfDay = USHWeatherSubsystem::HourOfDay(Hours);
	Header->SetText(FText::FromString(FString::Printf(TEXT("Дневник · день %d, %02d:%02d"), Day, FMath::FloorToInt(HourOfDay), FMath::FloorToInt(FMath::Frac(HourOfDay) * 60.f))));

	auto Section = [&](const TCHAR* Title)
	{
		SHStoryUI::AddLine(Tree, Body, FText::FromString(Title), 17, Accent, 14.f, FName("Bold"));
	};

	Section(TEXT("Приливы"));
	for (const SHStoryRules::FTideEvent& Event : SHStoryRules::TideTable(Hours, 4))
	{
		SHStoryUI::AddLine(Tree, Body, FText::FromString(TideLine(Event.Hours, Event.bHigh)), 14, Text);
	}
	const int32 NextSeason = [Day]()
	{
		for (int32 D = Day; D < Day + 12; ++D)
		{
			if (USHWeatherSubsystem::IsStormSeasonDay(D))
			{
				return D;
			}
		}
		return Day;
	}();
	SHStoryUI::AddLine(Tree, Body, FText::FromString(USHWeatherSubsystem::IsStormSeasonDay(Day)
		? FString(TEXT("Сейчас сезон штормов: держитесь ближе к укрытию."))
		: FString::Printf(TEXT("Сезон штормов начнётся на %d-й день и продлится два дня."), NextSeason)), 14, TextDim);

	Section(TEXT("Дорога домой"));
	const FSHStoryProgress Progress = Story ? Story->GetProgress() : FSHStoryProgress();
	auto Trial = [&](bool bDone, const TCHAR* Line)
	{
		SHStoryUI::AddLine(Tree, Body, FText::FromString(FString::Printf(TEXT("%s  %s"), bDone ? TEXT("✔") : TEXT("○"), Line)), 14, bDone ? Energy : Text);
	};
	Trial(Progress.bStormTrial, TEXT("Пережить шторм сезона штормов"));
	Trial(Progress.bGeneratorTrial, TEXT("Поднять генератор с затонувшего «Альбатроса» (внешний риф)"));
	Trial(Progress.bStationTrial, TEXT("Пройти мимо старой акулы «Капитан» к метеостанции на плоском атолле"));
	Trial(Progress.bRadioRepaired, TEXT("Починить радиомаяк: генератор и металлолом ×4"));

	Section(TEXT("Записи"));
	bool bAny = false;
	if (Story)
	{
		for (const FSHStoryPage& Page : Story->GetFoundPages())
		{
			bAny = true;
			SHStoryUI::AddLine(Tree, Body, Page.Title, 15, Text, 8.f, FName("Bold"));
			SHStoryUI::AddLine(Tree, Body, Page.Text, 14, TextDim);
		}
	}
	const int32 Notes = Survivor ? Survivor->NotesRead : 0;
	for (int32 Index = 0; Index < Notes; ++Index)
	{
		bAny = true;
		SHStoryUI::AddLine(Tree, Body, FText::FromString(FString::Printf(TEXT("Записка из бутылки №%d"), Index + 1)), 15, Text, 8.f, FName("Bold"));
		SHStoryUI::AddLine(Tree, Body, USHWeatherSubsystem::BottleNoteText(Index), 14, TextDim);
	}
	if (!bAny)
	{
		SHStoryUI::AddLine(Tree, Body, NSLOCTEXT("SaltHorizonUI", "JournalEmpty", "Пока пусто. Ищите брошенные лагеря на атоллах и бутылки на берегу после шторма."), 14, TextDim);
	}
}

FReply USHJournalScreen::NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent)
{
	if (InKeyEvent.GetKey() == EKeys::Escape || InKeyEvent.GetKey() == EKeys::J)
	{
		OnCloseRequested.ExecuteIfBound();
		return FReply::Handled();
	}
	return Super::NativeOnKeyDown(InGeometry, InKeyEvent);
}

// ------------------------------------------------------------------------------------------- ending

void USHEndingScreen::NativeOnInitialized()
{
	Super::NativeOnInitialized();
	SetIsFocusable(true);
	if (!WidgetTree || WidgetTree->RootWidget)
	{
		return;
	}
	UWidgetTree* Tree = WidgetTree;
	UCanvasPanel* Canvas = SHStoryUI::MakeRoot(Tree);
	UBorder* Panel = MakePanel(Tree, 18.f, FLinearColor(0.02f, 0.035f, 0.05f, 0.88f), FMargin(40.f, 30.f));
	SHStoryUI::PutCentre(Canvas, Panel);
	USizeBox* Size = Tree->ConstructWidget<USizeBox>();
	Size->SetWidthOverride(760.f);
	Panel->SetContent(Size);
	List = Tree->ConstructWidget<UVerticalBox>();
	Size->AddChild(List);
	SHStoryUI::AddLine(Tree, List, NSLOCTEXT("SaltHorizonUI", "RadioWorks", "Радиомаяк ожил"), 28, SHHUDStyle::Text, 0.f, FName("Bold"));
	SHStoryUI::AddLine(Tree, List, NSLOCTEXT("SaltHorizonUI", "RadioWorksText",
		"Генератор тарахтит, на мачте мигает красный огонь, в наушниках шипит эфир. Одно нажатие ключа — и вас услышат. Или можно выключить передатчик и остаться: острова уже стали домом."),
		15, SHHUDStyle::TextDim, 8.f);
	UTextBlock* Spacer = SHStoryUI::AddLine(Tree, List, FText::GetEmpty(), 8, SHHUDStyle::TextDim, 8.f);
	Spacer->SetText(FText::FromString(TEXT(" ")));
	SHStoryUI::AddButton(Tree, List, NSLOCTEXT("SaltHorizonUI", "CallHelp", "Вызвать помощь"), true)->OnClicked.AddDynamic(this, &USHEndingScreen::HandleRescue);
	SHStoryUI::AddButton(Tree, List, NSLOCTEXT("SaltHorizonUI", "StayIslands", "Остаться на островах"), false)->OnClicked.AddDynamic(this, &USHEndingScreen::HandleStay);
}

void USHEndingScreen::ShowEpilogue(bool bRescue)
{
	if (!List || !WidgetTree)
	{
		return;
	}
	UWidgetTree* Tree = WidgetTree;
	List->ClearChildren();
	UWorld* World = GetWorld();
	const USHStorySubsystem* Story = World ? World->GetSubsystem<USHStorySubsystem>() : nullptr;
	const USHWeatherSubsystem* Weather = World ? World->GetSubsystem<USHWeatherSubsystem>() : nullptr;
	const ASHCharacter* Survivor = Cast<ASHCharacter>(GetOwningPlayerPawn());
	SHStoryUI::AddLine(Tree, List, bRescue ? NSLOCTEXT("SaltHorizonUI", "EndRescueTitle", "Спасение") : NSLOCTEXT("SaltHorizonUI", "EndStayTitle", "Солёный горизонт"), 28, SHHUDStyle::Text, 0.f, FName("Bold"));
	SHStoryUI::AddLine(Tree, List, Story ? Story->GetEndingText(bRescue) : FText::GetEmpty(), 15, SHHUDStyle::TextDim, 8.f);
	const int32 Day = Weather ? Weather->GetDay() : 1;
	const int32 Pages = Story ? Story->GetFoundPages().Num() : 0;
	SHStoryUI::AddLine(Tree, List, FText::FromString(FString::Printf(TEXT("Дней на островах: %d · найдено записей лагерей: %d · прочитано записок: %d"),
		Day, Pages, Survivor ? Survivor->NotesRead : 0)), 14, SHHUDStyle::Accent, 14.f);
	if (bRescue)
	{
		SHStoryUI::AddButton(Tree, List, NSLOCTEXT("SaltHorizonUI", "ToMainMenu", "В главное меню"), true)->OnClicked.AddDynamic(this, &USHEndingScreen::HandleMainMenu);
	}
	else
	{
		SHStoryUI::AddButton(Tree, List, NSLOCTEXT("SaltHorizonUI", "KeepPlaying", "Играть дальше"), true)->OnClicked.AddDynamic(this, &USHEndingScreen::HandleMainMenu);
	}
}

void USHEndingScreen::HandleRescue()
{
	if (USHStorySubsystem* Story = GetWorld() ? GetWorld()->GetSubsystem<USHStorySubsystem>() : nullptr)
	{
		Story->ChooseEnding(true);
	}
	ShowEpilogue(true);
}

void USHEndingScreen::HandleStay()
{
	if (USHStorySubsystem* Story = GetWorld() ? GetWorld()->GetSubsystem<USHStorySubsystem>() : nullptr)
	{
		Story->ChooseEnding(false);
	}
	ShowEpilogue(false);
}

void USHEndingScreen::HandleMainMenu()
{
	const USHStorySubsystem* Story = GetWorld() ? GetWorld()->GetSubsystem<USHStorySubsystem>() : nullptr;
	ASaltHorizonPlayerController* PC = Cast<ASaltHorizonPlayerController>(GetOwningPlayer());
	if (PC)
	{
		PC->SaveGame(ASaltHorizonPlayerController::WorldSlot);
	}
	if (Story && Story->GetProgress().Ending == 1)
	{
		UGameplayStatics::SetGamePaused(this, false);
		UGameplayStatics::OpenLevel(this, FName(TEXT("/Game/SaltHorizon/Maps/L_MainMenu")));
		return;
	}
	OnCloseRequested.ExecuteIfBound();
}

FReply USHEndingScreen::NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent)
{
	return FReply::Handled(); // the choice is made with the buttons
}
