// Salt Horizon — R0 single-player main menu, laid out in C++ (style of the T64 pause menu).

#include "UI/SHMainMenu.h"

#include "Blueprint/WidgetTree.h"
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
#include "Dom/JsonObject.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "SaltHorizonPlayerController.h"
#include "UI/SHGameMenus.h"
#include "UI/SHSettings.h"
#include "UI/SHUIStyle.h"

const TCHAR* USHMainMenu::GameMap = TEXT("/Game/SaltHorizon/Maps/L_IslandSlice");

namespace SHMainMenuUI
{
	FButtonStyle MenuButtonStyle(const FLinearColor& Normal, const FLinearColor& Hovered)
	{
		FButtonStyle Style;
		Style.SetNormal(SHHUDStyle::Rounded(12.f, Normal, SHHUDStyle::GlassEdge, 1.f));
		Style.SetHovered(SHHUDStyle::Rounded(12.f, Hovered, FLinearColor(1.f, 0.76f, 0.34f, 0.65f), 1.f));
		Style.SetPressed(SHHUDStyle::Rounded(12.f, Normal * 0.8f, FLinearColor(1.f, 0.76f, 0.34f, 0.9f), 1.f));
		Style.SetDisabled(SHHUDStyle::Rounded(12.f, Normal * FLinearColor(1.f, 1.f, 1.f, 0.35f)));
		Style.SetNormalPadding(FMargin(0.f));
		Style.SetPressedPadding(FMargin(0.f));
		return Style;
	}

	UButton* AddMenuButton(UWidgetTree* Tree, UVerticalBox* List, const FText& Label, bool bPrimary, UTextBlock** OutCaption = nullptr)
	{
		using namespace SHHUDStyle;
		using namespace SHUI;
		UButton* Button = Tree->ConstructWidget<UButton>();
		const FLinearColor Fill = bPrimary ? FLinearColor(Accent.R, Accent.G, Accent.B, 0.92f) : FLinearColor(0.07f, 0.09f, 0.12f, 0.82f);
		Button->SetStyle(MenuButtonStyle(Fill, bPrimary ? FLinearColor(1.f, 0.84f, 0.5f, 1.f) : Fill * 1.8f));
		USizeBox* Box = Tree->ConstructWidget<USizeBox>();
		Box->SetWidthOverride(320.f);
		Box->SetHeightOverride(50.f);
		UTextBlock* Caption = MakeText(Tree, 16, bPrimary ? FLinearColor(0.08f, 0.06f, 0.03f, 1.f) : Text);
		Caption->SetShadowColorAndOpacity(FLinearColor::Transparent);
		Caption->SetText(Label);
		Caption->SetJustification(ETextJustify::Center);
		if (UButtonSlot* CaptionSlot = Cast<UButtonSlot>(Button->AddChild(Caption)))
		{
			CaptionSlot->SetHorizontalAlignment(HAlign_Center);
			CaptionSlot->SetVerticalAlignment(VAlign_Center);
		}
		Box->AddChild(Button);
		List->AddChildToVerticalBox(Box)->SetPadding(FMargin(0.f, 6.f));
		if (OutCaption)
		{
			*OutCaption = Caption;
		}
		return Button;
	}

	FString CreditsPath()
	{
		return FPaths::ProjectContentDir() / TEXT("SaltHorizon/Data/Credits.json");
	}
}

bool USHMainMenu::ParseCredits(const FString& Json, TArray<FSHCreditsSection>& OutSections)
{
	OutSections.Reset();
	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Json);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		return false;
	}
	const TArray<TSharedPtr<FJsonValue>>* Sections = nullptr;
	if (!Root->TryGetArrayField(TEXT("sections"), Sections))
	{
		return false;
	}
	for (const TSharedPtr<FJsonValue>& Value : *Sections)
	{
		const TSharedPtr<FJsonObject>* Object = nullptr;
		if (!Value.IsValid() || !Value->TryGetObject(Object))
		{
			continue;
		}
		FSHCreditsSection Section;
		(*Object)->TryGetStringField(TEXT("title"), Section.Title);
		(*Object)->TryGetStringArrayField(TEXT("lines"), Section.Lines);
		if (!Section.Title.IsEmpty() || Section.Lines.Num() > 0)
		{
			OutSections.Add(MoveTemp(Section));
		}
	}
	return true;
}

void USHMainMenu::NativeOnInitialized()
{
	Super::NativeOnInitialized();
	SetIsFocusable(true);
	if (!WidgetTree || WidgetTree->RootWidget)
	{
		return;
	}
	using namespace SHHUDStyle;
		using namespace SHUI;
	UWidgetTree* Tree = WidgetTree;
	UCanvasPanel* Canvas = Tree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("Root"));
	Tree->RootWidget = Canvas;

	// Left column over the live bay: title, then the buttons.
	UVerticalBox* Main = Tree->ConstructWidget<UVerticalBox>();
	UTextBlock* Title = MakeText(Tree, 54, Text);
	Title->SetText(NSLOCTEXT("SaltHorizonUI", "GameTitle", "Солёный горизонт"));
	Main->AddChildToVerticalBox(Title);
	UTextBlock* Subtitle = MakeText(Tree, 16, TextDim, FName("Regular"));
	Subtitle->SetText(NSLOCTEXT("SaltHorizonUI", "GameSubtitle", "Выживание на островах тропического океана"));
	Main->AddChildToVerticalBox(Subtitle)->SetPadding(FMargin(2.f, 0.f, 0.f, 34.f));

	const bool bHasSave = UGameplayStatics::DoesSaveGameExist(ASaltHorizonPlayerController::WorldSlot, 0);
	if (bHasSave)
	{
		ContinueButton = SHMainMenuUI::AddMenuButton(Tree, Main, NSLOCTEXT("SaltHorizonUI", "Continue", "Продолжить"), true);
		ContinueButton->OnClicked.AddDynamic(this, &USHMainMenu::HandleContinue);
	}
	UTextBlock* NewCaption = nullptr;
	SHMainMenuUI::AddMenuButton(Tree, Main, NSLOCTEXT("SaltHorizonUI", "NewGame", "Новая игра"), !bHasSave, &NewCaption)
		->OnClicked.AddDynamic(this, &USHMainMenu::HandleNewGame);
	NewGameCaption = NewCaption;
	SHMainMenuUI::AddMenuButton(Tree, Main, NSLOCTEXT("SaltHorizonUI", "Settings", "Настройки"), false)
		->OnClicked.AddDynamic(this, &USHMainMenu::HandleSettings);
	SHMainMenuUI::AddMenuButton(Tree, Main, NSLOCTEXT("SaltHorizonUI", "Credits", "Титры"), false)
		->OnClicked.AddDynamic(this, &USHMainMenu::HandleCredits);
	SHMainMenuUI::AddMenuButton(Tree, Main, NSLOCTEXT("SaltHorizonUI", "Quit", "Выйти из игры"), false)
		->OnClicked.AddDynamic(this, &USHMainMenu::HandleQuit);
	UCanvasPanelSlot* MainSlot = Canvas->AddChildToCanvas(Main);
	MainSlot->SetAnchors(FAnchors(0.f, 0.5f));
	MainSlot->SetAlignment(FVector2D(0.f, 0.5f));
	MainSlot->SetPosition(FVector2D(96.f, 0.f));
	MainSlot->SetAutoSize(true);
	MainPanel = Main;

	// Credits: a glass panel with a scroll list, hidden until "Титры".
	UBorder* Panel = MakePanel(Tree, 18.f, FLinearColor(0.02f, 0.035f, 0.05f, 0.86f), FMargin(34.f, 26.f));
	UVerticalBox* PanelBox = Tree->ConstructWidget<UVerticalBox>();
	Panel->SetContent(PanelBox);
	UTextBlock* CreditsTitle = MakeText(Tree, 28, Text);
	CreditsTitle->SetText(NSLOCTEXT("SaltHorizonUI", "CreditsTitle", "Титры"));
	PanelBox->AddChildToVerticalBox(CreditsTitle)->SetPadding(FMargin(0.f, 0.f, 0.f, 14.f));
	USizeBox* ScrollSize = Tree->ConstructWidget<USizeBox>();
	ScrollSize->SetWidthOverride(760.f);
	ScrollSize->SetHeightOverride(520.f);
	UScrollBox* Scroll = Tree->ConstructWidget<UScrollBox>();
	ScrollSize->AddChild(Scroll);
	CreditsList = Tree->ConstructWidget<UVerticalBox>();
	Scroll->AddChild(CreditsList);
	PanelBox->AddChildToVerticalBox(ScrollSize);
	SHMainMenuUI::AddMenuButton(Tree, PanelBox, NSLOCTEXT("SaltHorizonUI", "Back", "Назад"), false)
		->OnClicked.AddDynamic(this, &USHMainMenu::HandleBack);
	UCanvasPanelSlot* PanelSlot = Canvas->AddChildToCanvas(Panel);
	PanelSlot->SetAnchors(FAnchors(0.5f, 0.5f));
	PanelSlot->SetAlignment(FVector2D(0.5f, 0.5f));
	PanelSlot->SetAutoSize(true);
	Panel->SetVisibility(ESlateVisibility::Collapsed);
	CreditsPanel = Panel;
}

void USHMainMenu::BuildCredits()
{
	if (!CreditsList || CreditsList->GetChildrenCount() > 0)
	{
		return;
	}
	using namespace SHHUDStyle;
		using namespace SHUI;
	FString Json;
	TArray<FSHCreditsSection> Sections;
	if (!FFileHelper::LoadFileToString(Json, *SHMainMenuUI::CreditsPath()) || !ParseCredits(Json, Sections))
	{
		FSHCreditsSection Fallback;
		Fallback.Title = TEXT("Солёный горизонт");
		Fallback.Lines.Add(TEXT("Список авторов не найден."));
		Sections.Add(Fallback);
	}
	for (const FSHCreditsSection& Section : Sections)
	{
		UTextBlock* Heading = MakeText(WidgetTree, 17, Accent);
		Heading->SetText(FText::FromString(Section.Title));
		CreditsList->AddChildToVerticalBox(Heading)->SetPadding(FMargin(0.f, 12.f, 0.f, 4.f));
		for (const FString& Line : Section.Lines)
		{
			UTextBlock* Entry = MakeText(WidgetTree, 13, Text, FName("Regular"));
			Entry->SetAutoWrapText(true);
			Entry->SetText(FText::FromString(Line));
			CreditsList->AddChildToVerticalBox(Entry)->SetPadding(FMargin(0.f, 1.f));
		}
	}
}

void USHMainMenu::ShowMain()
{
	if (MainPanel)
	{
		MainPanel->SetVisibility(ESlateVisibility::Visible);
	}
	if (CreditsPanel)
	{
		CreditsPanel->SetVisibility(ESlateVisibility::Collapsed);
	}
}

FReply USHMainMenu::NativeOnKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent)
{
	if (InKeyEvent.GetKey() == EKeys::Escape && CreditsPanel && CreditsPanel->IsVisible())
	{
		HandleBack();
		return FReply::Handled();
	}
	return Super::NativeOnKeyDown(InGeometry, InKeyEvent);
}

void USHMainMenu::DebugPress(int32 Action)
{
	switch (Action)
	{
	case 0: HandleNewGame(); break;
	case 1: if (ContinueButton) { HandleContinue(); } break;
	case 2: HandleCredits(); break;
	default: HandleBack(); break;
	}
}

void USHMainMenu::HandleNewGame()
{
	const bool bHasSave = UGameplayStatics::DoesSaveGameExist(ASaltHorizonPlayerController::WorldSlot, 0);
	if (bHasSave && !bConfirmNewGame)
	{
		bConfirmNewGame = true;
		if (NewGameCaption)
		{
			NewGameCaption->SetText(NSLOCTEXT("SaltHorizonUI", "NewGameConfirm", "Начать заново? Сохранение удалится"));
		}
		return;
	}
	if (bHasSave)
	{
		UGameplayStatics::DeleteGameInSlot(ASaltHorizonPlayerController::WorldSlot, 0);
	}
	UGameplayStatics::OpenLevel(this, FName(GameMap));
}

void USHMainMenu::HandleContinue()
{
	UGameplayStatics::OpenLevel(this, FName(GameMap), true, TEXT("SHLoad"));
}

void USHMainMenu::HandleSettings()
{
	OnSettingsRequested.ExecuteIfBound();
}

void USHMainMenu::HandleCredits()
{
	BuildCredits();
	if (MainPanel)
	{
		MainPanel->SetVisibility(ESlateVisibility::Collapsed);
	}
	if (CreditsPanel)
	{
		CreditsPanel->SetVisibility(ESlateVisibility::Visible);
	}
}

void USHMainMenu::HandleBack()
{
	ShowMain();
}

void USHMainMenu::HandleQuit()
{
	UKismetSystemLibrary::QuitGame(this, GetOwningPlayer(), EQuitPreference::Quit, false);
}

// ---------------------------------------------------------------------------------------------------

ASHMainMenuController::ASHMainMenuController()
{
	bShowMouseCursor = true;
	bEnableClickEvents = true;
	bAutoManageActiveCameraTarget = false;
}

void ASHMainMenuController::BeginPlay()
{
	Super::BeginPlay();
	if (!IsLocalPlayerController())
	{
		return;
	}
	FSHPlayerSettings::Get().Apply(this);
	Menu = CreateWidget<USHMainMenu>(this, USHMainMenu::StaticClass());
	if (!Menu)
	{
		return;
	}
	Menu->OnSettingsRequested.BindUObject(this, &ASHMainMenuController::OpenSettings);
	Menu->AddToPlayerScreen(10);
	Focus(Menu);
}

void ASHMainMenuController::Focus(UUserWidget* Widget)
{
	FInputModeUIOnly Mode;
	Mode.SetWidgetToFocus(Widget->TakeWidget());
	Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	SetInputMode(Mode);
	SetShowMouseCursor(true);
}

void ASHMainMenuController::OpenSettings()
{
	if (!Settings)
	{
		Settings = CreateWidget<USHSettingsMenu>(this, USHSettingsMenu::StaticClass());
		if (!Settings)
		{
			return;
		}
		Settings->OnBackRequested.BindUObject(this, &ASHMainMenuController::BackFromSettings);
	}
	if (Menu)
	{
		Menu->SetVisibility(ESlateVisibility::Collapsed);
	}
	if (!Settings->IsInViewport())
	{
		Settings->AddToPlayerScreen(20);
	}
	Settings->LoadWorkingCopy();
	Focus(Settings);
}

void ASHMainMenuController::BackFromSettings()
{
	if (Settings && Settings->IsInViewport())
	{
		Settings->RemoveFromParent();
	}
	if (Menu)
	{
		Menu->SetVisibility(ESlateVisibility::Visible);
		Menu->ShowMain();
		Focus(Menu);
	}
}
