// Copyright Epic Games, Inc. All Rights Reserved.

using UnrealBuildTool;

public class SaltHorizon : ModuleRules
{
	public SaltHorizon(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[] {
			"Core",
			"CoreUObject",
			"Engine",
			"InputCore",
			"Json",
			"EnhancedInput",
			"AIModule",
			"StateTreeModule",
			"GameplayStateTreeModule",
			"UMG",
			"Slate",
			"Water",
			"LevelSequence",
			"MovieScene"
		});

		PrivateDependencyModuleNames.AddRange(new string[] { "SlateCore", "AnimGraphRuntime", "RHI" });

		PublicIncludePaths.AddRange(new string[] {
			"SaltHorizon",
			"SaltHorizon/Variant_Horror",
			"SaltHorizon/Variant_Horror/UI",
			"SaltHorizon/Variant_Shooter",
			"SaltHorizon/Variant_Shooter/AI",
			"SaltHorizon/Variant_Shooter/UI",
			"SaltHorizon/Variant_Shooter/Weapons"
		});

		// Uncomment if you are using Slate UI
		// PrivateDependencyModuleNames.AddRange(new string[] { "Slate", "SlateCore" });

		// Uncomment if you are using online features
		// PrivateDependencyModuleNames.Add("OnlineSubsystem");

		// To include OnlineSubsystemSteam, add it to the plugins section in your uproject file with the Enabled attribute set to true
	}
}
