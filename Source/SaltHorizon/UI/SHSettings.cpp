// Salt Horizon — player settings storage and application.

#include "UI/SHSettings.h"

#include "AudioDevice.h"
#include "Camera/CameraComponent.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/ConfigCacheIni.h"
#include "SaltHorizonCharacter.h"

namespace
{
	const TCHAR* SettingsSection = TEXT("SaltHorizon.Settings");
}

FSHPlayerSettings& FSHPlayerSettings::Get()
{
	static FSHPlayerSettings Settings;
	static bool bLoaded = false;
	if (!bLoaded)
	{
		bLoaded = true;
		Settings.Load();
	}
	return Settings;
}

void FSHPlayerSettings::Load()
{
	if (!GConfig)
	{
		return;
	}
	GConfig->GetFloat(SettingsSection, TEXT("MouseSensitivity"), MouseSensitivity, GGameUserSettingsIni);
	GConfig->GetBool(SettingsSection, TEXT("InvertY"), bInvertY, GGameUserSettingsIni);
	GConfig->GetFloat(SettingsSection, TEXT("FieldOfView"), FieldOfView, GGameUserSettingsIni);
	GConfig->GetFloat(SettingsSection, TEXT("MasterVolume"), MasterVolume, GGameUserSettingsIni);
	GConfig->GetBool(SettingsSection, TEXT("ShowFPS"), bShowFPS, GGameUserSettingsIni);
	MouseSensitivity = FMath::Clamp(MouseSensitivity, 0.2f, 3.f);
	FieldOfView = FMath::Clamp(FieldOfView, 70.f, 110.f);
	MasterVolume = FMath::Clamp(MasterVolume, 0.f, 1.f);
}

void FSHPlayerSettings::Save() const
{
	if (!GConfig)
	{
		return;
	}
	GConfig->SetFloat(SettingsSection, TEXT("MouseSensitivity"), MouseSensitivity, GGameUserSettingsIni);
	GConfig->SetBool(SettingsSection, TEXT("InvertY"), bInvertY, GGameUserSettingsIni);
	GConfig->SetFloat(SettingsSection, TEXT("FieldOfView"), FieldOfView, GGameUserSettingsIni);
	GConfig->SetFloat(SettingsSection, TEXT("MasterVolume"), MasterVolume, GGameUserSettingsIni);
	GConfig->SetBool(SettingsSection, TEXT("ShowFPS"), bShowFPS, GGameUserSettingsIni);
	GConfig->Flush(false, GGameUserSettingsIni);
}

void FSHPlayerSettings::Apply(const UObject* WorldContext) const
{
	UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(WorldContext, EGetWorldErrorMode::ReturnNull) : nullptr;
	if (!World)
	{
		return;
	}
	if (FAudioDeviceHandle Audio = World->GetAudioDevice())
	{
		Audio->SetTransientPrimaryVolume(MasterVolume);
	}
	if (APlayerController* PC = World->GetFirstPlayerController())
	{
		PC->ConsoleCommand(bShowFPS ? TEXT("stat fps") : TEXT("stat none"));
		if (ASaltHorizonCharacter* Character = Cast<ASaltHorizonCharacter>(PC->GetPawn()))
		{
			if (UCameraComponent* Camera = Character->GetFirstPersonCameraComponent())
			{
				Camera->SetFieldOfView(FieldOfView);
			}
		}
	}
}
