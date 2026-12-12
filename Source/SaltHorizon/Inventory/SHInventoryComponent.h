// Salt Horizon — player inventory: 36 slots, the first 9 are the hotbar.
// Server-authoritative. Slots replicate to the owner only; the selected item
// replicates to everyone (what the character holds in hand).
// Item data (MaxStack etc.) comes from the Items DataTable (rows FSHItemRow, see Data/README.md).

#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "Items/SHItemTypes.h"
#include "Templates/Function.h"
#include "SHInventoryComponent.generated.h"

class UDataTable;
class ASHPickupActor;

/** Max stack size of an item (pure slot logic takes it as a function so tests need no DataTable). */
using FSHMaxStackFn = TFunctionRef<int32(FName)>;

USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHItemStack
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Inventory")
	FName Item;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Inventory")
	int32 Count = 0;

	/** R1: 1 fresh .. 0 spoiled (food with SpoilSeconds); merged stacks average by count. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Inventory")
	float Freshness = 1.f;

	/** R1: 1 new .. 0 broken (tools with Uses); a broken tool stays and is repaired. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Inventory")
	float Durability = 1.f;

	FSHItemStack() = default;
	FSHItemStack(FName InItem, int32 InCount) : Item(InItem), Count(InCount) {}

	bool IsEmpty() const { return Item.IsNone() || Count <= 0; }
	bool IsBroken() const { return !IsEmpty() && Durability <= 0.f; }
	void Reset() { Item = NAME_None; Count = 0; Freshness = 1.f; Durability = 1.f; }

	bool operator==(const FSHItemStack& Other) const { return Item == Other.Item && Count == Other.Count; }
};

DECLARE_DYNAMIC_MULTICAST_DELEGATE(FSHOnInventoryChanged);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FSHOnSelectedSlotChanged, int32, SlotIndex);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FSHOnItemUsed, FName, Item);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FSHOnHeldItemChanged, FName, Item);

UCLASS(ClassGroup = (SaltHorizon), meta = (BlueprintSpawnableComponent))
class SALTHORIZON_API USHInventoryComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	USHInventoryComponent();

	/** Item rows (FSHItemRow), DT_Items. Without it every item stacks to 1. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Inventory")
	TObjectPtr<UDataTable> ItemTable;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Inventory", meta = (ClampMin = "1"))
	int32 SlotCount = 36;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Inventory", meta = (ClampMin = "1"))
	int32 HotbarSize = 9;

	/** Given on spawn (server), e.g. a knife and a coconut for testing. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Inventory")
	TArray<FSHItemStack> StartingItems;

	UPROPERTY(BlueprintAssignable, Category = "Inventory")
	FSHOnInventoryChanged OnInventoryChanged;

	UPROPERTY(BlueprintAssignable, Category = "Inventory")
	FSHOnSelectedSlotChanged OnSelectedSlotChanged;

	/** An item was eaten/drunk/used: on the server and on the owning client (eat animation, sound). */
	UPROPERTY(BlueprintAssignable, Category = "Inventory")
	FSHOnItemUsed OnItemUsed;

	/** The item in hand changed (on the server and every client): show its mesh. */
	UPROPERTY(BlueprintAssignable, Category = "Inventory")
	FSHOnHeldItemChanged OnHeldItemChanged;

	/** What dropped items become (BP_Pickup with meshes per item). */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Inventory")
	TSubclassOf<ASHPickupActor> PickupClass;

	/** Can the item in this slot be eaten, drunk or used on yourself (Food, Drink, Heal). */
	UFUNCTION(BlueprintPure, Category = "Inventory")
	bool IsSlotConsumable(int32 Index) const;

	// ---- reading (anywhere)

	UFUNCTION(BlueprintPure, Category = "Inventory")
	TArray<FSHItemStack> GetSlots() const { return Slots; }

	const TArray<FSHItemStack>& GetSlotsRef() const { return Slots; }

	UFUNCTION(BlueprintPure, Category = "Inventory")
	FSHItemStack GetSlot(int32 Index) const;

	UFUNCTION(BlueprintPure, Category = "Inventory")
	int32 GetSelectedSlot() const { return SelectedSlot; }

	/** The item in hand (selected hotbar slot); None if empty. Valid on every client. */
	UFUNCTION(BlueprintPure, Category = "Inventory")
	FName GetHeldItem() const { return HeldItem; }

	UFUNCTION(BlueprintPure, Category = "Inventory")
	int32 CountItem(FName Item) const;

	UFUNCTION(BlueprintPure, Category = "Inventory")
	bool HasItems(const TMap<FName, int32>& Cost) const;

	UFUNCTION(BlueprintPure, Category = "Inventory")
	int32 GetMaxStack(FName Item) const;

	/** Item row from ItemTable; false if unknown. */
	UFUNCTION(BlueprintPure, Category = "Inventory")
	bool GetItemData(FName Item, FSHItemRow& OutRow) const;

	const FSHItemRow* FindItemRow(FName Item) const;

	// ---- changing (server)

	/** Adds as many as fit; returns how many did not fit. */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Inventory")
	int32 AddItem(FName Item, int32 Count);

	/** R1: AddItem keeping the state of what is picked up (a worn tool, half-spoiled fish). */
	int32 AddItemWithState(FName Item, int32 Count, float Freshness, float Durability);

	/** Removes Count of Item only if there are that many; true on success. */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Inventory")
	bool RemoveItem(FName Item, int32 Count);

	/** Removes a whole recipe cost only if all of it is there. */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Inventory")
	bool RemoveItems(const TMap<FName, int32>& Cost);

	/** R1: wear the tool in hand by one use (Uses from its row). Returns true when it just broke. */
	bool WearHeldTool();

	/** R1: the tool in hand is broken (Durability 0): it does nothing until repaired. */
	UFUNCTION(BlueprintPure, Category = "Inventory")
	bool IsHeldToolBroken() const;

	/** R1: set one slot's durability back to 1 (repair is paid by USHCraftingComponent::RepairSlot). */
	bool RestoreDurability(int32 Index);

	/** R1: how fast food spoils in this container (1 normal, 0.5 in the cool box). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Inventory")
	float SpoilMultiplier = 1.f;

	/** R1, pure: age every food stack by Seconds; spoiled stacks turn into SpoiledItem. Returns how many stacks spoiled. */
	static int32 AgeSlots(TArray<FSHItemStack>& InSlots, float Seconds, TFunctionRef<float(FName)> SpoilSecondsOf, FName SpoiledItem);

	/** Removes Count from one slot; returns how many were removed. */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Inventory")
	int32 RemoveFromSlot(int32 Index, int32 Count);

	/** Server: replace everything (loading a save). */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Inventory")
	void SetSlots(const TArray<FSHItemStack>& NewSlots);

	// ---- player requests (owning client; run on the server)

	/** Drag and drop: move, merge into the same item, or swap. */
	UFUNCTION(BlueprintCallable, Server, Reliable, Category = "Inventory")
	void ServerMoveSlot(int32 From, int32 To);

	/** Eat / drink / use the item in hand (one piece). Empty containers come back (cup, shell). */
	UFUNCTION(BlueprintCallable, Server, Reliable, Category = "Inventory")
	void ServerUseSelected();

	/** Throw Count items of a slot in front of the owner (Count <= 0: the whole stack). */
	UFUNCTION(BlueprintCallable, Server, Reliable, Category = "Inventory")
	void ServerDropSlot(int32 Index, int32 Count);

	/** Server: spawn a pickup in front of the owner (also used when the inventory is full). */
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly, Category = "Inventory")
	ASHPickupActor* SpawnPickup(FName Item, int32 Count, float Freshness = 1.f, float Durability = 1.f);

	/** Split half of a stack into the first empty slot. */
	UFUNCTION(BlueprintCallable, Server, Reliable, Category = "Inventory")
	void ServerSplitSlot(int32 Index);

	/** Select a hotbar slot (0..HotbarSize-1). Applied locally at once, then confirmed by the server. */
	UFUNCTION(BlueprintCallable, Category = "Inventory")
	void SelectHotbarSlot(int32 Index);

	/** Mouse wheel: +1 next, -1 previous, wraps around. */
	UFUNCTION(BlueprintCallable, Category = "Inventory")
	void CycleHotbar(int32 Direction);

	// ---- pure slot logic (unit-tested)

	/** Fills existing stacks of Item first, then empty slots. Returns the leftover. */
	static int32 AddToSlots(TArray<FSHItemStack>& InSlots, FName Item, int32 Count, FSHMaxStackFn MaxStack, float InFreshness = 1.f, float InDurability = 1.f);

	/** Removes up to Count of Item, last slots first. Returns how many were removed. */
	static int32 RemoveFromSlots(TArray<FSHItemStack>& InSlots, FName Item, int32 Count);

	static int32 CountInSlots(const TArray<FSHItemStack>& InSlots, FName Item);

	/** Move/merge/swap From onto To. Returns false if nothing changed. */
	static bool MoveInSlots(TArray<FSHItemStack>& InSlots, int32 From, int32 To, FSHMaxStackFn MaxStack);

	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

protected:
	virtual void BeginPlay() override;

	UFUNCTION(Server, Reliable)
	void ServerSelectSlot(int32 Index);

	UFUNCTION(Client, Reliable)
	void ClientItemUsed(FName Item);

	void ApplySelectedSlot(int32 Index);
	void Changed();
	void UpdateHeldItem();
	void AgeFood();
	FTimerHandle SpoilTimer;

	UFUNCTION()
	void OnRep_Slots();

	UFUNCTION()
	void OnRep_SelectedSlot();

	UFUNCTION()
	void OnRep_HeldItem();

	UPROPERTY(ReplicatedUsing = OnRep_Slots, VisibleInstanceOnly, Category = "Inventory")
	TArray<FSHItemStack> Slots;

	UPROPERTY(ReplicatedUsing = OnRep_SelectedSlot, VisibleInstanceOnly, Category = "Inventory")
	int32 SelectedSlot = 0;

	UPROPERTY(ReplicatedUsing = OnRep_HeldItem, VisibleInstanceOnly, Category = "Inventory")
	FName HeldItem;
};
