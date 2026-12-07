"""Objetos de transferencia entre el borde (HTTP) y los casos de uso.

Las entradas llegan como strings (lo que manda el cliente); el service las parsea a
los enums del dominio y valida. Las salidas de distribución usan strings como claves
para serializar derecho.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from uuid import UUID

from sleepmon.domain.catalog_data import DEFAULT_POT_SIZE


@dataclass(frozen=True, slots=True)
class IngredientCountDTO:
    """Un ingrediente requerido por una receta, con su cantidad."""

    ingredient: str
    count: int


@dataclass(frozen=True, slots=True)
class RecipeDTO:
    """Una receta del catálogo, lista para serializar."""

    name: str
    type: str
    ingredients: list[IngredientCountDTO]
    base_strength: int


@dataclass(frozen=True, slots=True)
class TeamMemberInput:
    """Datos crudos para crear o actualizar un miembro del equipo."""

    species: str
    level: int
    nature: str
    ingredients: list[str]
    sub_skills: list[str] = field(default_factory=list)
    ribbon: str = ""  # vacío = sin listón
    skill_level: int = 1  # nivel de la main skill (1..MAX_SKILL_LEVEL)
    versatile_skill: str = ""  # Mew's chosen skill; empty = none (Mew: Metronome)


@dataclass(frozen=True, slots=True)
class Distributions:
    """Distribuciones agregadas del equipo, listas para serializar."""

    natures: dict[str, int]
    ingredients: dict[str, int]
    sub_skills: dict[str, int]
    nature_stats: dict[str, int]


@dataclass(frozen=True, slots=True)
class SleepInput:
    """A sleep schedule as the client sends it, in minutes (PRD 0015)."""

    night_minutes: int
    nap_minutes: int | None = None


@dataclass(frozen=True, slots=True)
class ProductionInput:
    """Datos crudos para estimar la producción de un Pokémon (no se persiste)."""

    species: str
    level: int
    ingredients: list[str]
    nature: str = ""  # vacío = sin naturaleza (sin efecto)
    sub_skills: list[str] = field(default_factory=list)
    ribbon: str = ""  # vacío = sin listón
    skill_level: int = 1  # nivel de la main skill (1..MAX_SKILL_LEVEL)
    versatile_skill: str = ""  # Mew's chosen skill; empty = none (Mew: Metronome)
    # Comparison's map terms (PRD 0002), resolved exactly like Team Analysis's.
    island: str | None = None
    favorite_berries: list[str] = field(default_factory=list)
    main_favorite: str | None = None
    weekly_bonus: str | None = None
    sleep: SleepInput | None = None  # None -> the default night
    comparison_level: int | None = None  # Comparison's target level (PRD 0002); None = off


@dataclass(frozen=True, slots=True)
class SlotAmount:
    """Producción diaria de un slot de ingrediente, lista para serializar."""

    ingredient: str
    amount: float


@dataclass(frozen=True, slots=True)
class BerryYieldDTO:
    """Berries of one type obtained from teammates by Berry Burst or Lunar Blessing."""

    berry: str
    amount: float
    strength: float  # area bonus not applied


@dataclass(frozen=True, slots=True)
class MemberProduction:
    """Producción diaria resumida de un miembro de la caja, para el overview.

    Un subconjunto de ``ProductionResult``: lo que el overview necesita leer de un
    vistazo (bayas, ingredientes —total y por ingrediente—, disparos de skill). El
    cálculo es el mismo del dominio que alimenta ``/production``; acá solo se resume.
    """

    berries: float  # bayas/día
    berry_strength: float  # fuerza/día DIRECTA de las bayas (bayas × fuerza por baya del nivel)
    ingredients: list[SlotAmount]  # ingredientes/día por ayuda normal, por ingrediente
    ingredients_total: float  # suma de los ingredientes/día por ayuda normal
    skill_triggers: float  # disparos de la main skill/día
    # Ingredientes/día que aporta la main skill por ingrediente (Ingredient Draw S,
    # p. ej. Crustle). Vacío si la skill de la especie no da ingredientes específicos.
    skill_ingredients: list[SlotAmount]
    # Ingredientes/día al azar que consigue la main skill (Ingredient Magnet S, p. ej.
    # Plusle), como total sin desglosar. None si no aplica.
    skill_ingredient_total: float | None
    # Otras salidas de la main skill (una por especie según su tipo de skill; el resto
    # None). Mismas magnitudes que ProductionResult, para mostrar el aporte de la skill
    # junto a sus disparos en el overview.
    skill_energy: float | None  # Energy for Everyone S (energía a cada compañero)
    skill_cooking_ingredients: float | None  # Cooking Power-Up S (ingredientes de pote)
    skill_strength: float | None  # Charge Strength S/M (Vigor a Snorlax)
    skill_self_energy: float | None  # Charge Energy S (energía al propio)
    skill_dream_shards: float | None  # Dream Shard Magnet S (fragmentos de sueño)
    skill_tasty_chance: float | None  # Tasty Chance S (+% de plato riquísimo)
    skill_extra_helpful: float | None  # helps granted to each target per day
    skill_random_energy: float | None  # Energizing Cheer S (energía a un compañero al azar)
    skill_berry_amount: float | None = None  # Berry Burst / Lunar Blessing: own (in ``berries``)
    skill_berries_per_teammate: float | None = None  # same skills: per teammate per day
    skill_help_targets: int | None = None  # members each grant reaches (5: whole team)
    helps_per_day: float = 0.0
    level_up: LevelUpProjection | None = None
    # The main ingredient with every slot unlocked (level 60): what Comparison matches on.
    main_ingredient_at_60: str | None = None


@dataclass(frozen=True, slots=True)
class LevelUpProjection:
    """The Box entry's next level-up (PRD 0021): target, cost and production there."""

    target_level: int
    candies: int
    dream_shards: int
    at_target: MemberProduction  # same Pokémon with the level raised; its level_up is None


@dataclass(frozen=True, slots=True)
class SleepSessionDTO:
    """One sleep's length, overflow and skill chances (PRD 0015)."""

    kind: str
    hours: float
    overflow_hours: float
    skill_chances: list[float]


@dataclass(frozen=True, slots=True)
class CoverageOddsDTO:
    day: float
    week: float
    week_one_miss: float


@dataclass(frozen=True, slots=True)
class MealCoverageDTO:
    """Chance of covering every meal (PRD 0024)."""

    one_proc: CoverageOddsDTO
    two_procs: CoverageOddsDTO | None


@dataclass(frozen=True, slots=True)
class ComparisonRaise:
    """A card raised by Comparison's level: the stretch and what it costs."""

    from_level: int
    to_level: int
    candies: int
    dream_shards: int


@dataclass(frozen=True, slots=True)
class ProductionResult:
    """Producción estimada de un Pokémon en un día."""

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
    ingredients: list[SlotAmount]
    skill_triggers: float
    skill_ingredients: list[SlotAmount]
    skill_energy: float | None
    skill_ingredient_total: float | None
    skill_cooking_ingredients: float | None
    skill_strength: float | None
    skill_self_energy: float | None
    skill_dream_shards: float | None
    skill_tasty_chance: float | None
    skill_extra_helpful: float | None
    skill_random_energy: float | None
    sleep_sessions: list[SleepSessionDTO]
    inventory: int
    inventory_fill_hours: float
    # Berry Burst / Lunar Blessing: own berries (inside berry_amount/berry_strength) and
    # per-teammate count.
    skill_berry_amount: float | None = None
    skill_berry_strength: float | None = None
    skill_berries_per_teammate: float | None = None
    skill_help_targets: int | None = None  # members each grant reaches (5: whole team)
    skill_candy: float | None = None  # Present: candies per day (any Pokémon's)
    skill_berry_juice: float | None = None  # Berry Juice: juices per day
    skill_energy_drain: float | None = None  # Bad Dreams: energy off each non-Dark teammate
    # Skillful Help S: skill-only rolls per day granted to its target (None for others).
    skill_activation_rolls: float | None = None
    # Skillful Help S: expected activation bonuses per day for the team; only in a team.
    teammate_skill_activations: float | None = None
    # The main ingredient with every slot unlocked (level 60): what Comparison matches on.
    main_ingredient_at_60: str | None = None
    # Berries obtained from teammates: only for a burster inside a team, else None.
    teammate_berries: list[BerryYieldDTO] | None = None
    # Ingredients obtained from teammates (Extra Helpful): only inside a team, else None.
    teammate_ingredients: list[SlotAmount] | None = None
    # Set only when Comparison's level raised this card.
    comparison_raise: ComparisonRaise | None = None
    meal_coverage: MealCoverageDTO | None = None


@dataclass(frozen=True, slots=True)
class MealSelectionInput:
    """Una comida elegida (receta + nivel) para el planificador."""

    recipe: str
    level: int = 1


@dataclass(frozen=True, slots=True)
class SlotEntryInput:
    """A Pokémon inside a slot: its config, its time share, and a client id.

    ``id`` is opaque to the backend — it only has to be unique within the request,
    because each contribution echoes it back so the client can match them up.
    """

    id: str
    pokemon: ProductionInput
    weight: float = 1.0


@dataclass(frozen=True, slots=True)
class SlotInput:
    """Un slot del equipo: 1 Pokémon (peso 1.0) o 2 compartiéndolo (pesos suman 1.0)."""

    entries: list[SlotEntryInput]


@dataclass(frozen=True, slots=True)
class EventEffectInput:
    """One event effect as the client sends it."""

    kind: str
    value: float
    scope: str = "team"  # "team" | "type" | "specialty"
    target: str | None = None  # a Type / Specialty value when scope isn't "team"


@dataclass(frozen=True, slots=True)
class TeamProductionInput:
    """Datos crudos para computar la producción de un equipo (no se persiste)."""

    slots: list[SlotInput]
    meals: list[MealSelectionInput | None]
    favorite_berries: list[str] = field(default_factory=list)
    # The chosen map. The domain derives whether it's expert from it: the client
    # never sends an `expert` flag, so it can't ask for expert effects on a normal map.
    island: str | None = None
    # The main berry (expert mode). Must be among `favorite_berries`.
    # None = not picked yet: nobody gets the main-berry effects.
    main_favorite: str | None = None
    weekly_bonus: str | None = None
    island_bonus: float = 0.0
    good_camp_ticket: bool = False
    # The pot step (Player progress, overridable in the session).
    pot_size: int = DEFAULT_POT_SIZE
    event_effects: list[EventEffectInput] = field(default_factory=list)
    sleep: SleepInput | None = None


@dataclass(frozen=True, slots=True)
class IngredientBalanceDTO:
    ingredient: str
    required: float
    produced: float
    balance: float


@dataclass(frozen=True, slots=True)
class SlotIngredientStatusDTO:
    ingredient: str
    required: int
    available: float


@dataclass(frozen=True, slots=True)
class MealFeasibilityDTO:
    recipe_name: str
    met: bool
    level: int
    strength: float  # with dish factor and area bonus
    strength_base: float  # with dish factor, before the area bonus
    fits_pot: bool
    ingredients: list[SlotIngredientStatusDTO]


@dataclass(frozen=True, slots=True)
class SkillEffectAggDTO:
    """Agregado de un tipo de efecto de main skill para todo el equipo."""

    kind: str
    total: float
    triggers: float


@dataclass(frozen=True, slots=True)
class MemberContributionDTO:
    id: str
    species: str
    strength: float
    strength_base: float
    berry_amount: float
    ingredients_total: float
    skill_triggers: float
    production: ProductionResult


@dataclass(frozen=True, slots=True)
class PotDTO:
    per_meal: int
    skill_per_meal: int
    daily: float
    base_daily: int
    skill_daily: float
    bonus_daily: float
    used_by_recipes: int
    filler_room: float


@dataclass(frozen=True, slots=True)
class FillerDTO:
    ingredient: str | None  # None = random ingredients from skills
    strength: float
    available: float
    used: float
    contributed: float


@dataclass(frozen=True, slots=True)
class KitchenDTO:
    pot: PotDTO
    fillers: list[FillerDTO]
    recipe_strength: float
    recipe_strength_base: float
    filler_strength: float
    filler_strength_base: float
    extra_tasty_bonus: float
    total: float
    total_base: float


@dataclass(frozen=True, slots=True)
class BerrySourceDTO:
    kind: str  # "helps" | "skill"
    member_id: str | None
    species: str | None
    amount: float
    strength_base: float


@dataclass(frozen=True, slots=True)
class TeamBerryRowDTO:
    berry: str
    amount: float
    strength: float
    strength_base: float
    sources: list[BerrySourceDTO]


@dataclass(frozen=True, slots=True)
class TeamProductionResult:
    """Producción diaria agregada de un equipo: bayas/skills + cocina + gran total."""

    member_count: int
    # Bayas y skills (con bonus de isla)
    total_strength: float
    total_berry_amount: float
    total_berry_strength: float
    total_skill_strength: float
    # Bayas y skills (sin bonus de isla)
    total_strength_base: float
    total_berry_strength_base: float
    total_skill_strength_base: float
    island_bonus: float
    ingredients: list[SlotAmount]  # agregados por tipo (reusa SlotAmount: ingredient+amount)
    total_ingredients: float
    skill_triggers: float
    skill_energy: float | None
    skill_self_energy: float | None
    skill_dream_shards: float | None
    skill_tasty_chance: float | None
    skill_random_energy: float | None
    skill_cooking_ingredients: float | None
    skill_ingredient_total: float | None
    # Extra Tasty del equipo: chance promedio (0..1) y multiplicador esperado por plato.
    extra_tasty_rate: float
    extra_tasty_multiplier: float
    skill_effects: list[SkillEffectAggDTO]
    members: list[MemberContributionDTO]
    # Cocina
    kitchen: KitchenDTO
    cooking_ingredients: list[IngredientBalanceDTO]
    cooking_surplus: list[IngredientBalanceDTO]
    cooking_meals: list[MealFeasibilityDTO]
    # Gran total
    grand_total_strength: float
    grand_total_strength_base: float
    # Team berries grouped by type, with helps / Berry Burst sources.
    berries: list[TeamBerryRowDTO] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ProgressPatchInput:
    """Cambio parcial del progreso, tal como llega del cliente (claves string).

    Un campo en ``None`` no se toca. Dentro de un mapping, el valor por defecto
    borra la clave: nivel 1, bonus 0, favorita ``None``.
    """

    pot_size: int | None = None
    recipe_levels: Mapping[str, int] | None = None
    favorite_recipes: Mapping[str, str | None] | None = None
    area_bonuses: Mapping[str, int] | None = None
    sleep: SleepInput | None = None
    min_target_level: int | None = None  # 0 clears


@dataclass(frozen=True, slots=True)
class SavedSlotInput:
    """One slot of a saved team as the client sends it.

    ``share`` is the first member's time share; it is ignored for a single member.
    """

    members: Sequence[UUID]
    share: float = 1.0


@dataclass(frozen=True, slots=True)
class SavedTeamInput:
    """A whole saved team as the client sends it (enum values as raw strings)."""

    name: str
    slots: Sequence[SavedSlotInput]
    weekly_bonus: str
    meals: Sequence[str | None]
    island: str | None = None
    favorite_berries: Sequence[str] = ()
    main_favorite: str | None = None
    dish_type: str | None = None


@dataclass(frozen=True, slots=True)
class ComparisonShareInput:
    """A comparison to share, as the client sends it (enum values as raw strings).

    ``favorites`` are the positional slots, ``""`` for an open one. ``sleep`` is the
    sharer's schedule (None = the default night). ``verification_token`` is the human
    check's token, needed only when sharing signed out.
    """

    members: Sequence[TeamMemberInput]
    image_media_type: str
    image_data: bytes = field(repr=False)
    sleep: SleepInput | None = None
    island: str | None = None
    favorites: Sequence[str] = ()
    weekly_bonus: str = "berry_strength"
    language: str = "es"
    verification_token: str | None = None
