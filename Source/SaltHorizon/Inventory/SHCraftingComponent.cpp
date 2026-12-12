#include "Inventory/SHCraftingComponent.h"
#include "Building/SHRaft.h"
#include "Inventory/SHCraftingRules.h"
#include "Inventory/SHInventoryComponent.h"
#include "CollisionQueryParams.h"
#include "Engine/DataTable.h"
#include "Engine/World.h"
#include "GameFramework/Controller.h"
#include "GameFramework/GameStateBase.h"
#include "GameFramework/Pawn.h"
#include "Net/UnrealNetwork.h"
#include "TimerManager.h"

USHCraftingComponent::USHCraftingComponent()
{
	PrimaryComponentTick.bCanEverTick = false;
	SetIsReplicatedByDefault(true);
}

void USHCraftingComponent::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME_CONDITION(USHCraftingComponent, Queue, COND_OwnerOnly);
	DOREPLIFETIME_CONDITION(USHCraftingComponent, UnlockedResearch, COND_OwnerOnly);
}

void USHCraftingComponent::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (UWorld* World = GetWorld())
	{
		World->GetTimerManager().ClearTimer(CraftTimer);
	}
	Super::EndPlay(EndPlayReason);
}

const FSHRecipeRow* USHCraftingComponent::FindRecipe(FName Recipe) const
{
	return RecipeTable && !SHCraftingRules::IsUnsetName(Recipe)
		? RecipeTable->FindRow<FSHRecipeRow>(Recipe, TEXT("SHCrafting"), false)
		: nullptr;
}

const FSHResearchRow* USHCraftingComponent::FindResearch(FName Research) const
{
	return ResearchTable && !SHCraftingRules::IsUnsetName(Research)
		? ResearchTable->FindRow<FSHResearchRow>(Research, TEXT("SHResearch"), false)
		: nullptr;
}

TArray<FName> USHCraftingComponent::GetRecipeNames() const
{
	return RecipeTable ? RecipeTable->GetRowNames() : TArray<FName>();
}

float USHCraftingComponent::GetRemainingCraftTime(int32 QueueIndex) const
{
	if (!Queue.IsValidIndex(QueueIndex) || Queue[QueueIndex].FinishServerTime <= 0.f || !GetWorld())
	{
		return 0.f;
	}

	double ServerTime = GetWorld()->GetTimeSeconds();
	if (const AGameStateBase* GameState = GetWorld()->GetGameState())
	{
		ServerTime = GameState->GetServerWorldTimeSeconds();
	}
	return static_cast<float>(FMath::Max(0.0, Queue[QueueIndex].FinishServerTime - ServerTime));
}

bool USHCraftingComponent::GetRecipeData(FName Recipe, FSHRecipeRow& OutRow) const
{
	if (const FSHRecipeRow* Row = FindRecipe(Recipe))
	{
		OutRow = *Row;
		return true;
	}
	return false;
}

bool USHCraftingComponent::QueueCraft(FName Recipe, int32 BatchCount)
{
	AActor* OwnerActor = GetOwner();
	if (!OwnerActor)
	{
		return false;
	}
	if (OwnerActor->HasAuthority())
	{
		ServerQueueCraft_Implementation(Recipe, BatchCount);
	}
	else
	{
		ServerQueueCraft(Recipe, BatchCount);
	}
	return true;
}

bool USHCraftingComponent::CancelCraft(int32 QueueIndex)
{
	AActor* OwnerActor = GetOwner();
	if (!OwnerActor)
	{
		return false;
	}
	if (OwnerActor->HasAuthority())
	{
		ServerCancelCraft_Implementation(QueueIndex);
	}
	else
	{
		ServerCancelCraft(QueueIndex);
	}
	return true;
}

TArray<FName> USHCraftingComponent::GetResearchNames() const
{
	return ResearchTable ? ResearchTable->GetRowNames() : TArray<FName>();
}

bool USHCraftingComponent::IsResearchUnlocked(FName Research) const
{
	return SHCraftingRules::IsUnsetName(Research) || UnlockedResearch.Contains(Research);
}

bool USHCraftingComponent::RestoreUnlockedResearchFromSave(const TArray<FName>& SavedResearch)
{
	AActor* OwnerActor = GetOwner();
	if (!OwnerActor || !OwnerActor->HasAuthority() || !ResearchTable
		|| !SHCraftingRules::IsSafeResearchCount(SavedResearch.Num()))
	{
		return false;
	}

	const TArray<FName> KnownResearch = ResearchTable->GetRowNames();
	TArray<FName> SafeResearch = SHCraftingRules::NormalizeResearchNames(SavedResearch, KnownResearch);
	if (UnlockedResearch != SafeResearch)
	{
		UnlockedResearch = MoveTemp(SafeResearch);
		NotifyResearchChanged();
	}
	return true;
}

bool USHCraftingComponent::GetResearchData(FName Research, FSHResearchRow& OutRow) const
{
	if (const FSHResearchRow* Row = FindResearch(Research))
	{
		OutRow = *Row;
		return true;
	}
	return false;
}

bool USHCraftingComponent::UnlockResearch(FName Research)
{
	AActor* OwnerActor = GetOwner();
	if (!OwnerActor)
	{
		return false;
	}
	if (OwnerActor->HasAuthority())
	{
		ServerUnlockResearch_Implementation(Research);
	}
	else
	{
		ServerUnlockResearch(Research);
	}
	return true;
}

void USHCraftingComponent::ServerQueueCraft_Implementation(FName Recipe, int32 BatchCount)
{
	AActor* OwnerActor = GetOwner();
	USHInventoryComponent* Inventory = OwnerActor ? OwnerActor->FindComponentByClass<USHInventoryComponent>() : nullptr;
	const FSHRecipeRow* Row = FindRecipe(Recipe);
	TMap<FName, int32> TotalCost;
	if (!OwnerActor || !OwnerActor->HasAuthority() || !Inventory || !Row
		|| BatchCount < 1 || BatchCount > SHCraftingRules::MaxBatchCount
		|| SHCraftingRules::IsUnsetName(Row->Output) || Row->OutputCount <= 0
		|| !Inventory->FindItemRow(Row->Output)
		|| (!SHCraftingRules::IsUnsetName(Row->ReturnsItem) && !Inventory->FindItemRow(Row->ReturnsItem))
		|| !FMath::IsFinite(Row->CraftTimeSeconds)
		|| Row->CraftTimeSeconds < 0.f || Row->CraftTimeSeconds > 3600.f
		|| Row->OutputCount > MAX_int32 / BatchCount
		|| Queue.Num() >= FMath::Max(MaxQueueEntries, 1)
		|| !SHCraftingRules::ScaleCost(Row->Cost, BatchCount, TotalCost)
		|| !Inventory->HasItems(TotalCost)
		|| (!SHCraftingRules::IsUnsetName(Row->RequiredTool) && Inventory->CountItem(Row->RequiredTool) < 1)
		|| !IsResearchUnlocked(Row->Research)
		|| !IsAtStation(Row->Station))
	{
		return;
	}
	for (const TPair<FName, int32>& Ingredient : TotalCost)
	{
		if (!Inventory->FindItemRow(Ingredient.Key))
		{
			return;
		}
	}

	FSHCraftQueueEntry Entry;
	Entry.Recipe = Recipe;
	Entry.Output = Row->Output;
	Entry.BatchCount = BatchCount;
	Entry.OutputCount = Row->OutputCount;
	Entry.ReturnsItem = Row->ReturnsItem;
	Entry.RefundCost = TotalCost;
	Entry.SecondsPerBatch = Row->CraftTimeSeconds;
	if (!Inventory->RemoveItems(TotalCost))
	{
		return;
	}
	Queue.Add(MoveTemp(Entry));
	if (Queue.Num() == 1)
	{
		StartNextCraft();
	}
	NotifyQueueChanged();
}

void USHCraftingComponent::ServerCancelCraft_Implementation(int32 QueueIndex)
{
	if (!GetOwner() || !GetOwner()->HasAuthority() || !Queue.IsValidIndex(QueueIndex))
	{
		return;
	}

	if (QueueIndex == 0)
	{
		GetWorld()->GetTimerManager().ClearTimer(CraftTimer);
	}
	const TMap<FName, int32> RefundCost = Queue[QueueIndex].RefundCost;
	Queue.RemoveAt(QueueIndex);
	RefundItems(RefundCost);
	if (QueueIndex == 0)
	{
		StartNextCraft();
	}
	NotifyQueueChanged();
}

void USHCraftingComponent::ServerUnlockResearch_Implementation(FName Research)
{
	AActor* OwnerActor = GetOwner();
	USHInventoryComponent* Inventory = OwnerActor ? OwnerActor->FindComponentByClass<USHInventoryComponent>() : nullptr;
	const FSHResearchRow* Row = FindResearch(Research);
	if (!OwnerActor || !OwnerActor->HasAuthority() || !Inventory || !Row
		|| UnlockedResearch.Contains(Research) || !SHCraftingRules::IsSafeResearchCount(UnlockedResearch.Num() + 1)
		|| SHCraftingRules::IsUnsetName(ResearchStation)
		|| !IsAtStation(ResearchStation))
	{
		return;
	}

	const TMap<FName, int32> Cost = SHCraftingRules::ResearchCost(Row->NeedsItems);
	if (Cost.Num() == 0 || !Inventory->HasItems(Cost) || !Inventory->RemoveItems(Cost))
	{
		return;
	}
	UnlockedResearch.Add(Research);
	NotifyResearchChanged();
}

void USHCraftingComponent::OnRep_Queue()
{
	OnCraftQueueChanged.Broadcast();
}

void USHCraftingComponent::OnRep_UnlockedResearch()
{
	OnResearchChanged.Broadcast();
}

bool USHCraftingComponent::IsAtStation(FName Station) const
{
	if (SHCraftingRules::IsUnsetName(Station))
	{
		return true;
	}
	const APawn* Pawn = Cast<APawn>(GetOwner());
	if (!Pawn || !GetWorld())
	{
		return false;
	}

	FVector Eyes;
	FRotator Rotation;
	if (const AController* ViewController = Pawn->GetController())
	{
		ViewController->GetPlayerViewPoint(Eyes, Rotation);
	}
	else
	{
		Eyes = Pawn->GetPawnViewLocation();
		Rotation = Pawn->GetViewRotation();
	}

	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(SHCraftingStation), false, Pawn);
	const float Reach = FMath::Clamp(FMath::IsFinite(StationRangeCm) ? StationRangeCm : 350.f, 1.f, 1000.f);
	if (!GetWorld()->LineTraceSingleByChannel(Hit, Eyes, Eyes + Rotation.Vector() * Reach, ECC_Visibility, Params))
	{
		return false;
	}
	if (const ASHRaft* Raft = Cast<ASHRaft>(Hit.GetActor()))
	{
		const int32 PieceIndex = Raft->FindPieceIndex(Hit.GetComponent());
		const TArray<FSHRaftPiece> Pieces = Raft->GetPieces();
		return Pieces.IsValidIndex(PieceIndex) && Pieces[PieceIndex].Piece == Station;
	}
	return false;
}

void USHCraftingComponent::StartNextCraft()
{
	if (!GetOwner() || !GetOwner()->HasAuthority() || Queue.IsEmpty())
	{
		return;
	}

	FSHCraftQueueEntry& Entry = Queue[0];
	const float Duration = SHCraftingRules::CraftDuration(Entry.SecondsPerBatch, Entry.BatchCount);
	if (Duration <= 0.f)
	{
		Entry.FinishServerTime = 0.f;
		NotifyQueueChanged();
		return;
	}

	double ServerTime = GetWorld()->GetTimeSeconds();
	if (const AGameStateBase* GameState = GetWorld()->GetGameState())
	{
		ServerTime = GameState->GetServerWorldTimeSeconds();
	}
	Entry.FinishServerTime = ServerTime + static_cast<double>(Duration);
	GetWorld()->GetTimerManager().SetTimer(CraftTimer, this, &USHCraftingComponent::FinishCurrentCraft, Duration, false);
	NotifyQueueChanged();
}

void USHCraftingComponent::FinishCurrentCraft()
{
	if (!GetOwner() || !GetOwner()->HasAuthority() || Queue.IsEmpty())
	{
		return;
	}

	const FSHCraftQueueEntry FinishedEntry = Queue[0];
	USHInventoryComponent* Inventory = GetOwner()->FindComponentByClass<USHInventoryComponent>();
	if (Inventory)
	{
		const int32 OutputLeft = Inventory->AddItem(FinishedEntry.Output, FinishedEntry.OutputCount * FinishedEntry.BatchCount);
		if (OutputLeft > 0)
		{
			Inventory->SpawnPickup(FinishedEntry.Output, OutputLeft);
		}
		if (!SHCraftingRules::IsUnsetName(FinishedEntry.ReturnsItem))
		{
			const int32 ReturnLeft = Inventory->AddItem(FinishedEntry.ReturnsItem, FinishedEntry.BatchCount);
			if (ReturnLeft > 0)
			{
				Inventory->SpawnPickup(FinishedEntry.ReturnsItem, ReturnLeft);
			}
		}
	}

	Queue.RemoveAt(0);
	if (!Queue.IsEmpty())
	{
		StartNextCraft();
	}
	NotifyQueueChanged();
}

void USHCraftingComponent::RefundItems(const TMap<FName, int32>& Cost)
{
	USHInventoryComponent* Inventory = GetOwner() ? GetOwner()->FindComponentByClass<USHInventoryComponent>() : nullptr;
	if (!Inventory)
	{
		return;
	}
	for (const TPair<FName, int32>& ItemCost : Cost)
	{
		const int32 Left = Inventory->AddItem(ItemCost.Key, ItemCost.Value);
		if (Left > 0)
		{
			Inventory->SpawnPickup(ItemCost.Key, Left);
		}
	}
}

void USHCraftingComponent::NotifyQueueChanged()
{
	OnCraftQueueChanged.Broadcast();
	ForceOwnerNetUpdate();
}

void USHCraftingComponent::NotifyResearchChanged()
{
	OnResearchChanged.Broadcast();
	ForceOwnerNetUpdate();
}

void USHCraftingComponent::ForceOwnerNetUpdate() const
{
	if (AActor* OwnerActor = GetOwner())
	{
		OwnerActor->ForceNetUpdate();
	}
}

// ---------------------------------------------------------------- R1 repair

TMap<FName, int32> USHCraftingComponent::HalfCost(const TMap<FName, int32>& Cost)
{
	TMap<FName, int32> Half;
	for (const TPair<FName, int32>& Pair : Cost)
	{
		if (!Pair.Key.IsNone() && Pair.Value > 0)
		{
			Half.Add(Pair.Key, FMath::Max(1, (Pair.Value + 1) / 2));
		}
	}
	return Half;
}

bool USHCraftingComponent::GetRepairCost(FName Item, TMap<FName, int32>& OutCost) const
{
	OutCost.Reset();
	if (!RecipeTable || Item.IsNone())
	{
		return false;
	}
	for (const TPair<FName, uint8*>& Pair : RecipeTable->GetRowMap())
	{
		const FSHRecipeRow* Row = reinterpret_cast<const FSHRecipeRow*>(Pair.Value);
		if (Row && Row->Output == Item)
		{
			OutCost = HalfCost(Row->Cost);
			return OutCost.Num() > 0;
		}
	}
	return false;
}

bool USHCraftingComponent::RepairSlot(int32 SlotIndex)
{
	AActor* Owner = GetOwner();
	USHInventoryComponent* Inventory = Owner ? Owner->FindComponentByClass<USHInventoryComponent>() : nullptr;
	if (!Inventory || !Owner->HasAuthority())
	{
		return false;
	}
	const FSHItemStack Stack = Inventory->GetSlot(SlotIndex);
	TMap<FName, int32> Cost;
	if (Stack.IsEmpty() || Stack.Durability >= 1.f || !GetRepairCost(Stack.Item, Cost) || !Inventory->HasItems(Cost))
	{
		return false;
	}
	return Inventory->RemoveItems(Cost) && Inventory->RestoreDurability(SlotIndex);
}
