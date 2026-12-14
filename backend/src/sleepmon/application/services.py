"""Casos de uso del equipo (puerto primario + implementación).

El service depende solo de los puertos ``TeamRepository`` y ``SpeciesCatalog`` (DIP).
Acá vive la validación que cruza el input con el catálogo: que la especie exista,
que naturaleza/sub skills/ingredientes pertenezcan a los conjuntos cerrados, y que
cada ingrediente sea válido para la especie en su slot.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from sleepmon.application.dto import (
    BerrySourceDTO,
    BerryYieldDTO,
    ComparisonRaise,
    CoverageOddsDTO,
    Distributions,
    EventEffectInput,
    FillerDTO,
    IngredientBalanceDTO,
    IngredientCountDTO,
    KitchenDTO,
    LevelUpProjection,
    MealCoverageDTO,
    MealFeasibilityDTO,
    MemberContributionDTO,
    MemberProduction,
    PotDTO,
    ProductionInput,
    ProductionResult,
    RecipeDTO,
    SkillEffectAggDTO,
    SleepSessionDTO,
    SlotAmount,
    SlotEntryInput,
    SlotIngredientStatusDTO,
    TeamBerryRowDTO,
    TeamMemberInput,
    TeamProductionInput,
    TeamProductionResult,
)
from sleepmon.application.parsing import parse_enum, parse_sleep
from sleepmon.domain import analytics
from sleepmon.domain.analytics import team_production
from sleepmon.domain.berry_burst import BurstMember, team_context_for, teammate_berries
from sleepmon.domain.catalog_data import (
    ALL_INGREDIENTS_LEVEL,
    GOOD_CAMP_TICKET_POT_FACTOR,
    ISLAND_EXPERT,
    MAX_AREA_BONUS_PCT,
    MAX_FAVORITE_BERRIES,
    MAX_RECIPE_LEVEL,
)
from sleepmon.domain.cooking import MealSelection, cooking_day, plan_cooking
from sleepmon.domain.entities import (
    TeamMember,
    validate_ingredient_count,
    validate_level,
    validate_skill_level,
    validate_sub_skills,
)
from sleepmon.domain.errors import SpeciesNotFoundError, TeamMemberNotFoundError, ValidationError
from sleepmon.domain.event_bonus import (
    ADDITIVE_RANGES,
    FACTOR_MAX,
    FACTOR_MIN,
    FACTOR_STEP,
    TEAM_WIDE_KINDS,
    EventBonus,
    EventEffect,
    EventEffectKind,
    EventScope,
    value_allowed,
)
from sleepmon.domain.leveling import comparison_raise, exp_modifier, level_up_cost, target_level
from sleepmon.domain.map_bonuses import MapBonuses
from sleepmon.domain.meal_coverage import CoverageOdds, MealCoverage
from sleepmon.domain.ports import (
    PlayerProgressRepository,
    RecipeCatalog,
    SavedTeamRepository,
    SpeciesCatalog,
    TeamRepository,
)
from sleepmon.domain.pot import pot_capacity
from sleepmon.domain.production import (
    BerryYield,
    DailyProduction,
    SlotProduction,
    active_sub_skills,
    daily_production,
    main_ingredient,
    scale_daily,
)
from sleepmon.domain.progress import validate_pot_size
from sleepmon.domain.saved_team import contains, without_member
from sleepmon.domain.sleep import SleepSchedule
from sleepmon.domain.species import Species
from sleepmon.domain.team_helps import (
    HelpedYields,
    activation_bonus_triggers,
    extra_help_yields,
)
from sleepmon.domain.value_objects import (
    Berry,
    Ingredient,
    Island,
    Nature,
    Ribbon,
    Specialty,
    SubSkill,
    Type,
    WeeklyBonus,
)
from sleepmon.domain.versatile import VERSATILE, resolve_versatile


def _with_granted_helps(daily: DailyProduction, helped: HelpedYields) -> DailyProduction:
    """Adds what a member's granted helps bring to its own production."""
    berries: dict[Berry, tuple[float, float]] = {}
    for y in (*daily.teammate_berries, *helped.teammate_berries):
        prev_amount, prev_strength = berries.get(y.berry, (0.0, 0.0))
        berries[y.berry] = (prev_amount + y.amount, prev_strength + y.strength)
    ingredients: dict[Ingredient, float] = {}
    for slot in (*daily.skill_ingredients, *helped.own_ingredients):
        ingredients[slot.ingredient] = ingredients.get(slot.ingredient, 0.0) + slot.amount
    yields = (BerryYield(b, a, st) for b, (a, st) in berries.items())
    return replace(
        daily,
        berry_amount=daily.berry_amount + helped.own_berries,
        berry_strength=daily.berry_strength + helped.own_berry_strength,
        skill_berry_amount=(daily.skill_berry_amount or 0.0) + helped.own_berries,
        skill_berry_strength=(daily.skill_berry_strength or 0.0) + helped.own_berry_strength,
        teammate_berries=tuple(sorted(yields, key=lambda y: y.strength, reverse=True)),
        skill_ingredients=tuple(SlotProduction(i, a) for i, a in ingredients.items()),
        teammate_ingredients=helped.teammate_ingredients,
    )


def _coverage_odds_dto(odds: CoverageOdds) -> CoverageOddsDTO:
    return CoverageOddsDTO(odds.day, odds.week, odds.week_one_miss)


def _meal_coverage_dto(cov: MealCoverage | None) -> MealCoverageDTO | None:
    if cov is None:
        return None
    two = cov.two_procs
    return MealCoverageDTO(
        one_proc=_coverage_odds_dto(cov.one_proc),
        two_procs=None if two is None else _coverage_odds_dto(two),
    )


def _production_result(daily: DailyProduction, *, in_team: bool = False) -> ProductionResult:
    """Convierte un ``DailyProduction`` del dominio a ``ProductionResult`` (DTO).

    Función compartida entre ``compute_production`` y ``compute_team_production``
    para que ambas produzcan exactamente la misma forma, sin duplicar el mapping.
    """
    return ProductionResult(
        helps_per_day=daily.helps_per_day,
        seconds_per_help=daily.seconds_per_help,
        berry=daily.berry.value,
        berry_amount=daily.berry_amount,
        berry_strength=daily.berry_strength,
        berry_percentage=daily.berry_percentage,
        ingredient_percentage=daily.ingredient_percentage,
        skill_percentage=daily.skill_percentage,
        effective_skill_percentage=daily.effective_skill_percentage,
        effective_skill_level=daily.effective_skill_level,
        skill_level_bonus=daily.skill_level_bonus,
        ingredients=[
            SlotAmount(ingredient=slot.ingredient.value, amount=slot.amount)
            for slot in daily.ingredients
        ],
        skill_triggers=daily.skill_triggers,
        skill_ingredients=[
            SlotAmount(ingredient=slot.ingredient.value, amount=slot.amount)
            for slot in daily.skill_ingredients
        ],
        skill_energy=daily.skill_energy,
        skill_ingredient_total=daily.skill_ingredient_total,
        skill_cooking_ingredients=daily.skill_cooking_ingredients,
        skill_strength=daily.skill_strength,
        skill_self_energy=daily.skill_self_energy,
        skill_dream_shards=daily.skill_dream_shards,
        skill_tasty_chance=daily.skill_tasty_chance,
        skill_extra_helpful=daily.skill_extra_helpful,
        skill_random_energy=daily.skill_random_energy,
        sleep_sessions=[
            SleepSessionDTO(s.kind.value, s.hours, s.overflow_hours, list(s.skill_chances))
            for s in daily.sleep_sessions
        ],
        inventory=daily.inventory,
        inventory_fill_hours=daily.inventory_fill_hours,
        meal_coverage=_meal_coverage_dto(daily.meal_coverage),
        skill_berry_amount=daily.skill_berry_amount,
        skill_berry_strength=daily.skill_berry_strength,
        skill_berries_per_teammate=daily.skill_berries_per_teammate,
        skill_help_targets=None if daily.help_grant is None else daily.help_grant.targets,
        skill_candy=daily.skill_candy,
        skill_berry_juice=daily.skill_berry_juice,
        skill_energy_drain=daily.skill_energy_drain,
        skill_activation_rolls=daily.skill_activation_rolls,
        teammate_skill_activations=daily.teammate_skill_activations if in_team else None,
        teammate_berries=(
            [BerryYieldDTO(y.berry.value, y.amount, y.strength) for y in daily.teammate_berries]
            if in_team
            and (daily.skill_berries_per_teammate is not None or daily.help_grant is not None)
            else None
        ),
        teammate_ingredients=(
            [SlotAmount(s.ingredient.value, s.amount) for s in daily.teammate_ingredients]
            if in_team and daily.help_grant is not None
            else None
        ),
    )


def _validate_ingredients(species: Species, ingredients: tuple[Ingredient, ...]) -> None:
    """Valida que cada ingrediente sea posible para la especie en su slot."""
    slot_count = len(species.ingredient_slots)
    for slot, ingredient in enumerate(ingredients):
        if slot >= slot_count:
            raise ValidationError(f"{species.name} solo tiene {slot_count} slots de ingrediente.")
        if not species.allows_ingredient(slot, ingredient):
            allowed = ", ".join(i.value for i in species.ingredient_slots[slot])
            raise ValidationError(
                f"{ingredient.value} no es válido para {species.name} en el slot "
                f"{slot + 1}. Válidos: {allowed}."
            )


@dataclass(frozen=True, slots=True)
class _ResolvedConfig:
    """A raw config turned into domain values, already validated."""

    species: Species
    level: int
    ingredients: tuple[Ingredient, ...]
    nature: Nature | None
    sub_skills: tuple[SubSkill, ...]
    ribbon: Ribbon
    skill_level: int


def _resolve_config(catalog: SpeciesCatalog, data: ProductionInput) -> _ResolvedConfig:
    """Catalog lookup, enum parsing and the member invariants, in one place.

    Shared by ``compute_production`` and every team entry so the two cannot drift.
    """
    species = catalog.get(data.species)
    if species is None:
        raise SpeciesNotFoundError(f"Especie desconocida: {data.species!r}.")

    ingredients = tuple(parse_enum(Ingredient, i, "ingredient") for i in data.ingredients)
    nature = parse_enum(Nature, data.nature, "nature") if data.nature else None
    sub_skills = tuple(parse_enum(SubSkill, s, "sub_skill") for s in data.sub_skills)
    ribbon = parse_enum(Ribbon, data.ribbon, "ribbon")

    validate_level(data.level)
    validate_skill_level(data.skill_level)
    validate_ingredient_count(ingredients)
    validate_sub_skills(sub_skills)
    _validate_ingredients(species, ingredients)

    return _ResolvedConfig(
        species=resolve_versatile(species, data.versatile_skill),
        level=data.level,
        ingredients=ingredients,
        nature=nature,
        sub_skills=sub_skills,
        ribbon=ribbon,
        skill_level=data.skill_level,
    )


_MAX_EVENT_EFFECTS = 16
_EVENT_SCOPED_SPECIALTIES = (Specialty.BERRIES, Specialty.INGREDIENTS, Specialty.SKILLS)


def _event_scope(raw: EventEffectInput) -> EventScope:
    if raw.scope == "team":
        return EventScope()
    if raw.target is None:
        raise ValidationError("Elegí a qué tipo o especialidad aplica el efecto.")
    if raw.scope == "type":
        return EventScope(type=parse_enum(Type, raw.target, "Tipo"))
    if raw.scope == "specialty":
        specialty = parse_enum(Specialty, raw.target, "Especialidad")
        if specialty not in _EVENT_SCOPED_SPECIALTIES:
            raise ValidationError(f"Especialidad inválida para un efecto: {raw.target!r}.")
        return EventScope(specialty=specialty)
    raise ValidationError(f"Alcance inválido: {raw.scope!r}.")


def _value_error(kind: EventEffectKind) -> ValidationError:
    if kind in ADDITIVE_RANGES:
        low, high = ADDITIVE_RANGES[kind]
        return ValidationError(f"El valor de {kind.value} debe ser un entero entre {low} y {high}.")
    return ValidationError(
        f"El valor de {kind.value} debe estar entre ×{FACTOR_MIN} y ×{FACTOR_MAX}, "
        f"de a {FACTOR_STEP}."
    )


def _event_bonus(data: TeamProductionInput) -> EventBonus:
    """Translate the raw effects into the domain's value object. Validates; doesn't compute."""
    if len(data.event_effects) > _MAX_EVENT_EFFECTS:
        raise ValidationError(f"Como máximo {_MAX_EVENT_EFFECTS} efectos de evento.")
    effects: list[EventEffect] = []
    for raw in data.event_effects:
        kind = parse_enum(EventEffectKind, raw.kind, "Efecto de evento")
        if not value_allowed(kind, raw.value):
            raise _value_error(kind)
        if kind in TEAM_WIDE_KINDS and raw.scope != "team":
            raise ValidationError(f"{kind.value} aplica a todo el equipo; no lleva alcance.")
        effects.append(EventEffect(kind, raw.value, _event_scope(raw)))
    return EventBonus(tuple(effects))


def _main_ingredient_name(daily: DailyProduction) -> str | None:
    main = main_ingredient(daily)
    return main.value if main else None


def _map_bonuses(
    *,
    island: str | None,
    favorite_berries: Sequence[str],
    main_favorite: str | None,
    weekly_bonus: str | None,
) -> MapBonuses:
    """Translate the raw request into the domain's value object. Validates; doesn't compute.

    `expert` is NOT received: it's derived from the map, so a client can't ask
    for expert effects on a normal map.
    """
    if len(favorite_berries) > MAX_FAVORITE_BERRIES:
        raise ValidationError(f"Como máximo {MAX_FAVORITE_BERRIES} bayas favoritas.")
    if len(set(favorite_berries)) != len(favorite_berries):
        raise ValidationError("Las bayas favoritas no pueden repetirse.")

    favorites = {parse_enum(Berry, name, "Baya") for name in favorite_berries}

    parsed_island = parse_enum(Island, island, "Mapa") if island is not None else None
    expert = parsed_island is not None and parsed_island in ISLAND_EXPERT

    main: Berry | None = None
    if main_favorite is not None:
        main = parse_enum(Berry, main_favorite, "Baya principal")
        if main not in favorites:
            raise ValidationError("La baya principal debe estar entre las favoritas.")

    weekly = WeeklyBonus.BERRY_STRENGTH
    if weekly_bonus is not None:
        weekly = parse_enum(WeeklyBonus, weekly_bonus, "Bonus semanal")

    # Outside expert mode the main berry/weekly bonus are ignored rather than
    # rejected (switching maps can leave them behind as stale client state).
    if not expert:
        return MapBonuses(subs=frozenset(favorites))

    subs = frozenset(favorites - {main}) if main is not None else frozenset(favorites)
    return MapBonuses(
        main=main, subs=subs, expert=True, weekly_bonus=weekly, island=parsed_island
    )


def build_member(
    catalog: SpeciesCatalog, data: TeamMemberInput, member_id: UUID | None = None
) -> TeamMember:
    """Parse a config against the catalog into a ``TeamMember`` (raises on invalid input)."""
    species = catalog.get(data.species)
    if species is None:
        raise SpeciesNotFoundError(f"Especie desconocida: {data.species!r}.")

    ingredients = tuple(parse_enum(Ingredient, i, "ingredient") for i in data.ingredients)
    nature = parse_enum(Nature, data.nature, "nature") if data.nature else None
    sub_skills = tuple(parse_enum(SubSkill, s, "sub_skill") for s in data.sub_skills)
    ribbon = parse_enum(Ribbon, data.ribbon, "ribbon")

    _validate_ingredients(species, ingredients)
    resolved = resolve_versatile(species, data.versatile_skill)
    versatile_skill = resolved.main_skill if species.main_skill == VERSATILE else None

    # El constructor de TeamMember aplica las invariantes absolutas (rango de
    # nivel, topes MAX_INGREDIENTS/MAX_SUB_SKILLS, sub skills sin repetir). NO
    # acota por nivel: un miembro lleva todos sus ingredientes/sub skills ya
    # definidos desde nivel 1 (en el juego quedan inactivos hasta su nivel de
    # desbloqueo, pero el dato se guarda completo).
    member = TeamMember(
        species=species.name,
        level=data.level,
        nature=nature,
        ingredients=ingredients,
        sub_skills=sub_skills,
        ribbon=ribbon,
        skill_level=data.skill_level,
        versatile_skill=versatile_skill,
    )
    return member if member_id is None else replace(member, id=member_id)


class TeamService(ABC):
    """Puerto primario: lo que el borde HTTP puede pedirle a la caja del usuario.

    All operations take ``user_id`` as the first argument and delegate it to the
    ``TeamRepository`` to isolate data between users.
    """

    @abstractmethod
    def add_member(self, user_id: UUID, data: TeamMemberInput) -> TeamMember: ...

    @abstractmethod
    def get_member(self, user_id: UUID, member_id: UUID) -> TeamMember: ...

    @abstractmethod
    def list_members(self, user_id: UUID) -> list[TeamMember]: ...

    @abstractmethod
    def list_members_with_production(
        self, user_id: UUID
    ) -> list[tuple[TeamMember, MemberProduction | None]]: ...

    @abstractmethod
    def update_member(
        self, user_id: UUID, member_id: UUID, data: TeamMemberInput
    ) -> TeamMember: ...

    @abstractmethod
    def delete_member(self, user_id: UUID, member_id: UUID) -> None: ...

    @abstractmethod
    def distributions(self, user_id: UUID) -> Distributions: ...


class ProductionService(ABC):
    """Stateless estimation: nothing here reads or writes the Box."""

    @abstractmethod
    def compute_production(self, data: ProductionInput) -> ProductionResult: ...

    @abstractmethod
    def compute_team_production(self, data: TeamProductionInput) -> TeamProductionResult: ...

    @abstractmethod
    def list_recipes(self) -> list[RecipeDTO]: ...


class DefaultTeamService(TeamService):
    def __init__(
        self,
        repository: TeamRepository,
        catalog: SpeciesCatalog,
        progress: PlayerProgressRepository,
        saved_teams: SavedTeamRepository,
    ) -> None:
        self._repo = repository
        self._catalog = catalog
        # The Box computes with the saved sleep schedule.
        self._progress = progress
        # Deleting a Box entry detaches it from the saved teams it is in.
        self._saved_teams = saved_teams

    def add_member(self, user_id: UUID, data: TeamMemberInput) -> TeamMember:
        member = self._build_member(data)
        self._repo.add(member, user_id)
        return member

    def get_member(self, user_id: UUID, member_id: UUID) -> TeamMember:
        member = self._repo.get(member_id, user_id)
        if member is None:
            raise TeamMemberNotFoundError(str(member_id))
        return member

    def list_members(self, user_id: UUID) -> list[TeamMember]:
        return self._repo.list(user_id)

    def list_members_with_production(
        self, user_id: UUID
    ) -> list[tuple[TeamMember, MemberProduction | None]]:
        progress = self._progress.get(user_id)
        return [
            (m, self._member_production(m, progress.sleep, progress.min_target_level))
            for m in self._repo.list(user_id)
        ]

    def _member_production(
        self, member: TeamMember, sleep: SleepSchedule, min_target: int | None
    ) -> MemberProduction | None:
        species = self._catalog.get(member.species)
        if species is None:  # species outside the curated catalog: no production
            return None
        resolved = resolve_versatile(species, member.versatile_skill)

        def daily(level: int) -> DailyProduction:
            return daily_production(
                resolved,
                member.ingredients,
                level,
                member.nature,
                member.sub_skills,
                member.ribbon,
                member.skill_level,
                sleep=sleep,
            )

        now_daily = daily(member.level)
        at_60 = now_daily if member.level == ALL_INGREDIENTS_LEVEL else daily(ALL_INGREDIENTS_LEVEL)
        now = replace(_summarize(now_daily), main_ingredient_at_60=_main_ingredient_name(at_60))
        target = target_level(member.level, min_target)
        if target is None:
            return now
        cost = level_up_cost(
            member.level, target, curve=species.growth, nature=exp_modifier(member.nature)
        )
        at_target = at_60 if target == ALL_INGREDIENTS_LEVEL else daily(target)
        return replace(
            now,
            level_up=LevelUpProjection(
                target, cost.candies, cost.dream_shards, _summarize(at_target)
            ),
        )

    def update_member(self, user_id: UUID, member_id: UUID, data: TeamMemberInput) -> TeamMember:
        # Preservamos el id; reconstruimos el resto para revalidar todo.
        member = self._build_member(data, member_id=member_id)
        if not self._repo.update(member, user_id):
            raise TeamMemberNotFoundError(str(member_id))
        return member

    def delete_member(self, user_id: UUID, member_id: UUID) -> None:
        if self._repo.get(member_id, user_id) is None:
            raise TeamMemberNotFoundError(str(member_id))
        self._detach_from_saved_teams(user_id, member_id)
        if not self._repo.delete(member_id, user_id):
            raise TeamMemberNotFoundError(str(member_id))

    def _detach_from_saved_teams(self, user_id: UUID, member_id: UUID) -> None:
        """Remove the entry from every saved team; delete the teams it leaves empty."""
        for team in self._saved_teams.list(user_id):
            if not contains(team, member_id):
                continue
            remaining = without_member(team, member_id)
            if remaining is None:
                self._saved_teams.delete(team.id, user_id)
            else:
                self._saved_teams.update(remaining, user_id)

    def distributions(self, user_id: UUID) -> Distributions:
        members = self._repo.list(user_id)
        return Distributions(
            natures={k.value: v for k, v in analytics.nature_distribution(members).items()},
            ingredients={k.value: v for k, v in analytics.ingredient_distribution(members).items()},
            sub_skills={k.value: v for k, v in analytics.sub_skill_distribution(members).items()},
            nature_stats={k.value: v for k, v in analytics.nature_stat_balance(members).items()},
        )

    def _build_member(self, data: TeamMemberInput, member_id: UUID | None = None) -> TeamMember:
        return build_member(self._catalog, data, member_id)


class DefaultProductionService(ProductionService):
    _MAX_TEAM = 5
    _WEIGHT_EPS = 1e-6

    def __init__(self, catalog: SpeciesCatalog, recipe_catalog: RecipeCatalog) -> None:
        self._catalog = catalog
        self._recipes = recipe_catalog

    def compute_production(self, data: ProductionInput) -> ProductionResult:
        # Stateless: no repo access, so it serves a Box Pokémon and an ad-hoc one alike.
        cfg = _resolve_config(self._catalog, data)
        sleep = parse_sleep(data.sleep)
        raised = comparison_raise(
            cfg.level,
            data.comparison_level,
            curve=cfg.species.growth,
            nature=exp_modifier(cfg.nature),
        )
        result = daily_production(
            cfg.species,
            cfg.ingredients,
            raised.target_level if raised else cfg.level,
            cfg.nature,
            cfg.sub_skills,
            cfg.ribbon,
            cfg.skill_level,
            map_bonuses=_map_bonuses(
                island=data.island,
                favorite_berries=data.favorite_berries,
                main_favorite=data.main_favorite,
                weekly_bonus=data.weekly_bonus,
            ),
            sleep=sleep,
        )
        # Matched with no map terms, so the base and the Box compare alike.
        at_60 = daily_production(
            cfg.species,
            cfg.ingredients,
            ALL_INGREDIENTS_LEVEL,
            cfg.nature,
            cfg.sub_skills,
            cfg.ribbon,
            cfg.skill_level,
            sleep=sleep,
        )
        production = replace(
            _production_result(result), main_ingredient_at_60=_main_ingredient_name(at_60)
        )
        if raised is None:
            return production
        return replace(
            production,
            comparison_raise=ComparisonRaise(
                raised.current_level, raised.target_level, raised.candies, raised.dream_shards
            ),
        )

    def list_recipes(self) -> list[RecipeDTO]:
        return [
            RecipeDTO(
                name=r.name,
                type=r.type.value,
                ingredients=[
                    IngredientCountDTO(ingredient=ing.value, count=count)
                    for ing, count in r.ingredients
                ],
                base_strength=r.base_strength,
            )
            for r in self._recipes.all()
        ]

    _MAX_ENTRY_ID = 64

    def compute_team_production(self, data: TeamProductionInput) -> TeamProductionResult:
        # Validación de la selección: 1..5 slots; cada slot 1..2 entradas; pesos de
        # un slot suman 1.0; sin ids repetidos en todo el equipo.
        if not 1 <= len(data.slots) <= self._MAX_TEAM:
            raise ValidationError(
                f"Un equipo tiene entre 1 y {self._MAX_TEAM} slots; llegaron "
                f"{len(data.slots)}."
            )
        flat: list[tuple[SlotEntryInput, float, int]] = []
        seen: set[str] = set()
        for slot_index, slot in enumerate(data.slots):
            if not 1 <= len(slot.entries) <= 2:
                raise ValidationError("Un slot tiene 1 o 2 Pokémon.")
            total_weight = 0.0
            for entry in slot.entries:
                if not 0.0 < entry.weight <= 1.0:
                    raise ValidationError(
                        f"El peso de un Pokémon debe estar en (0, 1]; llegó {entry.weight}."
                    )
                if not 0 < len(entry.id) <= self._MAX_ENTRY_ID:
                    raise ValidationError(
                        f"El id de un Pokémon debe tener entre 1 y {self._MAX_ENTRY_ID} "
                        "caracteres."
                    )
                if entry.id in seen:
                    raise ValidationError(
                        "Los ids de los Pokémon del equipo no pueden repetirse."
                    )
                seen.add(entry.id)
                total_weight += entry.weight
                flat.append((entry, entry.weight, slot_index))
            if abs(total_weight - 1.0) > self._WEIGHT_EPS:
                raise ValidationError("Los pesos de un slot deben sumar 1.")

        max_bonus = MAX_AREA_BONUS_PCT / 100
        if not 0.0 <= data.island_bonus <= max_bonus:
            raise ValidationError(
                f"El bonus de isla debe estar entre 0 y {max_bonus}; llegó {data.island_bonus}."
            )
        validate_pot_size(data.pot_size)
        map_bonuses = _map_bonuses(
            island=data.island,
            favorite_berries=data.favorite_berries,
            main_favorite=data.main_favorite,
            weekly_bonus=data.weekly_bonus,
        )
        event = _event_bonus(data)
        sleep = parse_sleep(data.sleep)

        # Resolve every entry first: Draco Meteor reads the whole roster.
        configs = [
            (entry, weight, slot_index, _resolve_config(self._catalog, entry.pokemon))
            for entry, weight, slot_index in flat
        ]
        roster = [(slot_index, cfg.species) for _, _, slot_index, cfg in configs]
        # Helping Bonus speeds up the whole team; an alternate brings its slot share.
        helping_bonuses = [
            (
                slot_index,
                weight
                * active_sub_skills(cfg.sub_skills, cfg.level).count(SubSkill.HELPING_BONUS),
            )
            for _, weight, slot_index, cfg in configs
        ]
        members: list[BurstMember] = []
        for entry, weight, slot_index, cfg in configs:
            daily = daily_production(
                cfg.species,
                cfg.ingredients,
                cfg.level,
                cfg.nature,
                cfg.sub_skills,
                cfg.ribbon,
                cfg.skill_level,
                map_bonuses=map_bonuses,
                good_camp_ticket=data.good_camp_ticket,
                event=event,
                team_context=team_context_for(slot_index, cfg.species, roster),
                sleep=sleep,
                team_helping_bonus=sum(n for s, n in helping_bonuses if s != slot_index),
            )
            scaled = scale_daily(daily, weight)
            members.append(
                BurstMember(entry.id, slot_index, cfg.species, cfg.level, weight, scaled)
            )

        # Team halves of the skills: Berry Burst's teammate berries and what granted
        # helps bring, both credited to the skill's owner.
        from_teammates = teammate_berries(members, map_bonuses)
        from_helps = extra_help_yields(members)
        from_bonus = activation_bonus_triggers(members)
        entries: list[tuple[str, str, DailyProduction]] = []
        member_productions: dict[str, ProductionResult] = {}
        for m in members:
            daily = m.daily
            if m.id in from_teammates:
                daily = replace(daily, teammate_berries=from_teammates[m.id])
            if m.id in from_helps:
                daily = _with_granted_helps(daily, from_helps[m.id])
            if m.id in from_bonus:
                daily = replace(daily, teammate_skill_activations=from_bonus[m.id])
            member_productions[m.id] = _production_result(daily, in_team=True)
            entries.append((m.id, m.species.name, daily))

        aggregate = team_production(entries, island_bonus=data.island_bonus)

        # Cocina: resolver cada comida (receta + nivel) contra el catálogo.
        meals: list[MealSelection | None] = []
        for meal in data.meals:
            if meal is None:
                meals.append(None)
                continue
            recipe = self._recipes.get(meal.recipe)
            if recipe is None:
                raise ValidationError(f"Receta desconocida: {meal.recipe!r}.")
            if not 1 <= meal.level <= MAX_RECIPE_LEVEL:
                raise ValidationError(
                    f"El nivel de receta debe estar entre 1 y {MAX_RECIPE_LEVEL}; "
                    f"llegó {meal.level}."
                )
            meals.append(MealSelection(recipe=recipe, level=meal.level))

        cooking = plan_cooking(meals, aggregate.ingredients)

        pot = pot_capacity(
            data.pot_size,
            aggregate.skill_cooking_ingredients or 0.0,
            (GOOD_CAMP_TICKET_POT_FACTOR if data.good_camp_ticket else 1.0) * event.pot_factor,
        )
        day = cooking_day(
            cooking,
            meals,
            pot=pot,
            random_ingredients=aggregate.skill_ingredient_total or 0.0,
            extra_tasty_multiplier=aggregate.extra_tasty_multiplier,
            area_bonus=data.island_bonus,
            dish_factor=event.dish_strength_factor,
        )
        area = 1.0 + data.island_bonus
        dish = event.dish_strength_factor

        return TeamProductionResult(
            member_count=aggregate.member_count,
            total_strength=aggregate.total_strength,
            total_berry_amount=aggregate.total_berry_amount,
            total_berry_strength=aggregate.total_berry_strength,
            total_skill_strength=aggregate.total_skill_strength,
            total_strength_base=aggregate.total_strength_base,
            total_berry_strength_base=aggregate.total_berry_strength_base,
            total_skill_strength_base=aggregate.total_skill_strength_base,
            island_bonus=data.island_bonus,
            ingredients=[
                SlotAmount(ingredient=ing.value, amount=amount)
                for ing, amount in aggregate.ingredients.items()
            ],
            total_ingredients=aggregate.total_ingredients,
            skill_triggers=aggregate.skill_triggers,
            skill_energy=aggregate.skill_energy,
            skill_self_energy=aggregate.skill_self_energy,
            skill_dream_shards=aggregate.skill_dream_shards,
            skill_tasty_chance=aggregate.skill_tasty_chance,
            skill_random_energy=aggregate.skill_random_energy,
            skill_cooking_ingredients=aggregate.skill_cooking_ingredients,
            skill_ingredient_total=aggregate.skill_ingredient_total,
            extra_tasty_rate=aggregate.extra_tasty_rate,
            extra_tasty_multiplier=aggregate.extra_tasty_multiplier,
            skill_effects=[
                SkillEffectAggDTO(kind=e.kind, total=e.total, triggers=e.triggers)
                for e in aggregate.skill_effects
            ],
            members=[
                MemberContributionDTO(
                    id=m.id,
                    species=m.species,
                    strength=m.strength,
                    strength_base=m.strength_base,
                    berry_amount=m.berry_amount,
                    ingredients_total=m.ingredients_total,
                    skill_triggers=m.skill_triggers,
                    production=member_productions[m.id],
                )
                for m in aggregate.members
            ],
            kitchen=KitchenDTO(
                pot=PotDTO(
                    per_meal=pot.per_meal,
                    skill_per_meal=pot.skill_per_meal,
                    daily=pot.daily,
                    base_daily=pot.base_daily,
                    skill_daily=pot.skill_daily,
                    bonus_daily=pot.bonus_daily,
                    used_by_recipes=day.used_by_recipes,
                    filler_room=day.filler_room,
                ),
                fillers=[
                    FillerDTO(
                        ingredient=None if f.ingredient is None else f.ingredient.value,
                        strength=f.strength,
                        available=f.available,
                        used=f.used,
                        contributed=f.contributed,
                    )
                    for f in day.fillers
                ],
                recipe_strength=day.recipe_strength,
                recipe_strength_base=day.recipe_strength_base,
                filler_strength=day.filler_strength,
                filler_strength_base=day.filler_strength_base,
                extra_tasty_bonus=day.extra_tasty_bonus,
                total=day.total,
                total_base=day.total_base,
            ),
            cooking_ingredients=[
                IngredientBalanceDTO(
                    ingredient=b.ingredient.value,
                    required=b.required,
                    produced=b.produced,
                    balance=b.balance,
                )
                for b in cooking.ingredients
            ],
            cooking_surplus=[
                IngredientBalanceDTO(
                    ingredient=b.ingredient.value,
                    required=b.required,
                    produced=b.produced,
                    balance=b.balance,
                )
                for b in cooking.surplus
            ],
            cooking_meals=[
                MealFeasibilityDTO(
                    recipe_name=s.recipe_name,
                    met=s.met,
                    level=s.level,
                    strength=s.strength * dish * area,
                    strength_base=s.strength * dish,
                    fits_pot=fits,
                    ingredients=[
                        SlotIngredientStatusDTO(
                            ingredient=si.ingredient.value,
                            required=si.required,
                            available=si.available,
                        )
                        for si in s.ingredients
                    ],
                )
                for s, fits in zip(cooking.slots, day.meal_fits_pot, strict=True)
            ],
            grand_total_strength=aggregate.total_strength + day.total,
            grand_total_strength_base=aggregate.total_strength_base + day.total_base,
            berries=[
                TeamBerryRowDTO(
                    berry=r.berry.value,
                    amount=r.amount,
                    strength=r.strength,
                    strength_base=r.strength_base,
                    sources=[
                        BerrySourceDTO(
                            kind=s.kind,
                            member_id=s.member_id,
                            species=s.species,
                            amount=s.amount,
                            strength_base=s.strength_base,
                        )
                        for s in r.sources
                    ],
                )
                for r in aggregate.berries
            ],
        )


def _summarize(result: DailyProduction) -> MemberProduction:
    """Summarize a daily production for the Box overview."""
    return MemberProduction(
        berries=result.berry_amount,
        berry_strength=result.berry_strength,
        ingredients=[
            SlotAmount(ingredient=slot.ingredient.value, amount=slot.amount)
            for slot in result.ingredients
        ],
        ingredients_total=sum(slot.amount for slot in result.ingredients),
        skill_triggers=result.skill_triggers,
        skill_ingredients=[
            SlotAmount(ingredient=slot.ingredient.value, amount=slot.amount)
            for slot in result.skill_ingredients
        ],
        skill_ingredient_total=result.skill_ingredient_total,
        skill_energy=result.skill_energy,
        skill_cooking_ingredients=result.skill_cooking_ingredients,
        skill_strength=result.skill_strength,
        skill_self_energy=result.skill_self_energy,
        skill_dream_shards=result.skill_dream_shards,
        skill_tasty_chance=result.skill_tasty_chance,
        skill_extra_helpful=result.skill_extra_helpful,
        skill_random_energy=result.skill_random_energy,
        skill_berry_amount=result.skill_berry_amount,
        skill_berries_per_teammate=result.skill_berries_per_teammate,
        skill_help_targets=None if result.help_grant is None else result.help_grant.targets,
        helps_per_day=result.helps_per_day,
    )
