#include "Items/SHItemVisuals.h"
#include "Engine/StaticMesh.h"

UStaticMesh* USHItemVisuals::LoadMesh(FName Item) const
{
	if (const FSHItemVisual* Visual = Items.Find(Item))
	{
		if (UStaticMesh* Mesh = Visual->Mesh.LoadSynchronous())
		{
			return Mesh;
		}
	}
	return FallbackMesh.LoadSynchronous();
}
