#include "Inventory/SHInventoryComponent.h"
#include "Engine/DataTable.h"
#include "Net/UnrealNetwork.h"

USHInventoryComponent::USHInventoryComponent()
{
	PrimaryComponentTick.bCanEverTick = false;
	SetIsReplicatedByDefault(true);
}

void USHInventoryComponent::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME_CONDITION(USHInventoryComponent, Slots, COND_OwnerOnly);
	DOREPLIFETIME(USHInventoryComponent, SelectedSlot);
	DOREPLIFETIME(USHInventoryComponent, HeldItem);
}

void USHInventoryComponent::BeginPlay()
{
	Super::BeginPlay();
	if (GetOwner() && GetOwner()->HasAuthority())
	{
		Slots.SetNum(SlotCount);
		for (const FSHItemStack& Stack : StartingItems)
		{
			AddItem(Stack.Item, Stack.Count);
		}
		UpdateHeldItem();
	}
}

// ---------------------------------------------------------------- item data

const FSHItemRow* USHInventoryComponent::FindItemRow(FName Item) const
{
	if (!ItemTable || Item.IsNone())
	{
		return nullptr;
	}
	return ItemTable->FindRow<FSHItemRow>(Item, TEXT("SHInventory"), false);
}

bool USHInventoryComponent::GetItemData(FName Item, FSHItemRow& OutRow) const
{
	if (const FSHItemRow* Row = FindItemRow(Item))
	{
		OutRow = *Row;
		return true;
	}
	return false;
}

int32 USHInventoryComponent::GetMaxStack(FName Item) const
{
	const FSHItemRow* Row = FindItemRow(Item);
	return Row ? FMath::Max(Row->MaxStack, 1) : 1;
}

// ---------------------------------------------------------------- reading

FSHItemStack USHInventoryComponent::GetSlot(int32 Index) const
{
	return Slots.IsValidIndex(Index) ? Slots[Index] : FSHItemStack();
}

int32 USHInventoryComponent::CountItem(FName Item) const
{
	return CountInSlots(Slots, Item);
}

bool USHInventoryComponent::HasItems(const TMap<FName, int32>& Cost) const
{
	for (const TPair<FName, int32>& Pair : Cost)
	{
		if (CountItem(Pair.Key) < Pair.Value)
		{
			return false;
		}
	}
	return true;
}

// ---------------------------------------------------------------- server changes

int32 USHInventoryComponent::AddItem(FName Item, int32 Count)
{
	if (!GetOwner() || !GetOwner()->HasAuthority() || Item.IsNone() || Count <= 0)
	{
		return FMath::Max(Count, 0);
	}
	const int32 Left = AddToSlots(Slots, Item, Count, [this](FName It) { return GetMaxStack(It); });
	if (Left != Count)
	{
		Changed();
	}
	return Left;
}

bool USHInventoryComponent::RemoveItem(FName Item, int32 Count)
{
	if (!GetOwner() || !GetOwner()->HasAuthority() || Count <= 0 || CountItem(Item) < Count)
	{
		return false;
	}
	RemoveFromSlots(Slots, Item, Count);
	Changed();
	return true;
}

bool USHInventoryComponent::RemoveItems(const TMap<FName, int32>& Cost)
{
	if (!GetOwner() || !GetOwner()->HasAuthority() || !HasItems(Cost))
	{
		return false;
	}
	for (const TPair<FName, int32>& Pair : Cost)
	{
		RemoveFromSlots(Slots, Pair.Key, Pair.Value);
	}
	Changed();
	return true;
}

int32 USHInventoryComponent::RemoveFromSlot(int32 Index, int32 Count)
{
	if (!GetOwner() || !GetOwner()->HasAuthority() || !Slots.IsValidIndex(Index) || Slots[Index].IsEmpty() || Count <= 0)
	{
		return 0;
	}
	FSHItemStack& Stack = Slots[Index];
	const int32 Removed = FMath::Min(Count, Stack.Count);
	Stack.Count -= Removed;
	if (Stack.Count <= 0)
	{
		Stack.Reset();
	}
	Changed();
	return Removed;
}

void USHInventoryComponent::SetSlots(const TArray<FSHItemStack>& NewSlots)
{
	if (!GetOwner() || !GetOwner()->HasAuthority())
	{
		return;
	}
	Slots = NewSlots;
	Slots.SetNum(SlotCount);
	Changed();
}

void USHInventoryComponent::ServerMoveSlot_Implementation(int32 From, int32 To)
{
	if (MoveInSlots(Slots, From, To, [this](FName It) { return GetMaxStack(It); }))
	{
		Changed();
	}
}

void USHInventoryComponent::ServerSplitSlot_Implementation(int32 Index)
{
	if (!Slots.IsValidIndex(Index) || Slots[Index].Count < 2)
	{
		return;
	}
	const int32 Empty = Slots.IndexOfByPredicate([](const FSHItemStack& S) { return S.IsEmpty(); });
	if (Empty == INDEX_NONE)
	{
		return;
	}
	const int32 Half = Slots[Index].Count / 2;
	Slots[Index].Count -= Half;
	Slots[Empty] = FSHItemStack(Slots[Index].Item, Half);
	Changed();
}

// ---------------------------------------------------------------- hotbar

void USHInventoryComponent::SelectHotbarSlot(int32 Index)
{
	if (Index < 0 || Index >= HotbarSize || Index == SelectedSlot)
	{
		return;
	}
	ApplySelectedSlot(Index);
	if (GetOwner() && !GetOwner()->HasAuthority())
	{
		ServerSelectSlot(Index);
	}
}

void USHInventoryComponent::CycleHotbar(int32 Direction)
{
	if (Direction == 0)
	{
		return;
	}
	const int32 Step = Direction > 0 ? 1 : -1;
	SelectHotbarSlot((SelectedSlot + Step + HotbarSize) % HotbarSize);
}

void USHInventoryComponent::ServerSelectSlot_Implementation(int32 Index)
{
	if (Index >= 0 && Index < HotbarSize)
	{
		ApplySelectedSlot(Index);
	}
}

void USHInventoryComponent::ApplySelectedSlot(int32 Index)
{
	SelectedSlot = Index;
	UpdateHeldItem();
	OnSelectedSlotChanged.Broadcast(SelectedSlot);
}

void USHInventoryComponent::UpdateHeldItem()
{
	if (GetOwner() && GetOwner()->HasAuthority())
	{
		HeldItem = Slots.IsValidIndex(SelectedSlot) ? Slots[SelectedSlot].Item : NAME_None;
	}
}

void USHInventoryComponent::Changed()
{
	UpdateHeldItem();
	OnInventoryChanged.Broadcast();
}

void USHInventoryComponent::OnRep_Slots()
{
	OnInventoryChanged.Broadcast();
}

void USHInventoryComponent::OnRep_SelectedSlot()
{
	OnSelectedSlotChanged.Broadcast(SelectedSlot);
}

// ---------------------------------------------------------------- pure slot logic

int32 USHInventoryComponent::AddToSlots(TArray<FSHItemStack>& InSlots, FName Item, int32 Count, FSHMaxStackFn MaxStack)
{
	if (Item.IsNone() || Count <= 0)
	{
		return FMath::Max(Count, 0);
	}
	const int32 Max = FMath::Max(MaxStack(Item), 1);

	for (FSHItemStack& Stack : InSlots)
	{
		if (Count <= 0)
		{
			break;
		}
		if (Stack.Item == Item && Stack.Count > 0 && Stack.Count < Max)
		{
			const int32 Put = FMath::Min(Max - Stack.Count, Count);
			Stack.Count += Put;
			Count -= Put;
		}
	}
	for (FSHItemStack& Stack : InSlots)
	{
		if (Count <= 0)
		{
			break;
		}
		if (Stack.IsEmpty())
		{
			const int32 Put = FMath::Min(Max, Count);
			Stack = FSHItemStack(Item, Put);
			Count -= Put;
		}
	}
	return Count;
}

int32 USHInventoryComponent::RemoveFromSlots(TArray<FSHItemStack>& InSlots, FName Item, int32 Count)
{
	int32 Removed = 0;
	for (int32 i = InSlots.Num() - 1; i >= 0 && Removed < Count; --i)
	{
		FSHItemStack& Stack = InSlots[i];
		if (Stack.Item != Item || Stack.Count <= 0)
		{
			continue;
		}
		const int32 Take = FMath::Min(Stack.Count, Count - Removed);
		Stack.Count -= Take;
		Removed += Take;
		if (Stack.Count <= 0)
		{
			Stack.Reset();
		}
	}
	return Removed;
}

int32 USHInventoryComponent::CountInSlots(const TArray<FSHItemStack>& InSlots, FName Item)
{
	int32 Total = 0;
	for (const FSHItemStack& Stack : InSlots)
	{
		if (Stack.Item == Item && Stack.Count > 0)
		{
			Total += Stack.Count;
		}
	}
	return Total;
}

bool USHInventoryComponent::MoveInSlots(TArray<FSHItemStack>& InSlots, int32 From, int32 To, FSHMaxStackFn MaxStack)
{
	if (From == To || !InSlots.IsValidIndex(From) || !InSlots.IsValidIndex(To) || InSlots[From].IsEmpty())
	{
		return false;
	}
	FSHItemStack& Src = InSlots[From];
	FSHItemStack& Dst = InSlots[To];

	if (Dst.Item == Src.Item && !Dst.IsEmpty())
	{
		const int32 Max = FMath::Max(MaxStack(Src.Item), 1);
		const int32 Put = FMath::Min(Max - Dst.Count, Src.Count);
		if (Put <= 0)
		{
			return false; // destination stack is already full
		}
		Dst.Count += Put;
		Src.Count -= Put;
		if (Src.Count <= 0)
		{
			Src.Reset();
		}
		return true;
	}

	Swap(Src, Dst);
	if (Src.IsEmpty())
	{
		Src.Reset();
	}
	return true;
}
