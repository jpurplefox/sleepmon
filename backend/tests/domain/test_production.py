import dataclasses
import math

import pytest

from sleepmon.domain.catalog_data import (
    ALL_INGREDIENTS_LEVEL,
    FREQUENCY_REDUCTION_PER_LEVEL,
    MAX_ENERGY_BONUS,
    max_ingredient_slots,
)
from sleepmon.domain.event_bonus import (
    NO_EVENT,
    EventBonus,
    EventEffect,
    EventScope,
)
from sleepmon.domain.event_bonus import EventEffectKind as K
from sleepmon.domain.map_bonuses import MapBonuses
from sleepmon.domain.production import (
    ActivationBonusGrant,
    BerryYield,
    DailyProduction,
    HelpGrant,
    SlotProduction,
    daily_production,
    main_ingredient,
    scale_daily,
)
from sleepmon.domain.skills import TeamContext
from sleepmon.domain.sleep import SleepKind, SleepSchedule
from sleepmon.domain.species import SEED_SPECIES, Species
from sleepmon.domain.value_objects import (
    Berry,
    Ingredient,
    Nature,
    Ribbon,
    SleepType,
    Specialty,
    SubSkill,
    Type,
    WeeklyBonus,
)

I = Ingredient  # noqa: E741 — alias local para que el dataset se lea compacto

# Bonus de energía máxima (mismo valor que el dominio): 2 + 2/9.
BONUS = 2 + 2 / 9

# Cantidades por slot/ingrediente; con los ingredientes default los slots elegidos
# rinden la "diagonal" [2, 4, 6].
_AMOUNTS = ((2,), (5, 4), (7, 7, 6))
_INGREDIENTS = (I.HONEY, I.SNOOZY_TOMATO, I.SOFT_POTATO)


def _species(
    *,
    specialty: Specialty = Specialty.INGREDIENTS,
    help_frequency_seconds: float = 3600,
    ingredient_percentage: float = 20,
    skill_percentage: float = 5,
    ingredient_amounts: tuple[tuple[int, ...], ...] = _AMOUNTS,
    base_inventory: int = 100_000,  # alto: por defecto no se llena (producción plena)
    evolution_stage: int = 0,
    line_evolutions: int = 2,  # línea de 3 etapas por defecto (≥ evolution_stage)
    main_skill: str = "Test Skill",
    ingredients: tuple[Ingredient, ...] = _INGREDIENTS,
) -> Species:
    return Species(
        "Tester",
        999,
        specialty,
        Berry.ORAN,
        SleepType.DOZING,
        main_skill,
        ingredients,
        help_frequency_seconds,
        ingredient_percentage,
        skill_percentage,
        ingredient_amounts,
        base_inventory,
        evolution_stage,
        line_evolutions,
    )


def test_helps_per_day_applies_energy_bonus() -> None:
    # Nivel 1 (sin factor de nivel): 86400/3600 = 24 ayudas, x bonus 2+2/9.
    prod = daily_production(_species(help_frequency_seconds=3600), _INGREDIENTS, level=1)
    assert prod.helps_per_day == pytest.approx(24 * BONUS)


def test_higher_level_helps_more_often() -> None:
    # La frecuencia baja con el nivel: a mayor nivel, más ayudas por día.
    lvl1 = daily_production(_species(help_frequency_seconds=3600), _INGREDIENTS, level=1)
    lvl100 = daily_production(_species(help_frequency_seconds=3600), _INGREDIENTS, level=100)
    assert lvl100.helps_per_day > lvl1.helps_per_day
    # Intervalo a nivel 1: floor(3600 / (2+2/9)) = 1620 s -> 86400/1620 = 53.33 ayudas.
    assert lvl1.helps_per_day == pytest.approx(86400 / 1620)


def test_seconds_per_help_truncated_to_whole_seconds() -> None:
    # freq 4400, Lv14: 4400 * 0.974 / (2+2/9) = 1928.52 -> se trunca a 1928 s (32:08),
    # y las ayudas del día se calculan con ese entero (como RaenonX).
    prod = daily_production(_species(help_frequency_seconds=4400), _INGREDIENTS, level=14)
    assert prod.seconds_per_help == 1928
    assert prod.helps_per_day == pytest.approx(86400 / 1928)


def test_berry_rate_is_one_minus_ingredient_skill_independent() -> None:
    # Skill independiente: la baya es 1 - ingrediente; no se le resta el skill.
    prod = daily_production(
        _species(ingredient_percentage=20, skill_percentage=5), _INGREDIENTS, level=60
    )
    assert prod.berry_percentage == 80
    # Alto inventario: sin overflow -> ayudas normales = helps_per_day.
    assert prod.berry_amount == pytest.approx(prod.helps_per_day * 0.80)


def test_berry_specialty_yields_two_per_help() -> None:
    other = daily_production(_species(specialty=Specialty.INGREDIENTS), _INGREDIENTS, level=60)
    berries = daily_production(_species(specialty=Specialty.BERRIES), _INGREDIENTS, level=60)
    assert berries.berry_amount == pytest.approx(2 * other.berry_amount)


def test_all_specialty_yields_two_berries_per_help() -> None:
    other = daily_production(_species(specialty=Specialty.INGREDIENTS), _INGREDIENTS, level=60)
    mythical = daily_production(_species(specialty=Specialty.ALL), _INGREDIENTS, level=60)
    assert mythical.berry_amount == pytest.approx(2 * other.berry_amount)


def test_amount_depends_on_chosen_ingredient_and_slot() -> None:
    # Default elige Honey/Snoozy Tomato/Soft Potato -> diagonal [2, 4, 6].
    prod = daily_production(
        _species(ingredient_percentage=30), _INGREDIENTS, level=60
    )
    helps_per_slot = prod.helps_per_day * 0.30 / 3  # alto inventario: sin overflow
    assert [s.amount for s in prod.ingredients] == pytest.approx(
        [helps_per_slot * 2, helps_per_slot * 4, helps_per_slot * 6]
    )
    # Si en el slot 2 (Lv30) elijo Honey en vez de Snoozy Tomato, rinde 5 (no 4).
    prod_honey = daily_production(
        _species(ingredient_percentage=30), (I.HONEY, I.HONEY, I.SOFT_POTATO), level=60
    )
    assert prod_honey.ingredients[1].amount == pytest.approx(helps_per_slot * 5)


def test_locked_slots_concentrate_helps_in_unlocked() -> None:
    # Nivel 1: solo el slot 1 -> todas las ayudas de ingrediente ahí (Honey ×2).
    prod = daily_production(_species(ingredient_percentage=30), _INGREDIENTS, level=1)
    assert len(prod.ingredients) == 1
    assert prod.ingredients[0].amount == pytest.approx(24 * BONUS * 0.30 / 1 * 2)


def test_level_30_unlocks_the_second_slot() -> None:
    assert len(daily_production(_species(), _INGREDIENTS, level=29).ingredients) == 1
    assert len(daily_production(_species(), _INGREDIENTS, level=30).ingredients) == 2


def _eff(p: float, n: int = 78) -> float:
    """Tasa efectiva con pity proc (N ayudas), espejo del dominio. N=78 por defecto
    (no especialistas); los especialistas en skill tienen su propio N."""
    return p / (1 - (1 - p) ** n)


def _capped(lam: float, cap: int) -> float:
    """E[min(N, cap)] con N ~ Poisson(lam), espejo del dominio."""
    total, cdf_below, pmf = 0.0, 0.0, math.exp(-lam)
    for i in range(1, cap + 1):
        cdf_below += pmf
        total += 1 - cdf_below
        pmf = pmf * lam / i
    return total


def test_skill_triggers_use_effective_rate_and_night_cap() -> None:
    # freq 8000 a nivel 1 -> 1 ayuda/hora; inventario alto -> sin overflow.
    prod = daily_production(
        _species(help_frequency_seconds=8000, skill_percentage=5, base_inventory=100_000),
        _INGREDIENTS,
        level=1,
    )
    eff = _eff(0.05)
    # Día (15.5h) sin tope + noche (8.5h) con tope 1 (especie no-skill).
    assert prod.skill_triggers == pytest.approx(15.5 * eff + _capped(8.5 * eff, 1))
    assert prod.effective_skill_percentage == pytest.approx(eff * 100)
    assert prod.effective_skill_percentage > prod.skill_percentage


def test_skill_specialist_caps_skill_at_two_without_touching_berries() -> None:
    prod = daily_production(
        _species(
            specialty=Specialty.SKILLS,
            help_frequency_seconds=8000,
            ingredient_percentage=20,
            skill_percentage=50,  # alto a propósito para que el tope muerda
            base_inventory=100_000,
        ),
        _INGREDIENTS,
        level=1,
    )
    # Especialista en skill con freq base 8000 -> pity propio round(140000/8000)=18.
    eff = _eff(0.50, 18)
    assert prod.skill_triggers == pytest.approx(15.5 * eff + _capped(8.5 * eff, 2))
    # Skill independiente: el tope NO suma a bayas; baya = 1 - ing = 0.80, 24 ayudas.
    assert prod.berry_amount == pytest.approx(24 * 0.80 * 1)


def test_all_specialist_caps_skill_at_two_like_skill_specialists() -> None:
    def triggers(specialty: Specialty) -> float:
        return daily_production(
            _species(specialty=specialty, help_frequency_seconds=8000, skill_percentage=50),
            _INGREDIENTS,
            level=1,
        ).skill_triggers

    assert triggers(Specialty.ALL) == pytest.approx(triggers(Specialty.SKILLS))


def test_sleep_skill_chances_reported_per_cap() -> None:
    # freq 8000 a nivel 1 -> 8.5 ayudas de noche. El no-skill usa pity 78; el
    # especialista en skill usa su pity propio round(140000/8000)=18.
    lam_ns = 8.5 * _eff(0.50)
    lam_sk = 8.5 * _eff(0.50, 18)
    non_skill = daily_production(
        _species(
            specialty=Specialty.INGREDIENTS,
            help_frequency_seconds=8000,
            skill_percentage=50,
            base_inventory=100_000,
        ),
        _INGREDIENTS,
        level=1,
    )
    skill = daily_production(
        _species(
            specialty=Specialty.SKILLS,
            help_frequency_seconds=8000,
            skill_percentage=50,
            base_inventory=100_000,
        ),
        _INGREDIENTS,
        level=1,
    )
    # No-skill (tope 1): una sola chance P(>=1). Skill (tope 2): P(>=1) y P(>=2).
    assert len(non_skill.sleep_sessions[0].skill_chances) == 1
    assert non_skill.sleep_sessions[0].skill_chances[0] == pytest.approx(1 - math.exp(-lam_ns))
    assert len(skill.sleep_sessions[0].skill_chances) == 2
    assert skill.sleep_sessions[0].skill_chances[0] == pytest.approx(1 - math.exp(-lam_sk))
    assert skill.sleep_sessions[0].skill_chances[1] == pytest.approx(
        1 - math.exp(-lam_sk) - lam_sk * math.exp(-lam_sk)
    )


def test_non_skill_caps_skill_at_one_without_touching_berries() -> None:
    prod = daily_production(
        _species(
            specialty=Specialty.INGREDIENTS,
            help_frequency_seconds=8000,
            ingredient_percentage=20,
            skill_percentage=50,
            base_inventory=100_000,
        ),
        _INGREDIENTS,
        level=1,
    )
    eff = _eff(0.50)
    assert prod.skill_triggers == pytest.approx(15.5 * eff + _capped(8.5 * eff, 1))
    assert prod.berry_amount == pytest.approx(24 * 0.80 * 1)


def test_pity_proc_raises_low_skill_rate() -> None:
    # Caso Bulbasaur: base 1.9% -> efectiva ~2.45%.
    prod = daily_production(_species(skill_percentage=1.9), _INGREDIENTS, level=60)
    assert prod.skill_percentage == 1.9
    assert prod.effective_skill_percentage == pytest.approx(2.45, abs=0.05)


def test_skill_specialist_uses_own_pity_cap_from_base_frequency() -> None:
    # Un especialista en skill rápido (freq base 2100 -> pity 67) llega al pity más
    # seguido que un no-especialista (pity fijo 78), así que con la MISMA tasa base
    # baja su tasa efectiva es mayor. Caso Raikou: 1.9% -> ~2.6%.
    common = dict(skill_percentage=1.9, help_frequency_seconds=2100)
    skill = daily_production(
        _species(specialty=Specialty.SKILLS, **common), _INGREDIENTS, level=60
    )
    non_skill = daily_production(
        _species(specialty=Specialty.INGREDIENTS, **common), _INGREDIENTS, level=60
    )
    assert skill.effective_skill_percentage == pytest.approx(2.6, abs=0.1)
    assert skill.effective_skill_percentage > non_skill.effective_skill_percentage


def test_high_base_rate_skill_specialist_barely_uses_pity() -> None:
    # Tasa base alta (12.5%): la skill procea sola antes del pity, así que efectiva ≈ base.
    prod = daily_production(
        _species(specialty=Specialty.SKILLS, skill_percentage=12.5, help_frequency_seconds=3400),
        _INGREDIENTS,
        level=60,
    )
    assert prod.effective_skill_percentage == pytest.approx(12.5, abs=0.2)


def test_inventory_overflow_at_night_converts_helps_to_berries() -> None:
    # freq 8000 -> 1 ayuda/hora exacta. Inventario 4, items/ayuda = 1 -> se llena
    # en 4h. Noche 8.5h: 4h normales + 4.5h solo bayas. Día 15.5h normal.
    prod = daily_production(
        _species(
            help_frequency_seconds=8000,
            ingredient_percentage=20,
            skill_percentage=0,
            ingredient_amounts=((1,), (1, 1), (1, 1, 1)),
            base_inventory=4,
        ),
        _INGREDIENTS,
        level=1,
    )
    assert prod.helps_per_day == pytest.approx(24)
    assert prod.inventory_fill_hours == pytest.approx(4.0)
    # normal_helps = (15.5 + 4) = 19.5 ; overflow = 4.5
    assert prod.berry_amount == pytest.approx(19.5 * 0.8 + 4.5)  # 20.1
    assert sum(s.amount for s in prod.ingredients) == pytest.approx(19.5 * 0.2)  # 3.9
    assert prod.skill_triggers == pytest.approx(0)


def test_fill_helps_round_up() -> None:
    # items/ayuda = 2 (especialista en bayas, 100% baya). Inventario 5 -> 2.5 ayudas
    # -> redondea a 3 ayudas. freq 8000 -> 1 ayuda/h -> 3h para llenar.
    prod = daily_production(
        _species(
            specialty=Specialty.BERRIES,
            help_frequency_seconds=8000,
            ingredient_percentage=0,
            skill_percentage=0,
            base_inventory=5,
        ),
        _INGREDIENTS,
        level=1,
    )
    assert prod.inventory_fill_hours == pytest.approx(3.0)


def test_inventory_never_fills_without_items_per_help() -> None:
    # Caso degenerado: 100% ingrediente (berry_rate=0) con cantidades de ingrediente
    # nulas -> items_per_help=0. El inventario no se llena nunca, así que el tiempo de
    # llenado toma la noche entera (rama else de `items_per_help > 0`).
    prod = daily_production(
        _species(ingredient_percentage=100, ingredient_amounts=((0,), (0, 0), (0, 0, 0))),
        _INGREDIENTS,
        level=60,
    )
    assert prod.inventory_fill_hours == pytest.approx(8.5)  # the longest session
    assert prod.sleep_sessions[0].overflow_hours == 0


def test_low_inventory_overflow_boosts_berries() -> None:
    # Menos inventario -> más overflow nocturno -> más bayas (mismas demás variables).
    high = daily_production(_species(base_inventory=100_000), _INGREDIENTS, level=60)
    low = daily_production(_species(base_inventory=2), _INGREDIENTS, level=60)
    assert low.berry_amount > high.berry_amount


def test_evolution_bonus_adds_to_effective_inventory() -> None:
    # El inventario efectivo parte de carry_limit = base + 5*evoluciones. Sin sub
    # skills, con una evolución el tope sube +5 respecto a la forma base.
    base = daily_production(_species(base_inventory=11, evolution_stage=0), _INGREDIENTS, level=60)
    once = daily_production(_species(base_inventory=11, evolution_stage=1), _INGREDIENTS, level=60)
    twice = daily_production(_species(base_inventory=11, evolution_stage=2), _INGREDIENTS, level=60)
    assert base.inventory == 11
    assert once.inventory == 16
    assert twice.inventory == 21


@pytest.mark.parametrize(
    ("ribbon", "expected"),
    [
        (Ribbon.NONE, 11),
        (Ribbon.SLEEP_200, 12),  # +1
        (Ribbon.SLEEP_500, 14),  # +1+2
        (Ribbon.SLEEP_1000, 17),  # +1+2+3
        (Ribbon.SLEEP_2000, 19),  # +1+2+3+2 (acumulativo)
    ],
)
def test_ribbon_raises_inventory_by_tier(ribbon: Ribbon, expected: int) -> None:
    prod = daily_production(
        _species(base_inventory=11), _INGREDIENTS, level=60, ribbon=ribbon
    )
    assert prod.inventory == expected


def test_ribbon_speed_bonus_scales_with_evolutions_remaining() -> None:
    # 500h acelera según las evoluciones que le QUEDAN: 5% si puede 1 vez, 11% si
    # puede 2. Una forma sin evoluciones pendientes no recibe nada.
    def helps(remaining: int, ribbon: Ribbon = Ribbon.SLEEP_500) -> float:
        # stage 0 + line=remaining -> le quedan `remaining` evoluciones.
        sp = _species(help_frequency_seconds=3600, evolution_stage=0, line_evolutions=remaining)
        return daily_production(sp, _INGREDIENTS, level=1, ribbon=ribbon).helps_per_day

    no_ribbon = helps(2, Ribbon.NONE)
    assert helps(0) == no_ribbon  # sin evoluciones pendientes: el listón no acelera
    assert helps(1) > no_ribbon  # 5%
    assert helps(2) > helps(1)  # 11% > 5%


def test_fully_evolved_pokemon_gets_no_ribbon_speed_bonus() -> None:
    # Regresión: una forma final (stage == line, p. ej. Venusaur) no recibe velocidad
    # del listón, aunque su línea tenga 2 evoluciones. Sí mantiene el bonus de inventario.
    sp = _species(help_frequency_seconds=3600, evolution_stage=2, line_evolutions=2)
    no_ribbon = daily_production(sp, _INGREDIENTS, level=1, ribbon=Ribbon.NONE)
    ribboned = daily_production(sp, _INGREDIENTS, level=1, ribbon=Ribbon.SLEEP_2000)
    assert ribboned.seconds_per_help == no_ribbon.seconds_per_help  # misma velocidad
    assert ribboned.inventory > no_ribbon.inventory  # pero más inventario


def test_ribbon_and_helping_speed_combine_multiplicatively() -> None:
    # Caso Ivysaur Nv.60 (le queda 1 evolución): freq base 3300, Helping Speed S (0.07)
    # y listón 2000h (acumulado 0.05+0.07 = 0.12). El listón es un factor APARTE, no se
    # suma con las sub skills: (1-0.07)*(1-0.12) = 0.8184, no (1-0.19) = 0.81.
    #   floor(3300 * 0.882 * 0.8184 / (2+2/9)) = 1071 s = 17:51 (igual que RaenonX),
    #   no 1060 s = 17:40 (que daría el modelo aditivo).
    sp = _species(help_frequency_seconds=3300, evolution_stage=1, line_evolutions=2)
    prod = daily_production(
        sp, _INGREDIENTS, level=60, sub_skills=(SubSkill.HELPING_SPEED_S,), ribbon=Ribbon.SLEEP_2000
    )
    assert prod.seconds_per_help == 1071


def test_ribbon_2000h_speed_stronger_than_500h() -> None:
    sp = _species(help_frequency_seconds=3600, line_evolutions=2)
    base = daily_production(sp, _INGREDIENTS, level=1, ribbon=Ribbon.NONE)
    h500 = daily_production(sp, _INGREDIENTS, level=1, ribbon=Ribbon.SLEEP_500)
    h2000 = daily_production(sp, _INGREDIENTS, level=1, ribbon=Ribbon.SLEEP_2000)
    # 14% (2000h) acelera más que 11% (500h), y ambos más rápido que sin listón.
    assert h2000.seconds_per_help < h500.seconds_per_help < base.seconds_per_help


def test_result_exposes_inventory_and_percentages() -> None:
    prod = daily_production(
        _species(ingredient_percentage=20, skill_percentage=5, base_inventory=11),
        _INGREDIENTS,
        level=60,
    )
    assert prod.inventory == 11
    assert prod.inventory_fill_hours > 0
    assert prod.ingredient_percentage == 20
    assert prod.skill_percentage == 5  # base
    assert prod.effective_skill_percentage == pytest.approx(_eff(0.05) * 100)
    assert prod.berry_percentage == 80  # 100 - ingrediente (skill independiente)


def test_berry_percentage_ignores_skill_and_clamps() -> None:
    # La baya NO resta skill: ing 20 + skill 50 -> baya 80 (no 30).
    assert _species(ingredient_percentage=20, skill_percentage=50).berry_percentage == 80
    # Y nunca es negativa.
    assert _species(ingredient_percentage=100, skill_percentage=0).berry_percentage == 0


def test_requires_exactly_three_ingredients() -> None:
    with pytest.raises(ValueError):
        daily_production(_species(), (I.HONEY, I.SNOOZY_TOMATO), level=60)


@pytest.mark.parametrize("level", [0, -50, 101])
def test_level_out_of_range_rejected(level: int) -> None:
    # Función pura reusable: reguarda el rango de nivel por su cuenta (no rinde un
    # cálculo silenciosamente erróneo con level<=0).
    with pytest.raises(ValueError, match="nivel"):
        daily_production(_species(), _INGREDIENTS, level=level)


def test_zero_skill_rate_yields_zero_effective_skill() -> None:
    # base_rate <= 0 (skill_percentage=0): la tasa efectiva es 0 directo, sin pity proc.
    prod = daily_production(_species(skill_percentage=0), _INGREDIENTS, level=60)
    assert prod.effective_skill_percentage == 0
    assert prod.skill_triggers == pytest.approx(0)


def test_sub_skills_beyond_five_slots_are_ignored() -> None:
    # Corte POSICIONAL: la 6ta sub skill (índice >= len(SUB_SKILL_UNLOCK_LEVELS)) se
    # descarta sin reventar, aunque a nivel 80 todos los slots por nivel estén abiertos.
    five = (
        SubSkill.HELPING_SPEED_M,
        SubSkill.INVENTORY_UP_S,
        SubSkill.SKILL_TRIGGER_S,
        SubSkill.INGREDIENT_FINDER_S,
        SubSkill.BERRY_FINDING_S,
    )
    base = daily_production(
        _species(help_frequency_seconds=8000), _INGREDIENTS, level=80, sub_skills=five
    )
    with_sixth = daily_production(
        _species(help_frequency_seconds=8000), _INGREDIENTS, level=80,
        sub_skills=(*five, SubSkill.HELPING_SPEED_S),  # la 6ta (otra speed) se ignora
    )
    assert with_sixth.seconds_per_help == base.seconds_per_help


def test_result_carries_species_berry() -> None:
    prod = daily_production(_species(), _INGREDIENTS, level=60)
    assert prod.berry is Berry.ORAN


def _fav(berry: Berry, *, expert: bool = False, weekly: WeeklyBonus | None = None) -> MapBonuses:
    return MapBonuses(
        main=berry,
        expert=expert,
        weekly_bonus=weekly or WeeklyBonus.BERRY_STRENGTH,
    )


def test_favorite_berry_doubles_berry_strength() -> None:
    species = _species()
    base = daily_production(species, _INGREDIENTS, level=10)
    favored = daily_production(
        species, _INGREDIENTS, level=10, map_bonuses=_fav(species.berry)
    )
    assert favored.berry_strength == base.berry_strength * 2


def test_non_favorite_berry_unchanged() -> None:
    species = _species()
    base = daily_production(species, _INGREDIENTS, level=10)
    other = daily_production(
        species, _INGREDIENTS, level=10, map_bonuses=_fav(Berry.YACHE)
    )
    assert other.berry_strength == base.berry_strength


def test_the_main_favorite_helps_more_often() -> None:
    species = _species(help_frequency_seconds=3600)
    normal = daily_production(species, _INGREDIENTS, level=10, map_bonuses=_fav(species.berry))
    expert = daily_production(
        species, _INGREDIENTS, level=10, map_bonuses=_fav(species.berry, expert=True)
    )
    assert expert.seconds_per_help < normal.seconds_per_help
    assert expert.helps_per_day > normal.helps_per_day


def test_a_berry_that_is_not_favorite_helps_less_often_on_an_expert_map() -> None:
    species = _species(help_frequency_seconds=3600)
    base = daily_production(species, _INGREDIENTS, level=10)
    penalized = daily_production(
        species, _INGREDIENTS, level=10, map_bonuses=_fav(Berry.YACHE, expert=True)
    )
    assert penalized.seconds_per_help > base.seconds_per_help


def test_the_speed_effects_compose_with_the_good_camp_ticket() -> None:
    """PRD: the main favorite with the ticket helps at x0.9 / 1.2 of the base interval.

    El esperado se deriva de la fórmula cruda (freq * level_factor * ... / BONUS),
    no de ``base.seconds_per_help`` — ese ya está truncado, y multiplicar un entero
    ya truncado por 0.9/1.2 y volver a truncar puede diferir en 1s del resultado real
    (que trunca una sola vez, al final, como hace la propia daily_production).
    """
    help_frequency_seconds = 3600
    level = 10
    species = _species(help_frequency_seconds=help_frequency_seconds)
    both = daily_production(
        species,
        _INGREDIENTS,
        level=level,
        map_bonuses=_fav(species.berry, expert=True),
        good_camp_ticket=True,
    )
    level_factor = 1 - FREQUENCY_REDUCTION_PER_LEVEL * (level - 1)
    expected = math.floor(help_frequency_seconds * level_factor * 0.9 / 1.2 / BONUS)
    assert both.seconds_per_help == expected


def test_the_main_favorite_raises_the_effective_skill_level() -> None:
    species = _species()
    prod = daily_production(
        species,
        _INGREDIENTS,
        level=60,
        skill_level=3,
        map_bonuses=_fav(species.berry, expert=True),
    )
    assert prod.effective_skill_level == 4


def test_a_pokemon_at_its_skill_cap_gains_no_level() -> None:
    """PRD: un miembro ya en el máximo de su skill no gana nivel ni produce de más."""
    species = _species(main_skill="Energy for Everyone S")  # topa en 6
    prod = daily_production(
        species,
        _INGREDIENTS,
        level=60,
        skill_level=6,
        map_bonuses=_fav(species.berry, expert=True),
    )
    without_map = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    assert prod.effective_skill_level == 6
    # Same effective level -> same per-trigger skill output. Compare the per-trigger
    # amount, not the raw total: the main favorite's x0.9 speed still raises how often
    # the skill fires, which would confound a direct comparison of the totals.
    assert prod.skill_energy / prod.skill_triggers == pytest.approx(
        without_map.skill_energy / without_map.skill_triggers
    )


def test_without_the_main_favorite_the_effective_level_is_the_members_own() -> None:
    species = _species()
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=3)
    assert prod.effective_skill_level == 3


def test_the_berry_strength_bonus_gives_two_point_four_not_four_point_eight() -> None:
    # Sub-favorite (not main): isolates the strength multiplier, since the main
    # berry's x0.9 speed would also shift helps/day and skew the ratio under test.
    species = _species()
    base = daily_production(species, _INGREDIENTS, level=10)
    expert = daily_production(
        species,
        _INGREDIENTS,
        level=10,
        map_bonuses=MapBonuses(
            subs=frozenset({species.berry}),
            expert=True,
            weekly_bonus=WeeklyBonus.BERRY_STRENGTH,
        ),
    )
    ratio = expert.berry_strength / base.berry_strength
    assert 2.35 < ratio < 2.45


def test_the_ingredient_bonus_raises_ingredient_output() -> None:
    # Sub-favorite (not main): isolates the +1 ingredient bonus, since the main
    # berry's x0.9 speed would also shift helps/day and confound the observed rise.
    species = _species()
    base = daily_production(species, _INGREDIENTS, level=60)
    expert = daily_production(
        species,
        _INGREDIENTS,
        level=60,
        map_bonuses=MapBonuses(
            subs=frozenset({species.berry}),
            expert=True,
            weekly_bonus=WeeklyBonus.INGREDIENT,
        ),
    )
    base_total = sum(s.amount for s in base.ingredients)
    expert_total = sum(s.amount for s in expert.ingredients)
    # With a sub-favorite, helps/slot are unchanged: the only effect is +1 ingredient
    # per find in each unlocked slot. At level 60, 3 slots sum to 12, so total scales (12+3)/12.
    unlocked = max_ingredient_slots(60)
    diagonal_sum = 2 + 4 + 6
    expected_total = base_total * (diagonal_sum + unlocked) / diagonal_sum
    assert expert_total == pytest.approx(expected_total)


def test_the_ingredient_bonus_raises_output_when_inventory_fills() -> None:
    """Almost every real species fills its inventory before night ends; the
    synthetic species above (base_inventory=100_000) never does, so it never
    exercises the interaction between the +1 bonus and the inventory fill.
    """
    # Sub-favorite (not main): isolates the +1 ingredient bonus from the main
    # berry's x0.9 speed, same technique as the fixture above.
    species = _species(base_inventory=10, help_frequency_seconds=1800)
    base = daily_production(species, _INGREDIENTS, level=60)
    expert = daily_production(
        species,
        _INGREDIENTS,
        level=60,
        map_bonuses=MapBonuses(
            subs=frozenset({species.berry}),
            expert=True,
            weekly_bonus=WeeklyBonus.INGREDIENT,
        ),
    )
    # Sanity check: this fixture actually fills before the night ends (unlike the
    # one above), so it exercises the fill-hours interaction the bonus feeds into.
    assert base.inventory_fill_hours < 8.5
    assert expert.inventory_fill_hours < 8.5

    base_total = sum(s.amount for s in base.ingredients)
    expert_total = sum(s.amount for s in expert.ingredients)
    assert expert_total > base_total
    # The extra ingredient occupies inventory too, so it fills sooner.
    assert expert.inventory_fill_hours < base.inventory_fill_hours


def test_the_skill_trigger_bonus_raises_the_effective_skill_rate() -> None:
    species = _species(skill_percentage=5)
    base = daily_production(species, _INGREDIENTS, level=60)
    expert = daily_production(
        species,
        _INGREDIENTS,
        level=60,
        map_bonuses=_fav(species.berry, expert=True, weekly=WeeklyBonus.SKILL_TRIGGER),
    )
    assert expert.effective_skill_percentage > base.effective_skill_percentage
    assert expert.skill_triggers > base.skill_triggers


def test_a_neutral_map_leaves_production_identical() -> None:
    """Regresión: no pasar mapa (Box/Comparación) equivale a un ``MapBonuses()``
    explícito, que es el mapa neutro (sin favoritos, sin modo experto)."""
    species = _species()
    implicit = daily_production(species, _INGREDIENTS, level=60, skill_level=3)
    explicit = daily_production(
        species, _INGREDIENTS, level=60, skill_level=3, map_bonuses=MapBonuses()
    )
    assert implicit == explicit


# --- sub skills + naturaleza ---


def test_helping_speed_subskill_lowers_interval() -> None:
    # Sub skill activa (nivel >= 10, su slot está desbloqueado): baja el intervalo.
    base = daily_production(_species(help_frequency_seconds=8000), _INGREDIENTS, level=50)
    fast = daily_production(
        _species(help_frequency_seconds=8000), _INGREDIENTS, level=50,
        sub_skills=(SubSkill.HELPING_SPEED_M,),
    )
    assert fast.seconds_per_help < base.seconds_per_help


def test_teammates_helping_bonus_speeds_up_like_an_own_one() -> None:
    sp = _species(help_frequency_seconds=8000)
    own = daily_production(sp, _INGREDIENTS, level=50, sub_skills=(SubSkill.HELPING_BONUS,))
    from_team = daily_production(sp, _INGREDIENTS, level=50, team_helping_bonus=1)
    assert from_team.seconds_per_help == own.seconds_per_help


def test_teammates_helping_bonus_stacks_with_an_own_one() -> None:
    sp = _species(help_frequency_seconds=8000)
    own = daily_production(sp, _INGREDIENTS, level=50, sub_skills=(SubSkill.HELPING_BONUS,))
    both = daily_production(
        sp, _INGREDIENTS, level=50, sub_skills=(SubSkill.HELPING_BONUS,), team_helping_bonus=2
    )
    assert both.seconds_per_help == math.floor(
        8000 * (1 - FREQUENCY_REDUCTION_PER_LEVEL * 49) * (1 - 0.15) / MAX_ENERGY_BONUS
    )
    assert both.seconds_per_help < own.seconds_per_help


def test_speed_subskills_cap_at_35_percent() -> None:
    # HS M + HS S + own HB + 2 from the team = 0.36; only 0.35 counts.
    sp = _species(help_frequency_seconds=8000)
    capped = daily_production(
        sp, _INGREDIENTS, level=50,
        sub_skills=(SubSkill.HELPING_SPEED_M, SubSkill.HELPING_SPEED_S, SubSkill.HELPING_BONUS),
        team_helping_bonus=2,
    )
    beyond = daily_production(
        sp, _INGREDIENTS, level=50,
        sub_skills=(SubSkill.HELPING_SPEED_M, SubSkill.HELPING_SPEED_S, SubSkill.HELPING_BONUS),
        team_helping_bonus=4,
    )
    assert capped.seconds_per_help == math.floor(
        8000 * (1 - FREQUENCY_REDUCTION_PER_LEVEL * 49) * (1 - 0.35) / MAX_ENERGY_BONUS
    )
    assert beyond.seconds_per_help == capped.seconds_per_help


def test_nature_still_speeds_up_past_the_subskill_cap() -> None:
    sp = _species(help_frequency_seconds=8000)
    capped = daily_production(sp, _INGREDIENTS, level=50, team_helping_bonus=5)
    with_nature = daily_production(
        sp, _INGREDIENTS, level=50, nature=Nature.ADAMANT, team_helping_bonus=5
    )
    assert with_nature.seconds_per_help < capped.seconds_per_help


def test_locked_subskill_is_ignored() -> None:
    # A nivel 5 la 1ra sub skill (desbloquea a 10) no aplica: igual que sin sub skill.
    base = daily_production(_species(help_frequency_seconds=8000), _INGREDIENTS, level=5)
    locked = daily_production(
        _species(help_frequency_seconds=8000), _INGREDIENTS, level=5,
        sub_skills=(SubSkill.HELPING_SPEED_M,),
    )
    assert locked.seconds_per_help == base.seconds_per_help


def test_speed_of_help_nature_lowers_interval() -> None:
    # Adamant sube Speed of Help (+10%): freq * 0.90.
    prod = daily_production(
        _species(help_frequency_seconds=8000), _INGREDIENTS, level=1, nature=Nature.ADAMANT
    )
    assert prod.seconds_per_help == 3240  # floor(8000 * 0.90 / (2+2/9))


def test_speed_lowering_nature_raises_interval() -> None:
    # Modest BAJA Speed of Help: freq * 1.075 -> intervalo mayor (rama 'decreased').
    base = daily_production(_species(help_frequency_seconds=8000), _INGREDIENTS, level=1)
    slow = daily_production(
        _species(help_frequency_seconds=8000), _INGREDIENTS, level=1, nature=Nature.MODEST
    )
    assert slow.seconds_per_help == math.floor(8000 * 1.075 / BONUS)
    assert slow.seconds_per_help > base.seconds_per_help


def test_ingredient_lowering_nature_reduces_ingredient_percentage() -> None:
    # Adamant BAJA Ingredient Finding (×0.80) (rama 'decreased').
    prod = daily_production(
        _species(ingredient_percentage=20), _INGREDIENTS, level=60, nature=Nature.ADAMANT
    )
    assert prod.ingredient_percentage == pytest.approx(20 * 0.80)  # 16


def test_main_skill_chance_nature_scales_effective_skill() -> None:
    # _NATURE_SKILL en ambos sentidos: Calm SUBE Main Skill Chance (×1.20) y Naughty
    # la BAJA (×0.80). El factor entra antes del pity proc.
    base = daily_production(_species(skill_percentage=5), _INGREDIENTS, level=60)
    up = daily_production(_species(skill_percentage=5), _INGREDIENTS, level=60, nature=Nature.CALM)
    down = daily_production(
        _species(skill_percentage=5), _INGREDIENTS, level=60, nature=Nature.NAUGHTY
    )
    assert up.effective_skill_percentage == pytest.approx(_eff(0.05 * 1.20) * 100)
    assert down.effective_skill_percentage == pytest.approx(_eff(0.05 * 0.80) * 100)
    assert (
        down.effective_skill_percentage
        < base.effective_skill_percentage
        < up.effective_skill_percentage
    )


def test_ingredient_finder_subskills_boost_ingredient_percentage() -> None:
    prod = daily_production(
        _species(ingredient_percentage=20), _INGREDIENTS, level=60,
        sub_skills=(SubSkill.INGREDIENT_FINDER_M, SubSkill.INGREDIENT_FINDER_S),
    )
    assert prod.ingredient_percentage == pytest.approx(20 * (1 + 0.36 + 0.18))  # 30.8


def test_ingredient_finding_nature_boosts_ingredient_percentage() -> None:
    # Modest sube Ingredient Finding (+20%).
    prod = daily_production(
        _species(ingredient_percentage=20), _INGREDIENTS, level=60, nature=Nature.MODEST
    )
    assert prod.ingredient_percentage == pytest.approx(20 * 1.20)  # 24


def test_nature_compounds_over_subskills_not_summed() -> None:
    # Modest sube Ingredient Finding (×1.20), compuesto sobre Ingredient Finder M (+0.36):
    # base × 1.36 × 1.20 (NO base × (1 + 0.36 + 0.20)).
    prod = daily_production(
        _species(ingredient_percentage=20), _INGREDIENTS, level=60,
        nature=Nature.MODEST, sub_skills=(SubSkill.INGREDIENT_FINDER_M,),
    )
    assert prod.ingredient_percentage == pytest.approx(20 * 1.36 * 1.20)


def test_skill_trigger_subskill_boosts_effective_skill() -> None:
    prod = daily_production(
        _species(skill_percentage=5), _INGREDIENTS, level=60,
        sub_skills=(SubSkill.SKILL_TRIGGER_M,),
    )
    # base * (1 + 0.36) = 6.8%, y recién ahí el pity proc.
    assert prod.effective_skill_percentage == pytest.approx(_eff(0.05 * 1.36) * 100)


def test_berry_finding_adds_one_berry_per_help() -> None:
    base = daily_production(
        _species(specialty=Specialty.INGREDIENTS, base_inventory=100_000), _INGREDIENTS, level=60
    )
    with_bf = daily_production(
        _species(specialty=Specialty.INGREDIENTS, base_inventory=100_000), _INGREDIENTS, level=60,
        sub_skills=(SubSkill.BERRY_FINDING_S,),
    )
    # De 1 a 2 bayas por ayuda -> duplica (mismas ayudas, inventario alto sin overflow).
    assert with_bf.berry_amount == pytest.approx(base.berry_amount * 2)


def test_inventory_up_subskills_increase_inventory() -> None:
    prod = daily_production(
        _species(base_inventory=11), _INGREDIENTS, level=60,
        sub_skills=(SubSkill.INVENTORY_UP_M, SubSkill.INVENTORY_UP_S),
    )
    assert prod.inventory == 11 + 12 + 6


# --- Ingredient Draw S: ingredientes producidos por la main skill ---------------

_DRAW_INGREDIENTS = (I.GLOSSY_AVOCADO, I.SOFT_POTATO, I.PURE_OIL)


def test_skill_ingredients_empty_when_skill_does_not_draw() -> None:
    # La main skill por defecto ("Test Skill") no produce ingredientes.
    prod = daily_production(_species(), _INGREDIENTS, level=60)
    assert prod.skill_ingredients == ()


def test_ingredient_draw_s_produces_each_pool_ingredient() -> None:
    # Pool de 3 ingredientes distintos; cada disparo entrega amount(nivel)/3 de cada uno.
    species = _species(main_skill="Ingredient Draw S", ingredients=_DRAW_INGREDIENTS)
    prod = daily_production(species, _DRAW_INGREDIENTS, level=60, skill_level=7)

    assert [s.ingredient for s in prod.skill_ingredients] == list(_DRAW_INGREDIENTS)
    expected_each = prod.skill_triggers * 18 / 3  # nivel 7 -> 18 ingredientes por disparo
    for slot in prod.skill_ingredients:
        assert slot.amount == pytest.approx(expected_each)


def test_ingredient_draw_amount_scales_with_skill_level() -> None:
    species = _species(main_skill="Ingredient Draw S", ingredients=_DRAW_INGREDIENTS)
    lvl1 = daily_production(species, _DRAW_INGREDIENTS, level=60, skill_level=1)
    lvl7 = daily_production(species, _DRAW_INGREDIENTS, level=60, skill_level=7)
    # Mismos disparos (skill_level no afecta la frecuencia), 5 vs 18 por disparo.
    assert lvl1.skill_ingredients[0].amount == pytest.approx(lvl1.skill_triggers * 5 / 3)
    assert lvl7.skill_ingredients[0].amount == pytest.approx(lvl7.skill_triggers * 18 / 3)
    assert lvl1.skill_triggers == pytest.approx(lvl7.skill_triggers)


def test_ingredient_draw_default_skill_level_is_one() -> None:
    species = _species(main_skill="Ingredient Draw S", ingredients=_DRAW_INGREDIENTS)
    prod = daily_production(species, _DRAW_INGREDIENTS, level=60)  # skill_level por defecto = 1
    assert prod.skill_ingredients[0].amount == pytest.approx(prod.skill_triggers * 5 / 3)


def test_super_luck_draws_its_own_pool_and_also_yields_dream_shards() -> None:
    species = _species(main_skill="Ingredient Draw S (Super Luck)", ingredients=_DRAW_INGREDIENTS)
    prod = daily_production(species, _DRAW_INGREDIENTS, level=60, skill_level=3)
    assert [s.ingredient for s in prod.skill_ingredients] == [
        I.TASTY_MUSHROOM, I.BEAN_SAUSAGE, I.GREENGRASS_SOYBEANS, I.ROUSING_COFFEE,
    ]
    assert prod.skill_ingredients[0].amount == pytest.approx(prod.skill_triggers * 8 * 0.852 / 4)
    assert prod.skill_dream_shards == pytest.approx(
        prod.skill_triggers * (0.121 * 1030 + 0.027 * 5150)
    )


def test_hyper_cutter_draws_its_own_pool_with_occasional_doubles() -> None:
    species = _species(
        main_skill="Ingredient Draw S (Hyper Cutter)", ingredients=_DRAW_INGREDIENTS
    )
    prod = daily_production(species, _DRAW_INGREDIENTS, level=60, skill_level=3)
    assert [s.ingredient for s in prod.skill_ingredients] == [
        I.SOFT_POTATO, I.PURE_OIL, I.SNOOZY_TOMATO, I.GREENGRASS_CORN,
    ]
    assert prod.skill_ingredients[0].amount == pytest.approx(prod.skill_triggers * 8 * 1.164 / 4)
    assert prod.skill_dream_shards is None


def test_ingredient_draw_pool_dedupes_repeated_ingredients() -> None:
    # Si la especie repite un ingrediente, el pool lo cuenta una sola vez (reparte /2).
    dup = (I.SOFT_POTATO, I.SOFT_POTATO, I.PURE_OIL)
    species = _species(main_skill="Ingredient Draw S", ingredients=dup)
    prod = daily_production(species, dup, level=60, skill_level=7)
    assert [s.ingredient for s in prod.skill_ingredients] == [I.SOFT_POTATO, I.PURE_OIL]
    for slot in prod.skill_ingredients:
        assert slot.amount == pytest.approx(prod.skill_triggers * 18 / 2)


# --- Energy for Everyone S: energía restaurada al equipo por la skill -----------


def test_skill_energy_none_when_skill_does_not_restore_energy() -> None:
    prod = daily_production(_species(), _INGREDIENTS, level=60)
    assert prod.skill_energy is None


def test_energy_for_everyone_restores_per_trigger_amount() -> None:
    species = _species(main_skill="Energy for Everyone S", specialty=Specialty.SKILLS)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    # Nivel 6 -> 18 de energía a cada compañero por disparo.
    assert prod.skill_energy == pytest.approx(prod.skill_triggers * 18)


def test_energy_for_everyone_scales_with_skill_level() -> None:
    species = _species(main_skill="Energy for Everyone S", specialty=Specialty.SKILLS)
    lvl1 = daily_production(species, _INGREDIENTS, level=60, skill_level=1)
    lvl6 = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    assert lvl1.skill_energy == pytest.approx(lvl1.skill_triggers * 5)
    assert lvl6.skill_energy == pytest.approx(lvl6.skill_triggers * 18)


def test_energy_for_everyone_clamps_level_seven_to_six() -> None:
    species = _species(main_skill="Energy for Everyone S", specialty=Specialty.SKILLS)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_energy == pytest.approx(prod.skill_triggers * 18)  # tope nivel 6


def test_lunar_blessing_restores_its_own_smaller_amount() -> None:
    species = _species(
        main_skill="Energy for Everyone S (Lunar Blessing)", specialty=Specialty.SKILLS
    )
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    assert prod.skill_energy == pytest.approx(prod.skill_triggers * 11)


def test_energy_for_everyone_does_not_produce_skill_ingredients() -> None:
    species = _species(main_skill="Energy for Everyone S", specialty=Specialty.SKILLS)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    assert prod.skill_ingredients == ()


# --- Ingredient Magnet S: total de ingredientes al azar por la skill ------------


def test_skill_ingredient_total_none_when_skill_does_not_magnet() -> None:
    prod = daily_production(_species(), _INGREDIENTS, level=60)
    assert prod.skill_ingredient_total is None


def test_ingredient_magnet_total_is_triggers_times_amount() -> None:
    species = _species(main_skill="Ingredient Magnet S")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_ingredient_total == pytest.approx(prod.skill_triggers * 24)  # nivel 7 -> 24
    # Magnet no desglosa por ingrediente ni restaura energía.
    assert prod.skill_ingredients == ()
    assert prod.skill_energy is None


def test_ingredient_magnet_total_scales_with_skill_level() -> None:
    species = _species(main_skill="Ingredient Magnet S")
    lvl1 = daily_production(species, _INGREDIENTS, level=60, skill_level=1)
    lvl7 = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert lvl1.skill_ingredient_total == pytest.approx(lvl1.skill_triggers * 6)
    assert lvl7.skill_ingredient_total == pytest.approx(lvl7.skill_triggers * 24)


def test_present_gets_its_own_smaller_amount() -> None:
    species = _species(main_skill="Ingredient Magnet S (Present)")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_ingredient_total == pytest.approx(prod.skill_triggers * 17)


# --- Cooking Power-Up S: ingredientes extra de pote por la skill ---------------


def test_skill_cooking_none_when_skill_does_not_power_up_cooking() -> None:
    prod = daily_production(_species(), _INGREDIENTS, level=60)
    assert prod.skill_cooking_ingredients is None


def test_cooking_power_up_total_is_triggers_times_amount() -> None:
    species = _species(main_skill="Cooking Power-Up S")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_cooking_ingredients == pytest.approx(prod.skill_triggers * 31)  # nivel 7
    # No desglosa ingredientes, no restaura energía, no es magnet.
    assert prod.skill_ingredients == ()
    assert prod.skill_energy is None
    assert prod.skill_ingredient_total is None


def test_cooking_power_up_scales_with_skill_level() -> None:
    species = _species(main_skill="Cooking Power-Up S")
    lvl1 = daily_production(species, _INGREDIENTS, level=60, skill_level=1)
    lvl7 = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert lvl1.skill_cooking_ingredients == pytest.approx(lvl1.skill_triggers * 7)
    assert lvl7.skill_cooking_ingredients == pytest.approx(lvl7.skill_triggers * 31)


# --- Charge Strength S / M: fuerza por la skill --------------------------------


def test_skill_strength_none_when_not_charge_strength() -> None:
    assert daily_production(_species(), _INGREDIENTS, level=60).skill_strength is None


def test_charge_strength_s_total_is_triggers_times_fixed_amount() -> None:
    species = _species(main_skill="Charge Strength S")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_strength == pytest.approx(prod.skill_triggers * 3212)  # nivel 7 fijo
    # No mezcla con los otros mecanismos.
    assert prod.skill_ingredients == ()
    assert prod.skill_energy is None
    assert prod.skill_cooking_ingredients is None


def test_charge_strength_m_uses_m_table() -> None:
    species = _species(main_skill="Charge Strength M")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_strength == pytest.approx(prod.skill_triggers * 6858)


def test_charge_strength_random_total_uses_midpoint() -> None:
    species = _species(main_skill="Charge Strength S (Random)")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_strength == pytest.approx(prod.skill_triggers * 4015)  # mid de 1606..6424


def test_charge_strength_stockpile_uses_average_strength() -> None:
    species = _species(main_skill="Charge Strength S (Stockpile)")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_strength == pytest.approx(prod.skill_triggers * 4497)


def test_dream_shard_aura_sphere_yields_shards_and_strength() -> None:
    species = _species(main_skill="Dream Shard Magnet S (Aura Sphere)")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=8)
    assert prod.skill_dream_shards == pytest.approx(prod.skill_triggers * 2500)
    assert prod.skill_strength == pytest.approx(prod.skill_triggers * 2042)


def test_psystrike_yields_strength_only() -> None:
    species = _species(main_skill="Berry Zone (Psystrike)")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    assert prod.skill_strength == pytest.approx(prod.skill_triggers * 7274)
    assert prod.skill_berry_amount is None


def test_bulk_up_yields_random_ingredients_and_extra_tasty() -> None:
    species = _species(main_skill="Cooking Assist S (Bulk Up)")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_ingredient_total == pytest.approx(prod.skill_triggers * 24)
    assert prod.skill_tasty_chance == pytest.approx(prod.skill_triggers * 5)
    assert prod.skill_cooking_ingredients is None


def test_cooking_power_up_extra_tasty_adds_pot_and_extra_tasty() -> None:
    species = _species(main_skill="Cooking Power-Up S (Extra Tasty)")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_cooking_ingredients == pytest.approx(prod.skill_triggers * 31)
    assert prod.skill_tasty_chance == pytest.approx(prod.skill_triggers * 5)


# --- Charge Energy S: energía al propio Pokémon --------------------------------


def test_skill_self_energy_none_when_not_charge_energy() -> None:
    assert daily_production(_species(), _INGREDIENTS, level=60).skill_self_energy is None


def test_charge_energy_total_is_triggers_times_amount() -> None:
    species = _species(main_skill="Charge Energy S")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    assert prod.skill_self_energy == pytest.approx(prod.skill_triggers * 43)  # nivel 6
    # No se cruza con la energía al equipo (E4E) ni con los otros mecanismos.
    assert prod.skill_energy is None
    assert prod.skill_strength is None


def test_charge_energy_clamps_level_seven_to_six() -> None:
    species = _species(main_skill="Charge Energy S")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_self_energy == pytest.approx(prod.skill_triggers * 43)


# --- Dream Shard Magnet S: fragmentos de sueño por la skill --------------------


def test_skill_dream_shards_none_when_not_dream_shard() -> None:
    assert daily_production(_species(), _INGREDIENTS, level=60).skill_dream_shards is None


def test_dream_shard_fixed_total_is_triggers_times_amount() -> None:
    species = _species(main_skill="Dream Shard Magnet S")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=8)
    assert prod.skill_dream_shards == pytest.approx(prod.skill_triggers * 2500)  # nivel 8


def test_dream_shard_random_total_uses_midpoint() -> None:
    species = _species(main_skill="Dream Shard Magnet S (Random)")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=8)
    assert prod.skill_dream_shards == pytest.approx(prod.skill_triggers * 2875)  # mid 1150..4600


# --- Tasty Chance S: aumento de Extra Tasty (% acumulado, sin tope) ------------


def test_skill_tasty_chance_none_when_not_tasty_chance() -> None:
    assert daily_production(_species(), _INGREDIENTS, level=60).skill_tasty_chance is None


def test_tasty_chance_accumulates_with_triggers() -> None:
    species = _species(main_skill="Tasty Chance S", skill_percentage=2)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    assert prod.skill_tasty_chance == pytest.approx(prod.skill_triggers * 10)


def test_tasty_chance_not_capped() -> None:
    # Muchos disparos (skill % alto): el acumulado pasa de 70% sin acotar.
    species = _species(main_skill="Tasty Chance S", skill_percentage=80)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    assert prod.skill_tasty_chance == pytest.approx(prod.skill_triggers * 10)
    assert prod.skill_tasty_chance > 70


# --- Extra Helpful S: multiplicador de ayuda total del día --------------------


def test_skill_extra_helpful_none_when_not_extra_helpful() -> None:
    assert daily_production(_species(), _INGREDIENTS, level=60).skill_extra_helpful is None


def test_extra_helpful_total_is_triggers_times_multiplier() -> None:
    species = _species(main_skill="Extra Helpful S")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_extra_helpful == pytest.approx(prod.skill_triggers * 12)  # nivel 7 -> ×12


# --- Energizing Cheer S: energía a un compañero al azar -----------------------


def test_skill_random_energy_none_when_not_energizing_cheer() -> None:
    assert daily_production(_species(), _INGREDIENTS, level=60).skill_random_energy is None


def test_energizing_cheer_total_is_triggers_times_amount() -> None:
    species = _species(main_skill="Energizing Cheer S", specialty=Specialty.SKILLS)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    assert prod.skill_random_energy == pytest.approx(prod.skill_triggers * 50)  # nivel 6
    # No es energía al equipo entero (E4E) ni al usuario (Charge Energy).
    assert prod.skill_energy is None
    assert prod.skill_self_energy is None


def test_heal_pulse_total_counts_both_teammates() -> None:
    species = _species(main_skill="Energizing Cheer S (Heal Pulse)", specialty=Specialty.SKILLS)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    assert prod.skill_random_energy == pytest.approx(prod.skill_triggers * 2 * 22)


def test_nuzzle_restores_its_own_smaller_amount() -> None:
    species = _species(main_skill="Energizing Cheer S (Nuzzle)", specialty=Specialty.SKILLS)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    assert prod.skill_random_energy == pytest.approx(prod.skill_triggers * 35)


# --- Plusle / Minun: tablas propias + bonus de sinergia (condición siempre dada) ---


def test_magnet_plus_total_is_base_only_bonus_in_skill_ingredients() -> None:
    # _species se llama "Tester": el total al azar usa la base (18 a nivel 7) y, al no
    # ser una especie conocida, no se le asigna ingrediente de bonus.
    species = _species(main_skill="Ingredient Magnet S (Plus)", specialty=Specialty.SKILLS)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.skill_ingredient_total == pytest.approx(prod.skill_triggers * 18)
    assert prod.skill_ingredients == ()  # sin especie conocida, no hay bonus


def test_magnet_plus_bonus_ingredient_goes_to_skill_ingredients() -> None:
    # Especie conocida (Plusle): el bonus específico (café) va a skill_ingredients,
    # que es lo que el front muestra en la sección Ingredientes.
    plusle = Species(
        "Plusle", 311, Specialty.SKILLS, Berry.GREPA, SleepType.SNOOZING,
        "Ingredient Magnet S (Plus)",
        (I.ROUSING_COFFEE, I.LARGE_LEEK, I.MOOMOO_MILK),
        3200, 23.9, 6.4, ((1,), (2, 1), (4, 2, 3)), 17, 0, 0,
    )
    prod = daily_production(
        plusle, (I.ROUSING_COFFEE, I.LARGE_LEEK, I.MOOMOO_MILK), level=60, skill_level=7
    )
    assert prod.skill_ingredient_total == pytest.approx(prod.skill_triggers * 18)
    assert len(prod.skill_ingredients) == 1
    bonus = prod.skill_ingredients[0]
    assert bonus.ingredient is I.ROUSING_COFFEE
    assert bonus.amount == pytest.approx(prod.skill_triggers * 12)


def test_cooking_minus_pot_and_random_energy() -> None:
    species = _species(main_skill="Cooking Power-Up S (Minus)", specialty=Specialty.SKILLS)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    # Pote con la tabla propia (24 a nivel 7), no la regular.
    assert prod.skill_cooking_ingredients == pytest.approx(prod.skill_triggers * 24)
    # Bonus: energía a un compañero al azar (35 a nivel 7).
    assert prod.skill_random_energy == pytest.approx(prod.skill_triggers * 35)


def test_good_camp_ticket_speeds_up_helps() -> None:
    # The ÷1.2 applies INSIDE the floor (before truncating), not on the truncated integer.
    # hf=3750: hf/BONUS=1687.5 (not an integer), so:
    #   inside  = floor(3750 / 1.2 / BONUS) = floor(1406.25) = 1406
    #   outside = floor(floor(3750 / BONUS) / 1.2) = floor(1687 / 1.2) = floor(1405.8) = 1405
    # → los dos resultados difieren; solo el modelo correcto (inside) pasa el assert.
    HF = 3750
    without = daily_production(_species(help_frequency_seconds=HF), _INGREDIENTS, level=1)
    with_gct = daily_production(
        _species(help_frequency_seconds=HF), _INGREDIENTS, level=1,
        good_camp_ticket=True,
    )
    expected_inside = math.floor(HF / 1.2 / BONUS)
    wrong_outside = math.floor(math.floor(HF / BONUS) / 1.2)
    assert expected_inside != wrong_outside, "la elección de HF debe distinguir inside/outside"
    assert with_gct.seconds_per_help == expected_inside
    assert with_gct.helps_per_day > without.helps_per_day


def test_good_camp_ticket_raises_inventory_by_20_percent_rounded() -> None:
    # round(62 * 1.2) = round(74.4) = 74.
    prod = daily_production(
        _species(base_inventory=62), _INGREDIENTS, level=60,
        good_camp_ticket=True,
    )
    assert prod.inventory == 74


def test_good_camp_ticket_inventory_applies_over_total() -> None:
    # El ×1.2 va sobre el total (base + Inventory Up + evoluciones), no solo la base.
    # base 11 + INVENTORY_UP_M(12) + INVENTORY_UP_S(6) = 29 → round(29 * 1.2) = round(34.8) = 35.
    prod = daily_production(
        _species(base_inventory=11), _INGREDIENTS, level=60,
        sub_skills=(SubSkill.INVENTORY_UP_M, SubSkill.INVENTORY_UP_S),
        good_camp_ticket=True,
    )
    assert prod.inventory == 35


def test_no_good_camp_ticket_leaves_values_unchanged() -> None:
    # Sin GCT (default) los valores son idénticos al cálculo actual.
    default = daily_production(_species(base_inventory=50), _INGREDIENTS, level=30)
    explicit_off = daily_production(
        _species(base_inventory=50), _INGREDIENTS, level=30,
        good_camp_ticket=False,
    )
    assert default.seconds_per_help == explicit_off.seconds_per_help
    assert default.inventory == explicit_off.inventory == 50


# --- scale_daily: factory auxiliar y tests -------------------------------------

_I = Ingredient  # alias local


def _daily(
    *,
    berry_amount: float = 10.0,
    berry_strength: float = 100.0,
    ingredients: tuple[SlotProduction, ...] = (),
    skill_triggers: float = 2.0,
    skill_strength: float | None = None,
    skill_energy: float | None = None,
    skill_tasty_chance: float | None = None,
    effective_skill_level: int = 4,
) -> DailyProduction:
    return DailyProduction(
        helps_per_day=50.0,
        seconds_per_help=3000,
        berry=Berry.BELUE,
        berry_amount=berry_amount,
        berry_strength=berry_strength,
        berry_percentage=80.0,
        ingredient_percentage=20.0,
        skill_percentage=5.0,
        effective_skill_percentage=6.0,
        ingredients=ingredients,
        skill_triggers=skill_triggers,
        skill_ingredients=(),
        skill_energy=skill_energy,
        skill_ingredient_total=None,
        skill_cooking_ingredients=None,
        skill_strength=skill_strength,
        skill_self_energy=None,
        skill_dream_shards=None,
        skill_tasty_chance=skill_tasty_chance,
        skill_extra_helpful=None,
        skill_random_energy=None,
        sleep_sessions=(),
        inventory=100,
        inventory_fill_hours=5.0,
        effective_skill_level=effective_skill_level,
        skill_level_bonus=0,
    )


def test_scale_daily_identity_when_weight_is_one() -> None:
    d = _daily(berry_amount=10.0, skill_strength=50.0)
    assert scale_daily(d, 1.0) == d


def test_scale_daily_halves_extensive_fields() -> None:
    d = _daily(
        berry_amount=10.0,
        berry_strength=100.0,
        ingredients=(SlotProduction(_I.HONEY, 8.0),),
        skill_triggers=4.0,
        skill_strength=20.0,
        skill_energy=6.0,
    )
    s = scale_daily(d, 0.5)
    assert s.berry_amount == 5.0
    assert s.berry_strength == 50.0
    assert s.ingredients == (SlotProduction(_I.HONEY, 4.0),)
    assert s.skill_triggers == 2.0
    assert s.skill_strength == 10.0
    assert s.skill_energy == 3.0
    assert s.helps_per_day == d.helps_per_day * 0.5


def test_scale_daily_keeps_intensive_fields() -> None:
    d = _daily()
    s = scale_daily(d, 0.5)
    assert s.berry_percentage == d.berry_percentage
    assert s.seconds_per_help == d.seconds_per_help
    assert s.inventory == d.inventory
    assert s.sleep_sessions == d.sleep_sessions
    assert s.effective_skill_level == d.effective_skill_level


def test_scale_daily_leaves_none_skill_fields_none() -> None:
    d = _daily(skill_strength=None, skill_energy=None)
    s = scale_daily(d, 0.5)
    assert s.skill_strength is None
    assert s.skill_energy is None


def _ev(*effects: EventEffect) -> EventBonus:
    return EventBonus(tuple(effects))


def test_neutral_event_changes_nothing() -> None:
    sp = _species(ingredient_percentage=30, base_inventory=20)
    assert daily_production(sp, _INGREDIENTS, level=60, event=NO_EVENT) == daily_production(
        sp, _INGREDIENTS, level=60
    )


def test_extra_ingredient_per_help_in_scope_only() -> None:
    ing = _species(specialty=Specialty.INGREDIENTS, ingredient_percentage=30)
    base = daily_production(ing, _INGREDIENTS, level=60)
    event = _ev(EventEffect(K.EXTRA_INGREDIENTS, 1, EventScope(specialty=Specialty.INGREDIENTS)))
    boosted = daily_production(ing, _INGREDIENTS, level=60, event=event)
    assert sum(s.amount for s in boosted.ingredients) > sum(s.amount for s in base.ingredients)

    berry = _species(specialty=Specialty.BERRIES, ingredient_percentage=30)
    assert daily_production(berry, _INGREDIENTS, level=60, event=event) == daily_production(
        berry, _INGREDIENTS, level=60
    )


def test_extra_ingredient_fills_inventory_sooner() -> None:
    sp = _species(ingredient_percentage=30, base_inventory=20)
    base = daily_production(sp, _INGREDIENTS, level=60)
    boosted = daily_production(
        sp, _INGREDIENTS, level=60, event=_ev(EventEffect(K.EXTRA_INGREDIENTS, 1))
    )
    assert base.inventory_fill_hours < 8.5  # it really fills at night
    assert boosted.inventory_fill_hours < base.inventory_fill_hours


def test_extra_berries_per_help() -> None:
    sp = _species()
    base = daily_production(sp, _INGREDIENTS, level=60)
    boosted = daily_production(
        sp, _INGREDIENTS, level=60, event=_ev(EventEffect(K.EXTRA_BERRIES, 1))
    )
    # Non-berry specialist: 1 berry/help -> 2 berries/help (high inventory, no overflow).
    assert boosted.berry_amount == pytest.approx(2 * base.berry_amount)


def test_skill_trigger_factor_in_scope() -> None:
    sp = _species(skill_percentage=5)  # ORAN -> Water; non-Skills pity (78)
    base = daily_production(sp, _INGREDIENTS, level=60)
    water = daily_production(
        sp,
        _INGREDIENTS,
        level=60,
        event=_ev(EventEffect(K.SKILL_TRIGGER, 1.5, EventScope(type=Type.WATER))),
    )
    psychic = daily_production(
        sp,
        _INGREDIENTS,
        level=60,
        event=_ev(EventEffect(K.SKILL_TRIGGER, 1.5, EventScope(type=Type.PSYCHIC))),
    )
    assert water.effective_skill_percentage == pytest.approx(100 * _eff(0.05 * 1.5))
    assert water.skill_triggers > base.skill_triggers
    assert psychic == base


def test_stacked_skill_trigger_factors_keep_the_rate_bounded() -> None:
    sp = _species(skill_percentage=20)
    one = daily_production(
        sp, _INGREDIENTS, level=60, event=_ev(EventEffect(K.SKILL_TRIGGER, 3.0))
    )
    stacked = daily_production(
        sp,
        _INGREDIENTS,
        level=60,
        event=_ev(*(EventEffect(K.SKILL_TRIGGER, 3.0) for _ in range(3))),
    )
    assert stacked.skill_triggers >= one.skill_triggers
    assert 0 <= stacked.skill_triggers <= stacked.helps_per_day


def test_skill_trigger_keeps_night_cap() -> None:
    event = _ev(EventEffect(K.SKILL_TRIGGER, 3.0))
    plain = daily_production(_species(skill_percentage=5), _INGREDIENTS, level=60, event=event)
    assert len(plain.sleep_sessions[0].skill_chances) == 1  # cap 1 for non-Skills
    skills = _species(specialty=Specialty.SKILLS, skill_percentage=30)
    prod = daily_production(skills, _INGREDIENTS, level=60, event=event)
    assert len(prod.sleep_sessions[0].skill_chances) == 2
    assert sum(prod.sleep_sessions[0].skill_chances) <= 2


def test_event_skill_trigger_stacks_with_expert_weekly() -> None:
    sp = _species(skill_percentage=5)
    expert = MapBonuses(
        subs=frozenset({Berry.ORAN}), expert=True, weekly_bonus=WeeklyBonus.SKILL_TRIGGER
    )
    both = daily_production(
        sp,
        _INGREDIENTS,
        level=60,
        map_bonuses=expert,
        event=_ev(EventEffect(K.SKILL_TRIGGER, 1.5)),
    )
    assert both.effective_skill_percentage == pytest.approx(100 * _eff(0.05 * 1.25 * 1.5))


def test_skill_level_bonus_caps_at_max() -> None:
    sp = _species(main_skill="Ingredient Draw S")
    prod = daily_production(
        sp, _INGREDIENTS, level=60, skill_level=6, event=_ev(EventEffect(K.SKILL_LEVEL, 5))
    )
    assert prod.effective_skill_level == 7


def test_the_skill_level_bonus_is_reported_before_the_cap() -> None:
    """The UI shows a capped bonus as "Lv. 6 → 7 MAX", so it needs the bonus itself."""
    sp = _species(main_skill="Ingredient Draw S")
    prod = daily_production(
        sp, _INGREDIENTS, level=60, skill_level=6, event=_ev(EventEffect(K.SKILL_LEVEL, 5))
    )
    assert prod.skill_level_bonus == 5


def test_the_skill_level_bonus_adds_the_main_favorite_and_the_event() -> None:
    species = _species()
    prod = daily_production(
        species,
        _INGREDIENTS,
        level=60,
        skill_level=3,
        map_bonuses=_fav(species.berry, expert=True),
        event=_ev(EventEffect(K.SKILL_LEVEL, 2)),
    )
    assert prod.skill_level_bonus == 3


def test_without_a_bonus_the_skill_level_bonus_is_zero() -> None:
    prod = daily_production(_species(), _INGREDIENTS, level=60, skill_level=3)
    assert prod.skill_level_bonus == 0


def test_skill_ingredients_factor() -> None:
    sp = _species(main_skill="Ingredient Draw S", skill_percentage=20)
    base = daily_production(sp, _INGREDIENTS, level=60, skill_level=3)
    boosted = daily_production(
        sp,
        _INGREDIENTS,
        level=60,
        skill_level=3,
        event=_ev(EventEffect(K.SKILL_INGREDIENTS, 1.5)),
    )
    assert sum(s.amount for s in boosted.skill_ingredients) == pytest.approx(
        1.5 * sum(s.amount for s in base.skill_ingredients)
    )
    other = _species(main_skill="Test Skill")
    assert daily_production(
        other, _INGREDIENTS, level=60, event=_ev(EventEffect(K.SKILL_INGREDIENTS, 1.5))
    ) == daily_production(other, _INGREDIENTS, level=60)


def test_carry_limit_adds_before_ticket() -> None:
    sp = _species(base_inventory=20)
    prod = daily_production(
        sp,
        _INGREDIENTS,
        level=60,
        good_camp_ticket=True,
        event=_ev(EventEffect(K.CARRY_LIMIT, 10)),
    )
    assert prod.inventory == round((20 + 10) * 1.2)


def test_event_stacks_with_expert_weekly_bonus() -> None:
    sp = _species(ingredient_percentage=30)  # ORAN berry
    expert = MapBonuses(
        subs=frozenset({Berry.ORAN}), expert=True, weekly_bonus=WeeklyBonus.INGREDIENT
    )
    only_map = daily_production(sp, _INGREDIENTS, level=60, map_bonuses=expert)
    both = daily_production(
        sp,
        _INGREDIENTS,
        level=60,
        map_bonuses=expert,
        event=_ev(EventEffect(K.EXTRA_INGREDIENTS, 1)),
    )
    plain = daily_production(sp, _INGREDIENTS, level=60)
    per_extra = sum(s.amount for s in only_map.ingredients) - sum(
        s.amount for s in plain.ingredients
    )
    assert sum(s.amount for s in both.ingredients) == pytest.approx(
        sum(s.amount for s in plain.ingredients) + 2 * per_extra
    )


def test_magnet_total_multiplied_once() -> None:
    sp = _species(main_skill="Ingredient Magnet S", skill_percentage=20)
    event = _ev(EventEffect(K.SKILL_INGREDIENTS, 1.5))
    base = daily_production(sp, _INGREDIENTS, level=60, skill_level=3)
    boosted = daily_production(sp, _INGREDIENTS, level=60, skill_level=3, event=event)
    assert base.skill_ingredient_total is not None
    assert boosted.skill_ingredient_total == pytest.approx(1.5 * base.skill_ingredient_total)


def test_cooking_assist_ingredients_multiplied_but_not_its_tasty_chance() -> None:
    sp = _species(main_skill="Cooking Assist S (Bulk Up)", skill_percentage=20)
    event = _ev(EventEffect(K.SKILL_INGREDIENTS, 1.5))
    base = daily_production(sp, _INGREDIENTS, level=60, skill_level=3)
    boosted = daily_production(sp, _INGREDIENTS, level=60, skill_level=3, event=event)
    assert base.skill_ingredient_total is not None
    assert boosted.skill_ingredient_total == pytest.approx(1.5 * base.skill_ingredient_total)
    assert boosted.skill_tasty_chance == pytest.approx(base.skill_tasty_chance)


def test_magnet_plus_total_and_bonus_ingredient_multiplied_once() -> None:
    sp = dataclasses.replace(
        _species(main_skill="Ingredient Magnet S (Plus)", skill_percentage=20), name="Plusle"
    )
    event = _ev(EventEffect(K.SKILL_INGREDIENTS, 1.5))
    base = daily_production(sp, _INGREDIENTS, level=60, skill_level=3)
    boosted = daily_production(sp, _INGREDIENTS, level=60, skill_level=3, event=event)
    assert base.skill_ingredient_total is not None
    assert len(base.skill_ingredients) == 1  # the fixed bonus ingredient
    assert boosted.skill_ingredient_total == pytest.approx(1.5 * base.skill_ingredient_total)
    assert boosted.skill_ingredients[0].ingredient == base.skill_ingredients[0].ingredient
    assert boosted.skill_ingredients[0].amount == pytest.approx(
        1.5 * base.skill_ingredients[0].amount
    )


def test_extra_berries_apply_to_night_overflow() -> None:
    # No ingredients: every help is a berry, so the whole day's helps count.
    sp = _species(ingredient_percentage=0, base_inventory=20)
    base = daily_production(sp, _INGREDIENTS, level=60)
    boosted = daily_production(
        sp, _INGREDIENTS, level=60, event=_ev(EventEffect(K.EXTRA_BERRIES, 1))
    )
    assert base.inventory_fill_hours < 8.5  # overflow happens
    # 2 berries on every help, overflow included; ignoring overflow would fall short.
    assert boosted.berry_amount == pytest.approx(2 * base.berry_amount)
    assert boosted.berry_amount > base.berry_amount


def _burster(main_skill: str = "Berry Burst", berry: Berry = Berry.DURIN) -> Species:
    return dataclasses.replace(
        _species(main_skill=main_skill, specialty=Specialty.SKILLS), berry=berry
    )


def test_berry_burst_adds_own_berries_to_berry_amount_and_strength() -> None:
    plain = daily_production(_burster("Test Skill"), _INGREDIENTS, level=30, skill_level=1)
    prod = daily_production(_burster(), _INGREDIENTS, level=30, skill_level=1)
    # Lv30 Durin is worth 61 per berry; level 1 gets 11 own berries per trigger.
    assert prod.skill_berry_amount == pytest.approx(prod.skill_triggers * 11)
    assert prod.skill_berry_strength == pytest.approx(prod.skill_berry_amount * 61)
    assert prod.berry_amount == pytest.approx(plain.berry_amount + prod.skill_berry_amount)
    assert prod.berry_strength == pytest.approx(prod.berry_amount * 61)
    assert prod.skill_berries_per_teammate == pytest.approx(prod.skill_triggers * 1)
    assert prod.teammate_berries == ()
    assert prod.skill_strength is None  # not a strength skill


def test_berry_burst_own_berries_get_the_favorite_multiplier() -> None:
    prod = daily_production(
        _burster(), _INGREDIENTS, level=30, skill_level=1,
        map_bonuses=MapBonuses(subs=frozenset({Berry.DURIN})),
    )
    assert prod.skill_berry_strength == pytest.approx(prod.skill_berry_amount * 122)


def test_disguise_adds_great_success_to_both_halves() -> None:
    prod = daily_production(
        _burster("Berry Burst (Disguise)"), _INGREDIENTS, level=30, skill_level=1
    )
    t = prod.skill_triggers
    effective = t + 2 * (1 - 0.815**t)
    assert prod.skill_berry_amount == pytest.approx(effective * 8)
    assert prod.skill_berries_per_teammate == pytest.approx(effective * 1)


def test_draco_meteor_reads_the_team_context() -> None:
    latios = _burster("Berry Burst (Draco Meteor)", Berry.YACHE)
    alone = daily_production(latios, _INGREDIENTS, level=30, skill_level=1)
    paired = daily_production(
        latios, _INGREDIENTS, level=30, skill_level=1,
        team_context=TeamContext(same_berry_species=2, latias=True),
    )
    assert alone.skill_berry_amount == pytest.approx(alone.skill_triggers * 12)
    assert paired.skill_berry_amount == pytest.approx(paired.skill_triggers * 16)


def test_lunar_blessing_yields_energy_and_berries() -> None:
    cresselia = _burster("Energy for Everyone S (Lunar Blessing)", Berry.MAGO)
    prod = daily_production(
        cresselia, _INGREDIENTS, level=30, skill_level=6,
        team_context=TeamContext(same_berry_species=2),
    )
    t = prod.skill_triggers
    assert prod.skill_energy == pytest.approx(t * 11)
    assert prod.skill_berry_amount == pytest.approx(t * 29)
    assert prod.skill_berries_per_teammate == pytest.approx(t * 2)


def test_event_skill_level_caps_berry_burst_at_6() -> None:
    boosted = daily_production(
        _burster(), _INGREDIENTS, level=30, skill_level=6,
        event=EventBonus((EventEffect(K.SKILL_LEVEL, 5, EventScope()),)),
    )
    assert boosted.effective_skill_level == 6
    assert boosted.skill_berry_amount == pytest.approx(boosted.skill_triggers * 30)


def test_non_burster_has_no_berry_burst_fields() -> None:
    prod = daily_production(_species(), _INGREDIENTS, level=30)
    assert prod.skill_berry_amount is None
    assert prod.skill_berry_strength is None
    assert prod.skill_berries_per_teammate is None
    assert prod.teammate_berries == ()


def test_scale_daily_scales_berry_burst_fields() -> None:
    prod = dataclasses.replace(
        daily_production(_burster(), _INGREDIENTS, level=30, skill_level=1),
        teammate_berries=(BerryYield(Berry.GREPA, 10.0, 540.0),),
    )
    half = scale_daily(prod, 0.5)
    assert half.skill_berry_amount == pytest.approx(prod.skill_berry_amount * 0.5)
    assert half.skill_berry_strength == pytest.approx(prod.skill_berry_strength * 0.5)
    assert half.skill_berries_per_teammate == pytest.approx(
        prod.skill_berries_per_teammate * 0.5
    )
    assert half.teammate_berries == (BerryYield(Berry.GREPA, 5.0, 270.0),)


# --- Help yield: what one normal help brings (extra helps from teammates' skills) ---


def test_help_yield_is_one_normal_help() -> None:
    # Level 1: only the first slot (2 Honey) is open; 20% ingredients, 80% one berry.
    prod = daily_production(_species(), _INGREDIENTS, level=1)
    y = prod.help_yield
    assert y.berries == pytest.approx(0.8)
    assert y.berry_strength == pytest.approx(0.8 * prod.berry_strength / prod.berry_amount)
    assert y.ingredients == (SlotProduction(I.HONEY, pytest.approx(0.2 * 2)),)


def test_help_yield_splits_ingredients_across_open_slots() -> None:
    prod = daily_production(_species(), _INGREDIENTS, level=60)
    # Three open slots (2 / 4 / 6), each one a third of the 20% ingredient helps.
    assert [s.amount for s in prod.help_yield.ingredients] == pytest.approx(
        [0.2 / 3 * 2, 0.2 / 3 * 4, 0.2 / 3 * 6]
    )


def test_help_yield_is_not_scaled_by_weight() -> None:
    prod = daily_production(_species(), _INGREDIENTS, level=60)
    assert scale_daily(prod, 0.5).help_yield == prod.help_yield


# --- Help grants: helps a skill gives team members, per target ------------------


def test_no_help_grant_for_skills_that_dont_grant_helps() -> None:
    assert daily_production(_species(), _INGREDIENTS, level=60).help_grant is None


def test_extra_helpful_grant_is_its_daily_helps_to_one_member() -> None:
    species = _species(main_skill="Extra Helpful S")
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.help_grant == HelpGrant(pytest.approx(prod.skill_triggers * 12), 1)


def test_helper_boost_grant_reads_the_team_context() -> None:
    species = _species(main_skill="Helper Boost", specialty=Specialty.SKILLS)
    alone = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    paired = daily_production(
        species, _INGREDIENTS, level=60, skill_level=6,
        team_context=TeamContext(same_berry_species=3),
    )
    assert alone.help_grant == HelpGrant(pytest.approx(alone.skill_triggers * 5), 5)
    assert paired.help_grant == HelpGrant(pytest.approx(paired.skill_triggers * 8), 5)


def test_heal_pulse_grant_goes_to_two_members() -> None:
    species = _species(main_skill="Energizing Cheer S (Heal Pulse)", specialty=Specialty.SKILLS)
    prod = daily_production(
        species, _INGREDIENTS, level=60, skill_level=6, team_context=TeamContext(latios=True)
    )
    assert prod.help_grant == HelpGrant(pytest.approx(prod.skill_triggers * 7), 2)


def test_help_grant_is_scaled_by_weight() -> None:
    prod = daily_production(_species(main_skill="Extra Helpful S"), _INGREDIENTS, level=60)
    assert prod.help_grant is not None
    half = scale_daily(prod, 0.5).help_grant
    assert half == HelpGrant(pytest.approx(prod.help_grant.per_target * 0.5), 1)


def test_skillful_help_grants_helps_and_skill_only_rolls() -> None:
    species = _species(main_skill="Skillful Help S", specialty=Specialty.SKILLS)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=7)
    assert prod.help_grant == HelpGrant(pytest.approx(prod.skill_triggers * 7), 1)
    assert prod.skill_extra_helpful == pytest.approx(prod.skill_triggers * 7)
    assert prod.activation_bonus == ActivationBonusGrant(pytest.approx(prod.skill_triggers), 6)
    assert prod.skill_activation_rolls == pytest.approx(prod.skill_triggers * 6)


def test_activation_bonus_is_scaled_by_weight() -> None:
    species = _species(main_skill="Skillful Help S", specialty=Specialty.SKILLS)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=1)
    half = scale_daily(prod, 0.5)
    assert half.activation_bonus == ActivationBonusGrant(pytest.approx(prod.skill_triggers / 2), 1)
    assert half.skill_activation_rolls == pytest.approx(prod.skill_triggers / 2)
    assert half.skill_rate_per_help == prod.skill_rate_per_help  # intensive


def test_skill_rate_per_help_is_the_rate_before_the_pity_proc() -> None:
    species = _species(main_skill="Skillful Help S", specialty=Specialty.SKILLS)
    prod = daily_production(species, _INGREDIENTS, level=60)
    assert prod.skill_rate_per_help == pytest.approx(species.skill_percentage / 100)
    assert daily_production(_species(), _INGREDIENTS, level=60).activation_bonus is None


def test_moonlight_also_shares_energy_with_a_teammate() -> None:
    species = _species(main_skill="Charge Energy S (Moonlight)", specialty=Specialty.SKILLS)
    prod = daily_production(species, _INGREDIENTS, level=60, skill_level=6)
    assert prod.skill_self_energy == pytest.approx(prod.skill_triggers * 43)
    assert prod.skill_random_energy == pytest.approx(prod.skill_triggers * 0.5 * 22.8)


def test_bad_dreams_drain_is_triggers_times_its_energy() -> None:
    species = _species(main_skill="Charge Strength M (Bad Dreams)")
    prod = daily_production(species, _INGREDIENTS, level=60)
    assert prod.skill_energy_drain == pytest.approx(prod.skill_triggers * 12)
    assert prod.skill_energy is None
    assert scale_daily(prod, 0.5).skill_energy_drain == pytest.approx(prod.skill_energy_drain * 0.5)


def test_other_skills_drain_no_energy() -> None:
    prod = daily_production(_species(main_skill="Charge Strength M"), _INGREDIENTS, level=60)
    assert prod.skill_energy_drain is None


# --- Items: candy (Present) and Berry Juice -------------------------------------


def test_present_candy_is_triggers_times_expected_candy() -> None:
    species = _species(main_skill="Ingredient Magnet S (Present)")
    prod = daily_production(species, _INGREDIENTS, level=60)
    assert prod.skill_candy == pytest.approx(prod.skill_triggers * 4 / 3)
    assert prod.skill_berry_juice is None


def test_berry_juice_is_triggers_times_its_chance() -> None:
    species = _species(main_skill="Energy for Everyone S (Berry Juice)")
    prod = daily_production(species, _INGREDIENTS, level=60)
    assert prod.skill_berry_juice == pytest.approx(prod.skill_triggers * 0.185)
    assert prod.skill_candy is None
    assert scale_daily(prod, 0.5).skill_berry_juice == pytest.approx(prod.skill_berry_juice * 0.5)


# A species that helps once an hour at level 1 (8000 s / 2.22 = 3600 s), 1 item per
# help and a 4-item inventory: it fills in exactly 4 h of sleep.
def _fills_in_4h(inventory: int = 4) -> Species:
    return _species(
        help_frequency_seconds=8000,
        ingredient_percentage=20,
        skill_percentage=0,
        ingredient_amounts=((1,), (1, 1), (1, 1, 1)),
        base_inventory=inventory,
    )


def test_default_schedule_is_one_night_session() -> None:
    prod = daily_production(_fills_in_4h(), _INGREDIENTS, level=1)
    (night,) = prod.sleep_sessions
    assert night.kind is SleepKind.NIGHT
    assert night.hours == pytest.approx(8.5)
    assert night.overflow_hours == pytest.approx(4.5)


def test_shorter_night_overflows_less_and_keeps_helps() -> None:
    default = daily_production(_fills_in_4h(), _INGREDIENTS, level=1)
    seven = daily_production(
        _fills_in_4h(), _INGREDIENTS, level=1, sleep=SleepSchedule(night_minutes=420)
    )
    assert seven.sleep_sessions[0].overflow_hours == pytest.approx(3.0)
    assert seven.helps_per_day == pytest.approx(default.helps_per_day)
    # normal helps = 17 awake + 4 asleep = 21 -> ingredients 21 * 0.2
    assert sum(s.amount for s in seven.ingredients) == pytest.approx(21 * 0.2)
    assert sum(s.amount for s in seven.ingredients) > sum(
        s.amount for s in default.ingredients
    )


def test_nap_is_its_own_session_with_its_own_fill() -> None:
    prod = daily_production(
        _fills_in_4h(),
        _INGREDIENTS,
        level=1,
        sleep=SleepSchedule(night_minutes=390, nap_minutes=120),
    )
    night, nap = prod.sleep_sessions
    assert (night.kind, nap.kind) == (SleepKind.NIGHT, SleepKind.NAP)
    assert night.overflow_hours == pytest.approx(2.5)
    assert nap.hours == pytest.approx(2.0)
    assert nap.overflow_hours == 0
    # normal = 15.5 awake + 4 night + 2 nap = 21.5 ; overflow = 2.5
    assert prod.berry_amount == pytest.approx(21.5 * 0.8 + 2.5)
    assert sum(s.amount for s in prod.ingredients) == pytest.approx(21.5 * 0.2)


def test_a_sleep_as_long_as_the_fill_time_does_not_overflow() -> None:
    # 2-item inventory -> fills in 2 h; a 2:00 nap ends exactly as it fills.
    prod = daily_production(
        _fills_in_4h(inventory=2),
        _INGREDIENTS,
        level=1,
        sleep=SleepSchedule(night_minutes=390, nap_minutes=120),
    )
    night, nap = prod.sleep_sessions
    assert night.overflow_hours == pytest.approx(4.5)
    assert nap.overflow_hours == 0


@pytest.mark.parametrize(("specialty", "cap"), [(Specialty.INGREDIENTS, 1), (Specialty.SKILLS, 2)])
def test_skill_cap_applies_per_sleep(specialty: Specialty, cap: int) -> None:
    # 100% skill and a fast help: each sleep saturates its own cap.
    prod = daily_production(
        _species(specialty=specialty, help_frequency_seconds=600, skill_percentage=100),
        _INGREDIENTS,
        level=1,
        sleep=SleepSchedule(night_minutes=390, nap_minutes=120),
    )
    assert len(prod.sleep_sessions) == 2
    for session in prod.sleep_sessions:
        assert len(session.skill_chances) == cap
        assert sum(session.skill_chances) == pytest.approx(cap)


def test_float_noise_does_not_read_as_overflow_when_a_sleep_fills_exactly() -> None:
    # 1334 s / 2.22 -> 600 s per help; 12 one-item helps fill the 12-item inventory.
    # 12 / (1 / 600) is 7200 - 9e-13 in floats, so a 2:00 nap would show a ~1e-16 h overflow.
    species = _species(
        help_frequency_seconds=1334,
        ingredient_amounts=((1,), (1, 1), (1, 1, 1)),
        base_inventory=12,
    )
    prod = daily_production(
        species,
        _INGREDIENTS,
        level=1,
        sleep=SleepSchedule(night_minutes=390, nap_minutes=120),
    )
    assert prod.seconds_per_help == 600
    nap = prod.sleep_sessions[1]
    assert nap.hours == 2.0
    assert nap.overflow_hours == 0
    # All 12 helps of the nap count as normal helps (none turned into overflow).
    rate = prod.effective_skill_percentage / 100
    assert nap.skill_chances[0] == pytest.approx(1 - math.exp(-12 * rate))


# --- main_ingredient ------------------------------------------------------------


def test_all_ingredients_level_is_the_last_unlock() -> None:
    assert ALL_INGREDIENTS_LEVEL == 60


def test_main_ingredient_sums_repeated_slots() -> None:
    d = dataclasses.replace(
        _daily(),
        ingredients=(
            SlotProduction(Ingredient.FANCY_APPLE, 4.35),
            SlotProduction(Ingredient.WARMING_GINGER, 8.71),
            SlotProduction(Ingredient.WARMING_GINGER, 13.06),
        ),
    )
    assert main_ingredient(d) is Ingredient.WARMING_GINGER


def test_main_ingredient_counts_skill_ingredients() -> None:
    d = dataclasses.replace(
        _daily(),
        ingredients=(SlotProduction(Ingredient.PURE_OIL, 5.0),),
        skill_ingredients=(
            SlotProduction(Ingredient.GLOSSY_AVOCADO, 3.0),
            SlotProduction(Ingredient.GLOSSY_AVOCADO, 3.0),
        ),
    )
    assert main_ingredient(d) is Ingredient.GLOSSY_AVOCADO


def test_main_ingredient_ignores_random_skill_ingredients() -> None:
    d = dataclasses.replace(
        _daily(),
        ingredients=(SlotProduction(Ingredient.FANCY_EGG, 1.0),),
        skill_ingredient_total=50.0,
    )
    assert main_ingredient(d) is Ingredient.FANCY_EGG


def test_main_ingredient_none_without_ingredients() -> None:
    assert main_ingredient(_daily()) is None


def test_main_ingredient_tie_keeps_the_first() -> None:
    d = dataclasses.replace(
        _daily(),
        ingredients=(
            SlotProduction(Ingredient.HONEY, 2.0),
            SlotProduction(Ingredient.FANCY_APPLE, 2.0),
        ),
    )
    assert main_ingredient(d) is Ingredient.HONEY


_SEED = {s.name: s for s in SEED_SPECIES}


def _magnezone(**kwargs: object) -> DailyProduction:
    sp = _SEED["Magnezone"]
    return daily_production(sp, (sp.ingredients[0],) * 3, 60, **kwargs)  # type: ignore[arg-type]


def test_cooking_power_up_specialist_gets_meal_coverage() -> None:
    cov = _magnezone().meal_coverage
    assert cov is not None
    assert 0 < cov.one_proc.week <= cov.one_proc.day <= 1


def test_non_specialist_with_cooking_power_up_has_none() -> None:
    sp = _SEED["Salamence"]
    assert daily_production(sp, (sp.ingredients[0],) * 3, 60).meal_coverage is None


def test_other_skills_have_none() -> None:
    assert daily_production(_species(), _INGREDIENTS, level=60).meal_coverage is None


def test_meal_coverage_ignores_the_skill_level() -> None:
    assert _magnezone(skill_level=1).meal_coverage == _magnezone(skill_level=7).meal_coverage


def test_meal_coverage_ignores_the_nap() -> None:
    plain = _magnezone(sleep=SleepSchedule(night_minutes=510))
    napping = _magnezone(sleep=SleepSchedule(night_minutes=510, nap_minutes=120))
    assert plain.meal_coverage == napping.meal_coverage


def test_meal_coverage_follows_the_night() -> None:
    short = _magnezone(sleep=SleepSchedule(night_minutes=420)).meal_coverage
    default = _magnezone(sleep=SleepSchedule(night_minutes=510)).meal_coverage
    assert short != default


def test_scale_daily_keeps_meal_coverage() -> None:
    full = _magnezone()
    assert scale_daily(full, 0.5).meal_coverage == full.meal_coverage
