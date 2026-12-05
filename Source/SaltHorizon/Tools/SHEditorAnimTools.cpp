#include "Tools/SHEditorAnimTools.h"

#include "Animation/Skeleton.h"

int32 USHEditorAnimTools::UseSkeletonTranslations(USkeleton* Skeleton)
{
	int32 Count = 0;
#if WITH_EDITOR
	if (!Skeleton)
	{
		return 0;
	}
	const int32 NumBones = Skeleton->GetReferenceSkeleton().GetRawBoneNum();
	for (int32 Index = 1; Index < NumBones; ++Index)
	{
		Skeleton->SetBoneTranslationRetargetingMode(Index, EBoneTranslationRetargetingMode::Skeleton, false);
		++Count;
	}
	Skeleton->MarkPackageDirty();
#endif
	return Count;
}
