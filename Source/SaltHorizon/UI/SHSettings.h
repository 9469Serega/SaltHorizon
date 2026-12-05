// Salt Horizon — player settings that UGameUserSettings does not cover (mouse, field of view, volume).
// Stored in GameUserSettings.ini, section [SaltHorizon.Settings]; graphics stay in UGameUserSettings.

#pragma once

#include "CoreMinimal.h"

struct SALTHORIZON_API FSHPlayerSettings
{
	float MouseSensitivity = 1.f;   // 0.2 .. 3
	bool bInvertY = false;
	float FieldOfView = 90.f;       // world camera, 70 .. 110 (the hands keep their own FOV)
	float MasterVolume = 1.f;       // 0 .. 1
	bool bShowFPS = false;

	/** Current settings (loaded from disk on first use). */
	static FSHPlayerSettings& Get();
	void Load();
	void Save() const;
	/** Push volume, FPS counter and field of view into the running game. */
	void Apply(const UObject* WorldContext) const;
};
