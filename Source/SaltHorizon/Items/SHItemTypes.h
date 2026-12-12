// Salt Horizon — item, recipe and building data rows.
// The rows are imported from Data/*.json into DataTables (Content/SaltHorizon/Data/).
// Generator: tools/data/godot_items_to_ue.py. Keep field names in sync with that script.

#pragma once

#include "CoreMinimal.h"
#include "Engine/DataTable.h"
#include "SHItemTypes.generated.h"

UENUM(BlueprintType)
enum class ESHItemKind : uint8
{
	Resource,
	Food,
	Drink,
	Tool,
	Heal,
	Gear,
	Trophy,
	Boat,
	Container,
	Map
};

UENUM(BlueprintType)
enum class ESHBuildSlot : uint8
{
	/** Occupies a whole grid cell (foundations, floors, hulls). */
	Floor,
	/** Sits on a cell edge (walls, railings, windows). */
	Edge,
	/** Free object placed on a cell (stations, furniture). */
	Object
};

/** One item type. Row name = item id (e.g. "coconut"). */
USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHItemRow : public FTableRowBase
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Item")
	FText DisplayName;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Item", meta = (MultiLine = true))
	FText Description;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Item")
	ESHItemKind Kind = ESHItemKind::Resource;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Item", meta = (ClampMin = "1"))
	int32 MaxStack = 1;

	/** Effects when eaten / drunk / used (added to the survival stats, can be negative). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Consumable")
	float Food = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Consumable")
	float Water = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Consumable")
	float Health = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Consumable")
	float Energy = 0.f;

	/** 0..1 chance to get poisoned when consumed. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Consumable", meta = (ClampMin = "0", ClampMax = "1"))
	float PoisonChance = 0.f;

	/** Status effects this item cures (e.g. "poison", "fracture", "bleeding"). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Consumable")
	TArray<FName> Cures;

	/** Item given back after use (e.g. a drink returns "cup"). None = nothing. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Consumable")
	FName ReturnsItem;

	/** Seconds until a fresh item spoils. 0 = never spoils. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Consumable", meta = (ClampMin = "0"))
	float SpoilSeconds = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Tool")
	float Damage = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Tool")
	float ReachCm = 0.f;

	/** R1: hits/uses before the tool breaks (it is then repaired, not lost). 0 = never wears. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Tool", meta = (ClampMin = "0"))
	int32 Uses = 0;

	/** Tree-chopping speed multiplier (axes). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Tool")
	float ChopMultiplier = 1.f;

	/** Asset name: mesh /Game/SaltHorizon/Items/<ModelName>/SM_<ModelName>, icon T_Icon_<RowName>. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Visual")
	FName ModelName;

	/** Fallback tint when there is no icon yet. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Visual")
	FLinearColor IconTint = FLinearColor::White;
};

/** One crafting recipe. Row name is unique (output id, "_2", "_3"... for alternatives). */
USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHRecipeRow : public FTableRowBase
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Recipe")
	FName Output;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Recipe", meta = (ClampMin = "1"))
	int32 OutputCount = 1;

	/** Ingredient item id -> amount. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Recipe")
	TMap<FName, int32> Cost;

	/** Tool that must be in the inventory (not consumed). None = no tool. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Recipe")
	FName RequiredTool;

	/** Station to craft at ("campfire", "smelter", "clay_pot"). None = by hand. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Recipe")
	FName Station;

	/** Seconds per output batch. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Recipe", meta = (ClampMin = "0"))
	float CraftTimeSeconds = 1.25f;

	/** Research id that unlocks the recipe. None = known from the start. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Recipe")
	FName Research;

	/** Crafting menu tab: Materials, Tools, Cooking, Survival, Diving, Metal, Transport. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Recipe")
	FName Category;

	/** Extra item returned when crafting (e.g. the cup after boiling). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Recipe")
	FName ReturnsItem;
};

/** One buildable piece (raft, base, station, furniture). Row name = piece id. */
USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHBuildPieceRow : public FTableRowBase
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	FText DisplayName;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	ESHBuildSlot Slot = ESHBuildSlot::Floor;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	TMap<FName, int32> Cost;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	float MaxHealth = 100.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	FName Research;

	/** Collision box size in cm (the build grid cell is 200 cm). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	FVector SizeCm = FVector::ZeroVector;

	/** Vertical offset of the box centre from the cell floor, cm. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	float OffsetZCm = 0.f;

	/** hull, raft_only, door, window, stairs, stern, bow, boat, free, no_collide. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	TArray<FName> Flags;

	/** Position in the build menu (lower first). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Build")
	int32 MenuOrder = 999;
};

/** One research topic at the research table. Row name = research id. */
USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHResearchRow : public FTableRowBase
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Research")
	FText DisplayName;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Research", meta = (MultiLine = true))
	FText Description;

	/** Items that must be studied to unlock the topic. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Research")
	TArray<FName> NeedsItems;
};

USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHLootEntry
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Loot")
	FName Item;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Loot")
	int32 Min = 0;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Loot")
	int32 Max = 1;
};

/** Floating debris type caught with the hook. Row name = debris id. */
USTRUCT(BlueprintType)
struct SALTHORIZON_API FSHDebrisRow : public FTableRowBase
{
	GENERATED_BODY()

	/** Relative spawn weight. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	int32 Weight = 1;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	FName ModelName;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Debris")
	TArray<FSHLootEntry> Loot;
};
