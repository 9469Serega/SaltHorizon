// Salt Horizon — editor helpers for asset scripts (tools/ue/*.py). Editor builds only; no-ops in a game build.

#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "SHEditorAnimTools.generated.h"

class USkeleton;

UCLASS()
class SALTHORIZON_API USHEditorAnimTools : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/**
	 * Make every bone except the root take its translation from the skeleton's reference pose, so clips only
	 * drive rotations (and scale). Fixes clips exported with bone offsets in the wrong unit. Returns bones set.
	 */
	UFUNCTION(BlueprintCallable, Category = "Salt Horizon|Editor")
	static int32 UseSkeletonTranslations(USkeleton* Skeleton);
};
