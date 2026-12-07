"""Schemas de entrada/salida HTTP (msgspec). Desacoplan el JSON del dominio."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

import msgspec

from sleepmon.domain.catalog_data import DEFAULT_POT_SIZE


class MemberIn(msgspec.Struct, forbid_unknown_fields=True):
    """Payload para crear o actualizar un miembro."""

    species: str
    level: int
    ingredients: list[str]
    nature: str = ""  # vacío = sin naturaleza
    sub_skills: list[str] = []
    ribbon: str = ""  # vacío = sin listón
    skill_level: int = 1  # nivel de la main skill
    versatile_skill: str | None = None  # Mew's chosen skill; None/empty = none


class BerryYieldOut(msgspec.Struct):
    berry: str
    amount: float
    strength: float


class BerrySourceOut(msgspec.Struct):
    kind: str
    member_id: str | None
    species: str | None
    amount: float
    strength_base: float


class TeamBerryRowOut(msgspec.Struct):
    berry: str
    amount: float
    strength: float
    strength_base: float
    sources: list[BerrySourceOut]


class MemberProductionOut(msgspec.Struct):
    """Producción diaria resumida de un miembro (overview de la Caja)."""

    berries: float
    berry_strength: float  # fuerza/día DIRECTA de las bayas
    ingredients: list[SlotProductionOut]
    ingredients_total: float
    skill_triggers: float
    # Ingredientes por la main skill: específicos (Ingredient Draw) y/o total al
    # azar (Ingredient Magnet). Vacío/None si la skill no produce ingredientes.
    skill_ingredients: list[SlotProductionOut]
    skill_ingredient_total: float | None
    # Otras salidas de la main skill (una por especie; el resto None).
    skill_energy: float | None
    skill_cooking_ingredients: float | None
    skill_strength: float | None
    skill_self_energy: float | None
    skill_dream_shards: float | None
    skill_tasty_chance: float | None
    skill_extra_helpful: float | None
    skill_random_energy: float | None
    skill_berry_amount: float | None = None
    skill_berries_per_teammate: float | None = None
    skill_help_targets: int | None = None
    helps_per_day: float = 0.0
    level_up: LevelUpOut | None = None
    main_ingredient_at_60: str | None = None


class LevelUpOut(msgspec.Struct):
    """A Box entry's next level-up: target, cost and production at the target level."""

    target_level: int
    candies: int
    dream_shards: int
    at_target: MemberProductionOut


class MemberOut(msgspec.Struct):
    id: str
    species: str
    level: int
    nature: str
    ingredients: list[str]
    sub_skills: list[str]
    ribbon: str
    skill_level: int
    versatile_skill: str | None
    # Producción del overview. Presente en el listado (/team); None en respuestas
    # de un solo miembro (alta/edición/detalle), donde no hace falta.
    production: MemberProductionOut | None = None


class NatureOut(msgspec.Struct):
    name: str
    neutral: bool
    increased: str | None = None
    decreased: str | None = None


class SubSkillOut(msgspec.Struct):
    name: str
    tier: str


class SpeciesOut(msgspec.Struct):
    name: str
    dex: int
    specialty: str
    berry: str
    type: str
    sleep_type: str
    main_skill: str
    ingredient_slots: list[list[str]]
    ingredient_amounts: list[list[int]]
    base_inventory: int
    evolutions: list[str]
    previous_stage: str | None


class RatingOut(msgspec.Struct):
    tier: str
    level: int
    required_strength: int


class ExpertSpeedOut(msgspec.Struct):
    """An expert map's help-interval factors: main berry, and no favorite berry."""

    main: float
    penalty: float


class IslandOut(msgspec.Struct):
    name: str
    favorite_berries: list[str]
    user_picks: bool
    expert: bool
    ratings: list[RatingOut]
    expert_speed: ExpertSpeedOut | None


class CatalogOut(msgspec.Struct):
    natures: list[NatureOut]
    sub_skills: list[SubSkillOut]
    ingredients: list[str]
    species: list[SpeciesOut]
    recipe_level_bonus: list[float]
    pot_ladder: list[int]
    ingredient_strengths: dict[str, int]
    islands: list[IslandOut]
    # Skills a Mew can carry (Versatile), in the game's order.
    versatile_skills: list[str]


class DistributionsOut(msgspec.Struct):
    natures: dict[str, int]
    ingredients: dict[str, int]
    sub_skills: dict[str, int]
    nature_stats: dict[str, int]


class SleepIn(msgspec.Struct, forbid_unknown_fields=True):
    night_minutes: int
    nap_minutes: int | None = None


class ProductionIn(msgspec.Struct, forbid_unknown_fields=True):
    """Payload para estimar producción: especie, nivel, ingredientes, naturaleza y sub skills."""

    species: str
    level: int
    ingredients: list[str]
    nature: str = ""  # vacío = sin naturaleza
    sub_skills: list[str] = msgspec.field(default_factory=list)
    ribbon: str = ""  # vacío = sin listón
    skill_level: int = 1  # nivel de la main skill
    versatile_skill: str | None = None  # Mew's chosen skill; None/empty = none
    island: str | None = None
    favorite_berries: list[str] = msgspec.field(default_factory=list)
    main_favorite: str | None = None
    weekly_bonus: str | None = None
    sleep: SleepIn | None = None
    comparison_level: int | None = None  # 10/25/30/50/60/70; None = off


class SlotProductionOut(msgspec.Struct):
    ingredient: str
    amount: float


class SleepSessionOut(msgspec.Struct):
    kind: str  # "night" | "nap"
    hours: float
    overflow_hours: float
    skill_chances: list[float]


class CoverageOddsOut(msgspec.Struct):
    day: float
    week: float
    week_one_miss: float


class MealCoverageOut(msgspec.Struct):
    one_proc: CoverageOddsOut
    two_procs: CoverageOddsOut | None


class ComparisonRaiseOut(msgspec.Struct):
    from_level: int
    to_level: int
    candies: int
    dream_shards: int


class ProductionOut(msgspec.Struct):
    helps_per_day: float
    seconds_per_help: int
    berry: str
    berry_amount: float
    berry_strength: float  # fuerza/día DIRECTA de las bayas
    berry_percentage: float
    ingredient_percentage: float
    skill_percentage: float
    effective_skill_percentage: float
    effective_skill_level: int
    skill_level_bonus: int
    ingredients: list[SlotProductionOut]
    skill_triggers: float
    skill_ingredients: list[SlotProductionOut]
    skill_energy: float | None
    skill_ingredient_total: float | None
    skill_cooking_ingredients: float | None
    skill_strength: float | None
    skill_self_energy: float | None
    skill_dream_shards: float | None
    skill_tasty_chance: float | None
    skill_extra_helpful: float | None
    skill_random_energy: float | None
    sleep_sessions: list[SleepSessionOut]
    inventory: int
    inventory_fill_hours: float
    skill_berry_amount: float | None = None
    skill_berry_strength: float | None = None
    skill_berries_per_teammate: float | None = None
    skill_help_targets: int | None = None
    skill_candy: float | None = None
    skill_berry_juice: float | None = None
    skill_energy_drain: float | None = None
    skill_activation_rolls: float | None = None  # Skillful Help S: skill-only rolls/day
    teammate_skill_activations: float | None = None  # its activation bonuses/day (team)
    main_ingredient_at_60: str | None = None
    meal_coverage: MealCoverageOut | None = None
    teammate_berries: list[BerryYieldOut] | None = None
    teammate_ingredients: list[SlotProductionOut] | None = None
    comparison_raise: ComparisonRaiseOut | None = None


class IngredientCountOut(msgspec.Struct):
    ingredient: str
    count: int


class RecipeOut(msgspec.Struct):
    name: str
    type: str
    ingredients: list[IngredientCountOut]
    base_strength: int


class ErrorOut(msgspec.Struct):
    detail: str


class SleepOut(msgspec.Struct):
    night_minutes: int
    nap_minutes: int | None


class ProgressOut(msgspec.Struct):
    """The user's full progress. GET and PATCH both return this."""

    pot_size: int
    recipe_levels: dict[str, int]
    favorite_recipes: dict[str, str]
    area_bonuses: dict[str, int]
    sleep: SleepOut
    min_target_level: int | None = None


class ProgressPatchIn(msgspec.Struct, forbid_unknown_fields=True):
    """A partial change: an absent (``None``) field is left untouched.

    Inside a mapping, the default value clears the key: level 1, bonus 0,
    favorite ``null``.
    """

    pot_size: int | None = None
    recipe_levels: dict[str, int] | None = None
    favorite_recipes: dict[str, str | None] | None = None
    area_bonuses: dict[str, int] | None = None
    sleep: SleepIn | None = None
    min_target_level: int | None = None  # 0 clears


class GoogleLoginIn(msgspec.Struct, forbid_unknown_fields=True):
    credential: str


class UserOut(msgspec.Struct):
    id: str
    email: str
    display_name: str
    avatar_url: str | None


class AuthOut(msgspec.Struct):
    access_token: str
    user: UserOut


class MealIn(msgspec.Struct, forbid_unknown_fields=True):
    recipe: str
    level: int = 1


class SlotEntryIn(msgspec.Struct, forbid_unknown_fields=True):
    id: str
    pokemon: ProductionIn
    weight: float = 1.0


class SlotIn(msgspec.Struct, forbid_unknown_fields=True):
    entries: list[SlotEntryIn]


class EventEffectIn(msgspec.Struct, forbid_unknown_fields=True):
    kind: str
    value: float
    scope: str = "team"
    target: str | None = None


class TeamProductionIn(msgspec.Struct, forbid_unknown_fields=True):
    slots: list[SlotIn]
    meals: list[MealIn | None] = msgspec.field(default_factory=list)
    favorite_berries: list[str] = msgspec.field(default_factory=list)
    island: str | None = None
    main_favorite: str | None = None
    weekly_bonus: str | None = None
    island_bonus: float = 0.0
    good_camp_ticket: bool = False
    pot_size: int = DEFAULT_POT_SIZE
    event_effects: list[EventEffectIn] = msgspec.field(default_factory=list)
    sleep: SleepIn | None = None


class IngredientBalanceOut(msgspec.Struct):
    ingredient: str
    required: float
    produced: float
    balance: float


class SlotIngredientStatusOut(msgspec.Struct, frozen=True):
    ingredient: str
    required: int
    available: float


class MealFeasibilityOut(msgspec.Struct):
    recipe_name: str
    met: bool
    level: int
    strength: float
    strength_base: float
    fits_pot: bool
    ingredients: list[SlotIngredientStatusOut]


class PotOut(msgspec.Struct):
    per_meal: int
    skill_per_meal: int
    daily: float
    base_daily: int
    skill_daily: float
    bonus_daily: float
    used_by_recipes: int
    filler_room: float


class FillerOut(msgspec.Struct):
    ingredient: str | None
    strength: float
    available: float
    used: float
    contributed: float


class KitchenOut(msgspec.Struct):
    pot: PotOut
    fillers: list[FillerOut]
    recipe_strength: float
    recipe_strength_base: float
    filler_strength: float
    filler_strength_base: float
    extra_tasty_bonus: float
    total: float
    total_base: float


class SkillEffectAggOut(msgspec.Struct):
    kind: str
    total: float
    triggers: float


class MemberContributionOut(msgspec.Struct):
    id: str
    species: str
    strength: float
    strength_base: float
    berry_amount: float
    ingredients_total: float
    skill_triggers: float
    production: ProductionOut


class TeamProductionOut(msgspec.Struct):
    member_count: int
    total_strength: float
    total_berry_amount: float
    total_berry_strength: float
    total_skill_strength: float
    total_strength_base: float
    total_berry_strength_base: float
    total_skill_strength_base: float
    island_bonus: float
    ingredients: list[SlotProductionOut]
    total_ingredients: float
    skill_triggers: float
    skill_energy: float | None
    skill_self_energy: float | None
    skill_dream_shards: float | None
    skill_tasty_chance: float | None
    skill_random_energy: float | None
    skill_cooking_ingredients: float | None
    skill_ingredient_total: float | None
    extra_tasty_rate: float
    extra_tasty_multiplier: float
    skill_effects: list[SkillEffectAggOut]
    members: list[MemberContributionOut]
    kitchen: KitchenOut
    cooking_ingredients: list[IngredientBalanceOut]
    cooking_surplus: list[IngredientBalanceOut]
    cooking_meals: list[MealFeasibilityOut]
    grand_total_strength: float
    grand_total_strength_base: float
    berries: list[TeamBerryRowOut] = []


class SavedSlotIn(msgspec.Struct, forbid_unknown_fields=True):
    """A slot of a saved team: 1..2 Box entry ids; ``share`` is the first one's."""

    members: list[UUID]
    share: float


class SavedTeamIn(msgspec.Struct, forbid_unknown_fields=True):
    """A whole saved team, for POST (new) and PUT (replace)."""

    name: str
    slots: list[SavedSlotIn]
    weekly_bonus: str
    meals: list[str | None]
    island: str | None = None
    favorite_berries: list[str] = msgspec.field(default_factory=list)
    main_favorite: str | None = None
    dish_type: str | None = None


class SavedTeamRenameIn(msgspec.Struct, forbid_unknown_fields=True):
    name: str


class SavedSlotOut(msgspec.Struct):
    members: list[str]
    share: float


class SavedTeamOut(msgspec.Struct):
    id: str
    name: str
    slots: list[SavedSlotOut]
    island: str | None
    favorite_berries: list[str]
    main_favorite: str | None
    weekly_bonus: str
    dish_type: str | None
    meals: list[str | None]
    saved_at: datetime


class ScreenshotIn(msgspec.Struct, forbid_unknown_fields=True):
    media_type: str
    data: str  # base64


class ScreenshotImportIn(msgspec.Struct, forbid_unknown_fields=True):
    images: list[ScreenshotIn]


class ScreenshotImportOut(msgspec.Struct):
    species: str | None
    level: int | None
    nature: str | None
    ingredients: list[str | None]
    sub_skills: list[str]
    skill_level: int | None
    ribbon: str | None
    versatile_skill: str | None
    unread: list[str]


class ImportLimitOut(msgspec.Struct):
    detail: str
    resets_at: str


class ComparisonShareIn(msgspec.Struct, forbid_unknown_fields=True):
    """A comparison to share: its cards, its map terms and the rendered image."""

    members: list[MemberIn]
    image: ScreenshotIn
    island: str | None = None
    # Positional favorite slots, "" for an open one.
    favorites: list[str] = msgspec.field(default_factory=list)
    weekly_bonus: str = "berry_strength"
    language: str = "es"
    sleep: SleepIn | None = None
    verification_token: str | None = None


class SharedSleepOut(msgspec.Struct):
    night_minutes: int
    nap_minutes: int | None


class SharedMemberOut(msgspec.Struct):
    species: str
    level: int
    nature: str
    ingredients: list[str]
    sub_skills: list[str]
    ribbon: str
    skill_level: int
    versatile_skill: str | None


class ComparisonShareOut(msgspec.Struct):
    id: str
    # The link to share: its page carries the image for link previews.
    url: str
    members: list[SharedMemberOut]
    island: str | None
    favorites: list[str]
    weekly_bonus: str
    sleep: SharedSleepOut
