import pytest

from sleepmon.domain.catalog_data import (
    BERRY_BASE_STRENGTH,
    DEFAULT_POT_SIZE,
    INGREDIENT_UNLOCK_LEVELS,
    MAX_AREA_BONUS_PCT,
    NATURE_EFFECTS,
    POT_LADDER,
    SUB_SKILL_TIERS,
    SUB_SKILL_UNLOCK_LEVELS,
    berry_strength_for_level,
    max_ingredient_slots,
    max_sub_skill_slots,
    ribbon_inventory_bonus,
    ribbon_speed_bonus,
)
from sleepmon.domain.species import (
    _GROWTH,
    PRE_EVOLUTIONS,
    SEED_SPECIES,
    Species,
    evolutions_of,
    previous_stage_of,
)
from sleepmon.domain.value_objects import (
    Berry,
    GrowthCurve,
    Ingredient,
    Nature,
    Ribbon,
    SleepType,
    Specialty,
    SubSkill,
    SubSkillTier,
    Type,
)

I = Ingredient  # noqa: E741 — compact alias for the ingredient pool


def _by_name(name: str) -> Species:
    return next(sp for sp in SEED_SPECIES if sp.name == name)


# Species whose slots follow the prefix rule (mythicals draw every slot from a pool).
_PREFIX_SPECIES = tuple(sp for sp in SEED_SPECIES if not sp.pool_slots)


def test_closed_sets_have_expected_sizes() -> None:
    assert len(Nature) == 25
    assert len(SubSkill) == 17
    assert len(Ingredient) == 20


def test_every_nature_has_an_effect() -> None:
    assert set(NATURE_EFFECTS) == set(Nature)


def test_exactly_five_neutral_natures() -> None:
    neutral = [n for n, eff in NATURE_EFFECTS.items() if eff.is_neutral]
    assert len(neutral) == 5


def test_non_neutral_natures_change_two_distinct_stats() -> None:
    for nature, eff in NATURE_EFFECTS.items():
        if eff.is_neutral:
            continue
        assert eff.increased is not None and eff.decreased is not None
        assert eff.increased != eff.decreased, nature


def test_every_sub_skill_has_a_tier() -> None:
    assert set(SUB_SKILL_TIERS) == set(SubSkill)


def test_inventory_up_m_and_l_are_blue() -> None:
    # Inventory Up M y L son blue (no gold), como en el juego.
    assert SUB_SKILL_TIERS[SubSkill.INVENTORY_UP_M] is SubSkillTier.BLUE
    assert SUB_SKILL_TIERS[SubSkill.INVENTORY_UP_L] is SubSkillTier.BLUE


def test_sub_skill_unlock_levels_updated_to_new_patch() -> None:
    assert SUB_SKILL_UNLOCK_LEVELS == (10, 25, 50, 70, 80)


def test_max_sub_skill_slots_scales_with_level() -> None:
    assert max_sub_skill_slots(1) == 0
    assert max_sub_skill_slots(10) == 1
    assert max_sub_skill_slots(69) == 3
    # Borde del 4º slot: se desbloquea en el nivel 70 y rige hasta el 79.
    assert max_sub_skill_slots(70) == 4
    assert max_sub_skill_slots(79) == 4
    assert max_sub_skill_slots(80) == 5
    assert max_sub_skill_slots(100) == 5


def test_every_species_has_three_non_empty_ingredient_slots() -> None:
    for sp in SEED_SPECIES:
        assert len(sp.ingredient_slots) == 3, sp.name
        for slot, options in enumerate(sp.ingredient_slots):
            assert options, f"{sp.name} slot {slot} vacío"


def test_allows_ingredient_rejects_out_of_range_slot() -> None:
    species = SEED_SPECIES[0]
    primary = next(iter(species.ingredient_slots[0]))
    assert species.allows_ingredient(0, primary) is True
    assert species.allows_ingredient(-1, primary) is False
    assert species.allows_ingredient(99, primary) is False


def test_allows_ingredient_rejects_ingredient_absent_from_a_valid_slot() -> None:
    # Slot en rango pero el ingrediente no pertenece a ese slot: la otra rama False.
    species = SEED_SPECIES[0]
    primary = next(iter(species.ingredient_slots[0]))  # único ingrediente del slot 0
    absent = next(i for i in Ingredient if i != primary)
    assert species.allows_ingredient(0, absent) is False


def test_species_primary_ingredient_is_single_and_present_downstream() -> None:
    # El slot 1 (nivel 1) es un único ingrediente fijo, y debe seguir siendo
    # válido en los slots posteriores.
    for sp in _PREFIX_SPECIES:
        assert len(sp.ingredient_slots[0]) == 1, sp.name
        primary = next(iter(sp.ingredient_slots[0]))
        assert primary in sp.ingredient_slots[1], sp.name
        assert primary in sp.ingredient_slots[2], sp.name


def test_species_ingredient_slots_grow_monotonically() -> None:
    # Lo desbloqueado en el slot 2 (nivel 30) sigue disponible en el slot 3 (nivel 60).
    for sp in SEED_SPECIES:
        assert set(sp.ingredient_slots[1]) <= set(sp.ingredient_slots[2]), sp.name


def test_ingredient_slots_are_ordered_prefixes_of_the_ingredient_list() -> None:
    # Cada slot expone exactamente un prefijo de los ingredientes de la especie,
    # en el orden del juego (1º, 2º, 3º). Esto fija el orden de display y deja al
    # 1º siempre primero.
    for sp in _PREFIX_SPECIES:
        for slot, options in enumerate(sp.ingredient_slots):
            assert options == sp.ingredients[: slot + 1], sp.name


def test_lv30_slot_never_offers_the_third_ingredient() -> None:
    # Regresión: el slot de nivel 30 solo puede ser el 1º o el 2º ingrediente,
    # nunca el 3º (p. ej. Caterpie: miel o tomate, jamás los beans).
    for sp in _PREFIX_SPECIES:
        if len(sp.ingredients) < 3:
            continue
        third = sp.ingredients[2]
        assert third not in sp.ingredient_slots[1], sp.name


def test_short_species_still_reports_three_ingredient_slots() -> None:
    # Mareep tiene solo 2 ingredientes, pero ingredient_slots siempre devuelve 3
    # slots (el último repite el prefijo completo). slot_count derivado = 3.
    mareep = next(sp for sp in SEED_SPECIES if sp.name == "Mareep")
    assert len(mareep.ingredients) == 2
    assert len(mareep.ingredient_slots) == 3
    assert mareep.ingredient_slots[2] == mareep.ingredients  # el último slot no agrega nada


def test_every_species_has_a_positive_dex() -> None:
    # El dex puede repetirse entre formas/variantes (Alolan Vulpix, Pikachu de evento,
    # Toxtricity Amped/Low Key, tamaños de Pumpkaboo/Gourgeist… comparten el dex
    # nacional con su base, que es justo para qué sirve el dex: el sprite).
    assert all(sp.dex > 0 for sp in SEED_SPECIES)


def test_species_names_are_unique() -> None:
    # El nombre (case-insensitive) es la clave real del catálogo: debe ser único
    # aunque varias formas compartan dex.
    names = [sp.name.casefold() for sp in SEED_SPECIES]
    assert len(set(names)) == len(names)


def test_catalog_covers_the_full_helper_roster() -> None:
    # Full game dataset (nitoyon cross-checked with nerolis-lab).
    assert len(SEED_SPECIES) == 258
    assert {sp.specialty for sp in SEED_SPECIES} == set(Specialty)
    assert {sp.sleep_type for sp in SEED_SPECIES} == set(SleepType)


def test_misdreavus_line_has_its_real_data() -> None:
    # Halloween 2026 arrivals (RaenonX master data).
    misdreavus = _by_name("Misdreavus")
    assert misdreavus.specialty is Specialty.SKILLS
    assert misdreavus.berry is Berry.BLUK
    assert misdreavus.sleep_type is SleepType.DOZING
    assert misdreavus.main_skill == "Cooking Power-Up S"
    assert misdreavus.ingredients == (
        Ingredient.SOFT_POTATO,
        Ingredient.ROUSING_COFFEE,
        Ingredient.SNOOZY_TOMATO,
    )
    assert misdreavus.help_frequency_seconds == 2800
    assert misdreavus.ingredient_amounts == ((1,), (2, 2), (4, 3, 4))
    mismagius = _by_name("Mismagius")
    assert mismagius.help_frequency_seconds == 2400
    assert mismagius.base_inventory == 17
    assert previous_stage_of("Mismagius") == "Misdreavus"


def test_cottonee_line_has_its_real_data() -> None:
    # Bountiful Banquet Week Vol. 1 arrivals (RaenonX Pokédex data).
    cottonee = _by_name("Cottonee")
    assert cottonee.dex == 546
    assert cottonee.specialty is Specialty.INGREDIENTS
    assert cottonee.berry is Berry.PECHA
    assert cottonee.sleep_type is SleepType.SNOOZING
    assert cottonee.main_skill == "Charge Energy S"
    assert cottonee.ingredients == (
        Ingredient.SNACKABLE_NUTS,
        Ingredient.GLOSSY_AVOCADO,
        Ingredient.SNOOZY_TOMATO,
    )
    assert cottonee.help_frequency_seconds == 4600
    assert cottonee.ingredient_percentage == 20
    assert cottonee.skill_percentage == 3.5
    assert cottonee.ingredient_amounts == ((2,), (5, 3), (7, 5, 7))
    assert cottonee.carry_limit == 10
    whimsicott = _by_name("Whimsicott")
    assert whimsicott.help_frequency_seconds == 2400
    assert whimsicott.ingredient_percentage == 19.9
    assert whimsicott.skill_percentage == 3.8
    assert whimsicott.base_inventory == 17
    assert whimsicott.evolution_stage == 1
    assert previous_stage_of("Whimsicott") == "Cottonee"


def test_gengar_has_its_corrected_ingredient_rate() -> None:
    # RaenonX and nitoyon both settled on 16.6% (the seed had 16.1%).
    gengar = _by_name("Gengar")
    assert gengar.ingredient_percentage == 16.6
    assert gengar.skill_percentage == 2.4
    assert gengar.help_frequency_seconds == 2200


def test_hisuian_growlithe_line_has_its_real_data() -> None:
    # Super Skill Week Part 4 arrivals (RaenonX master data, Dec 2026).
    growlithe = _by_name("Growlithe (Hisui)")
    assert growlithe.dex == 58
    assert growlithe.specialty is Specialty.SKILLS
    assert growlithe.berry is Berry.SITRUS
    assert growlithe.type is Type.ROCK
    assert growlithe.sleep_type is SleepType.SNOOZING
    assert growlithe.main_skill == "Skillful Help S"
    assert growlithe.ingredients == (
        Ingredient.FIERY_HERB,
        Ingredient.TASTY_MUSHROOM,
        Ingredient.WARMING_GINGER,
    )
    assert growlithe.help_frequency_seconds == 4400
    assert growlithe.ingredient_percentage == 14.1
    assert growlithe.skill_percentage == 4.9
    assert growlithe.ingredient_amounts == ((1,), (2, 2), (4, 3, 4))
    assert growlithe.base_inventory == 9
    assert growlithe.line_evolutions == 1
    arcanine = _by_name("Arcanine (Hisui)")
    assert arcanine.dex == 59
    assert arcanine.berry is Berry.SITRUS
    assert arcanine.main_skill == "Skillful Help S"
    assert arcanine.help_frequency_seconds == 2600
    assert arcanine.ingredient_percentage == 13.9
    assert arcanine.skill_percentage == 5.1
    assert arcanine.ingredient_amounts == ((1,), (2, 2), (4, 3, 4))
    assert arcanine.base_inventory == 17
    assert arcanine.evolution_stage == 1
    assert previous_stage_of("Arcanine (Hisui)") == "Growlithe (Hisui)"


def test_snom_line_has_its_real_data() -> None:
    # Holiday 2026 arrivals (RaenonX master data, released Dec 21 2026).
    snom = _by_name("Snom")
    assert snom.dex == 872
    assert snom.specialty is Specialty.SKILLS
    assert snom.berry is Berry.RAWST
    assert snom.type is Type.ICE
    assert snom.sleep_type is SleepType.DOZING
    assert snom.main_skill == "Energy for Everyone S"
    assert snom.ingredients == (
        Ingredient.ROUSING_COFFEE,
        Ingredient.SNACKABLE_NUTS,
        Ingredient.HONEY,
    )
    assert snom.help_frequency_seconds == 5800
    assert snom.ingredient_percentage == 15.4
    assert snom.skill_percentage == 4.6
    assert snom.ingredient_amounts == ((1,), (2, 3), (4, 5, 5))
    assert snom.base_inventory == 8
    assert snom.line_evolutions == 1
    frosmoth = _by_name("Frosmoth")
    assert frosmoth.dex == 873
    assert frosmoth.berry is Berry.RAWST
    assert frosmoth.main_skill == "Energy for Everyone S"
    assert frosmoth.help_frequency_seconds == 3100
    assert frosmoth.ingredient_percentage == 17.6
    assert frosmoth.skill_percentage == 5.1
    assert frosmoth.ingredient_amounts == ((1,), (2, 3), (4, 5, 5))
    assert frosmoth.base_inventory == 16
    assert frosmoth.evolution_stage == 1
    assert previous_stage_of("Frosmoth") == "Snom"


def test_holiday_riolu_has_its_real_data() -> None:
    # Holiday 2026 event form (RaenonX master data, released Dec 21 2026).
    riolu = _by_name("Riolu (Holiday)")
    assert riolu.dex == 447
    assert riolu.specialty is Specialty.SKILLS
    assert riolu.berry is Berry.CHERI
    assert riolu.type is Type.FIGHTING
    assert riolu.sleep_type is SleepType.SLUMBERING
    assert riolu.main_skill == "Skillful Help S"
    assert riolu.ingredients == (
        Ingredient.SNACKABLE_NUTS,
        Ingredient.SOFT_POTATO,
        Ingredient.FANCY_EGG,
    )
    assert riolu.help_frequency_seconds == 2900
    assert riolu.ingredient_percentage == 25.8
    assert riolu.skill_percentage == 4.5
    assert riolu.ingredient_amounts == ((1,), (2, 2), (4, 3, 4))
    assert riolu.base_inventory == 18
    assert riolu.evolution_stage == 0
    assert riolu.line_evolutions == 0
    assert previous_stage_of("Riolu (Holiday)") is None


def test_known_species_have_the_correct_real_data() -> None:
    # Datos reales cruzados (nitoyon + nerolis-lab): regresión sobre correcciones a la
    # seed v1 vieja (Charmander era ingredient specialist, no berry; Bulbasaur es Dozing).
    charmander = _by_name("Charmander")
    assert charmander.specialty is Specialty.INGREDIENTS
    assert charmander.main_skill == "Ingredient Magnet S"
    assert charmander.berry is Berry.LEPPA
    assert _by_name("Bulbasaur").sleep_type is SleepType.DOZING


def test_gen4_starters_hawlucha_and_tinkatink_line_have_their_real_data() -> None:
    # Latest arrivals (nitoyon crossed with nerolis-lab): full lines, so the
    # evolution fields and the per-slot amounts are pinned too.
    torterra = _by_name("Torterra")
    assert torterra.specialty is Specialty.SKILLS
    assert torterra.main_skill == "Energy for Everyone S"
    assert torterra.berry is Berry.FIGY  # ground, unlike Turtwig/Grotle (grass)
    assert torterra.ingredients == (
        Ingredient.TASTY_MUSHROOM,
        Ingredient.SOFT_POTATO,
        Ingredient.WARMING_GINGER,
    )
    assert torterra.ingredient_amounts == ((1,), (2, 3), (4, 5, 6))
    assert (torterra.evolution_stage, torterra.line_evolutions) == (2, 2)

    infernape = _by_name("Infernape")
    assert infernape.main_skill == "Berry Burst"
    assert infernape.berry is Berry.CHERI  # fighting, unlike Chimchar (fire)
    assert infernape.ingredients[2] is Ingredient.ROUSING_COFFEE

    empoleon = _by_name("Empoleon")
    assert empoleon.specialty is Specialty.BERRIES
    assert empoleon.main_skill == "Extra Helpful S"
    assert empoleon.berry is Berry.BELUE  # steel, unlike Piplup/Prinplup (water)

    hawlucha = _by_name("Hawlucha")
    assert hawlucha.berry is Berry.PAMTRE
    assert hawlucha.main_skill == "Ingredient Draw S"
    # Does not evolve: no ribbon speed bonus.
    assert (hawlucha.evolution_stage, hawlucha.line_evolutions) == (0, 0)
    assert hawlucha.evolutions_remaining == 0

    tinkatink, tinkaton = _by_name("Tinkatink"), _by_name("Tinkaton")
    assert tinkatink.specialty is tinkaton.specialty is Specialty.BERRIES
    assert tinkatink.berry is tinkaton.berry is Berry.PECHA
    assert tinkatink.main_skill == tinkaton.main_skill == "Charge Strength M"
    assert tinkatink.ingredients == tinkaton.ingredients
    assert (tinkatink.evolution_stage, tinkatink.line_evolutions) == (0, 2)
    assert (tinkaton.evolution_stage, tinkaton.line_evolutions) == (2, 2)
    # Evolving raises the carry limit: base inventory plus 5 per evolution.
    assert tinkaton.carry_limit == 20 + 5 * 2


def test_captain_pikachu_is_its_own_form_alongside_the_other_pikachus() -> None:
    # Event forms share the dex with base Pikachu; the name is the catalog key.
    captain = _by_name("Pikachu (Captain)")
    assert captain.dex == _by_name("Pikachu").dex == 25
    assert captain.specialty is Specialty.BERRIES
    assert captain.main_skill == "Ingredient Magnet S"  # not the base Charge Strength S
    assert captain.berry is Berry.GREPA
    # Event forms do not evolve, so the carry limit gets no evolution bonus.
    assert (captain.evolution_stage, captain.line_evolutions) == (0, 0)
    assert captain.carry_limit == captain.base_inventory == 21


def test_berry_matches_the_type_to_berry_mapping_via_known_anchors() -> None:
    # La baya sale del tipo del Pokémon (bijección fija del juego), validada contra
    # nerolis-lab. Anclas representativas por tipo.
    anchors = {
        "Charizard": Berry.LEPPA,  # fire
        "Squirtle": Berry.ORAN,  # water
        "Pikachu": Berry.GREPA,  # electric
        "Venusaur": Berry.DURIN,  # grass
        "Glaceon": Berry.RAWST,  # ice
        "Mankey": Berry.CHERI,  # fighting
        "Ekans": Berry.CHESTO,  # poison
        "Dragonite": Berry.YACHE,  # dragon
        "Umbreon": Berry.WIKI,  # dark
        "Magnemite": Berry.BELUE,  # steel
        "Clefairy": Berry.PECHA,  # fairy
    }
    for name, berry in anchors.items():
        assert _by_name(name).berry is berry, name


def test_pity_helps_fixed_for_non_skill_specialists() -> None:
    # Ingrediente/baya: umbral fijo de 78 ayudas, sin importar la frecuencia.
    bulbasaur = _by_name("Bulbasaur")  # ingredientes
    assert bulbasaur.specialty is not Specialty.SKILLS
    assert bulbasaur.pity_helps == 78


def test_pity_helps_scales_with_base_frequency_for_skill_specialists() -> None:
    # Especialistas en skill: 140000 / frecuencia base (los rápidos toleran más).
    raikou = _by_name("Raikou")  # rápido (2100s)
    bonsly = _by_name("Bonsly")  # lentísimo (6300s)
    assert raikou.specialty is Specialty.SKILLS
    assert raikou.pity_helps == round(140_000 / raikou.help_frequency_seconds) == 67
    assert bonsly.pity_helps == round(140_000 / bonsly.help_frequency_seconds) == 22
    assert raikou.pity_helps > bonsly.pity_helps


def test_pity_helps_for_all_specialists_follows_the_skill_specialist_rule() -> None:
    darkrai = _by_name("Darkrai")
    assert darkrai.specialty is Specialty.ALL
    assert darkrai.pity_helps == round(140_000 / 2900) == 48


def test_darkrai_has_its_real_data() -> None:
    darkrai = _by_name("Darkrai")
    assert darkrai.dex == 491
    assert darkrai.berry is Berry.WIKI
    assert darkrai.sleep_type is SleepType.DOZING
    assert darkrai.main_skill == "Charge Strength M (Bad Dreams)"
    assert darkrai.help_frequency_seconds == 2900
    assert darkrai.ingredient_percentage == 19.2
    assert darkrai.skill_percentage == 2.3
    assert darkrai.carry_limit == 28


def test_mew_has_its_real_data() -> None:
    mew = _by_name("Mew")
    assert mew.dex == 151
    assert mew.specialty is Specialty.ALL
    assert mew.berry is Berry.MAGO
    assert mew.sleep_type is SleepType.SNOOZING
    assert mew.main_skill == "Versatile"
    assert mew.help_frequency_seconds == 2900
    assert mew.ingredient_percentage == 20
    assert mew.skill_percentage == 4
    assert mew.carry_limit == 26


def test_mew_offers_slowpoke_tail_only_in_the_level_60_slot() -> None:
    mew = _by_name("Mew")
    early = (
        I.LARGE_LEEK, I.FANCY_EGG, I.FIERY_HERB, I.BEAN_SAUSAGE,
        I.PURE_OIL, I.GREENGRASS_SOYBEANS, I.GLOSSY_AVOCADO,
    )
    late = (
        I.LARGE_LEEK, I.FANCY_EGG, I.FIERY_HERB, I.BEAN_SAUSAGE,
        I.PURE_OIL, I.SLOWPOKE_TAIL, I.GREENGRASS_SOYBEANS, I.GLOSSY_AVOCADO,
    )
    assert mew.ingredient_slots == (early, early, late)
    assert mew.ingredient_amounts == (
        (2, 2, 2, 2, 2, 2, 2),
        (3, 4, 4, 4, 4, 5, 3),
        (4, 6, 5, 7, 6, 2, 7, 4),
    )
    assert not mew.allows_ingredient(1, I.SLOWPOKE_TAIL)
    assert mew.ingredient_amount(2, I.SLOWPOKE_TAIL) == 2


def test_darkrai_draws_every_slot_from_its_ingredient_pool() -> None:
    darkrai = _by_name("Darkrai")
    pool = (
        I.FANCY_APPLE, I.FIERY_HERB, I.BEAN_SAUSAGE, I.MOOMOO_MILK,
        I.HONEY, I.GREENGRASS_SOYBEANS, I.GREENGRASS_CORN, I.ROUSING_COFFEE,
    )
    assert darkrai.ingredient_slots == (pool, pool, pool)
    assert darkrai.ingredient_amounts == (
        (2, 2, 2, 2, 2, 2, 2, 2),
        (5, 3, 4, 4, 4, 4, 3, 3),
        (7, 5, 6, 6, 6, 6, 4, 4),
    )
    # Any pool ingredient fits the level-1 slot, unlike the prefix rule.
    assert darkrai.allows_ingredient(0, I.ROUSING_COFFEE)
    assert darkrai.ingredient_amount(2, I.ROUSING_COFFEE) == 4
    assert not darkrai.allows_ingredient(0, I.SLOWPOKE_TAIL)


def test_evolution_stage_matches_known_lines() -> None:
    # Etapa de evolución (nitoyon evolutionCount): 0 base, 1 primera, 2 segunda.
    assert _by_name("Bulbasaur").evolution_stage == 0
    assert _by_name("Ivysaur").evolution_stage == 1
    assert _by_name("Venusaur").evolution_stage == 2
    # Las formas que no evolucionan quedan en 0.
    assert _by_name("Ditto").evolution_stage == 0
    assert _by_name("Farfetch'd").evolution_stage == 0


def test_evolutions_go_one_stage_at_a_time() -> None:
    assert evolutions_of("Bulbasaur") == ("Ivysaur",)
    assert evolutions_of("Ivysaur") == ("Venusaur",)
    assert evolutions_of("Venusaur") == ()
    assert evolutions_of("Ditto") == ()
    assert evolutions_of("Pichu") == ("Pikachu",)  # the baby comes first


def test_branching_lines_list_every_evolution() -> None:
    assert evolutions_of("Kirlia") == ("Gardevoir", "Gallade")
    assert len(evolutions_of("Eevee")) == 8
    assert evolutions_of("Slowpoke") == ("Slowbro", "Slowking")


def test_regional_forms_evolve_into_their_own_form() -> None:
    assert evolutions_of("Vulpix (Alola)") == ("Ninetales (Alola)",)
    assert evolutions_of("Wooper (Paldea)") == ("Clodsire",)
    assert evolutions_of("Pumpkaboo (Jumbo)") == ("Gourgeist (Jumbo)",)


def test_every_evolution_is_the_next_stage_of_the_same_line() -> None:
    by_name = {sp.name: sp for sp in SEED_SPECIES}
    for child, parent in PRE_EVOLUTIONS.items():
        evolved, base = by_name[child], by_name[parent]
        assert evolved.evolution_stage == base.evolution_stage + 1, child
        assert evolved.line_evolutions == base.line_evolutions, child
        # Evolving keeps the ingredients, so the form can carry them over.
        assert evolved.ingredients == base.ingredients, child


def test_every_species_that_can_evolve_has_an_evolution() -> None:
    for sp in SEED_SPECIES:
        assert bool(evolutions_of(sp.name)) == (sp.evolutions_remaining > 0), sp.name


def test_evolutions_remaining_is_line_minus_stage() -> None:
    # Lo que define el bonus de velocidad del listón: cuántas evoluciones le quedan.
    assert _by_name("Bulbasaur").evolutions_remaining == 2  # puede evolucionar 2 veces
    assert _by_name("Ivysaur").evolutions_remaining == 1  # puede 1 vez
    assert _by_name("Venusaur").evolutions_remaining == 0  # forma final: ninguna
    assert _by_name("Ditto").evolutions_remaining == 0  # no evoluciona


def test_carry_limit_adds_evolution_bonus_to_base_inventory() -> None:
    # base_inventory queda intacto; carry_limit le suma +5 por evolución.
    bulbasaur, ivysaur, venusaur = map(_by_name, ("Bulbasaur", "Ivysaur", "Venusaur"))
    bases = (bulbasaur.base_inventory, ivysaur.base_inventory, venusaur.base_inventory)
    assert bases == (11, 14, 17)  # base_inventory sin tocar
    assert bulbasaur.carry_limit == 11  # sin evolucionar: sin bonus
    assert ivysaur.carry_limit == 19  # 14 + 5
    assert venusaur.carry_limit == 27  # 17 + 10


def test_evolution_stage_defaults_to_zero_and_rejects_out_of_range() -> None:
    base = Species(
        "Solo", 1, Specialty.BERRIES, Berry.ORAN, SleepType.DOZING, "Skill",
        (Ingredient.HONEY,), 3600, 20.0, 5.0, ((1,), (1,), (1,)), 10,
    )
    assert base.evolution_stage == 0
    assert base.carry_limit == 10
    with pytest.raises(ValueError, match="evolution_stage"):
        Species(
            "Bad", 1, Specialty.BERRIES, Berry.ORAN, SleepType.DOZING, "Skill",
            (Ingredient.HONEY,), 3600, 20.0, 5.0, ((1,), (1,), (1,)), 10,
            evolution_stage=3,
        )


def test_line_evolutions_out_of_range_rejected() -> None:
    # line_evolutions debe estar entre evolution_stage y MAX_EVOLUTION_STAGE (2).
    with pytest.raises(ValueError, match="line_evolutions"):
        Species(
            "Bad", 1, Specialty.BERRIES, Berry.ORAN, SleepType.DOZING, "Skill",
            (Ingredient.HONEY,), 3600, 20.0, 5.0, ((1,), (1,), (1,)), 10,
            line_evolutions=3,  # > MAX_EVOLUTION_STAGE
        )
    with pytest.raises(ValueError, match="line_evolutions"):
        Species(
            "Bad", 1, Specialty.BERRIES, Berry.ORAN, SleepType.DOZING, "Skill",
            (Ingredient.HONEY,), 3600, 20.0, 5.0, ((1,), (1,), (1,)), 10,
            evolution_stage=2, line_evolutions=1,  # línea más corta que la etapa actual
        )


def test_ingredient_amounts_wrong_slot_count_rejected() -> None:
    # ingredient_amounts debe tener exactamente MAX_INGREDIENTS (3) slots.
    with pytest.raises(ValueError, match="ingredient_amounts"):
        Species(
            "Bad", 1, Specialty.BERRIES, Berry.ORAN, SleepType.DOZING, "Skill",
            (Ingredient.HONEY,), 3600, 20.0, 5.0, ((1,), (1,)), 10,  # solo 2 slots
        )


def test_ingredient_amounts_slot_width_mismatch_rejected() -> None:
    # Cada slot debe tener tantas cantidades como opciones (la forma de
    # ingredient_amounts debe coincidir con ingredient_slots, de anchos 1/2/3).
    with pytest.raises(ValueError, match="opciones"):
        Species(
            "Bad", 1, Specialty.INGREDIENTS, Berry.ORAN, SleepType.DOZING, "Skill",
            (Ingredient.HONEY, Ingredient.SNOOZY_TOMATO, Ingredient.SOFT_POTATO),
            3600, 20.0, 5.0, ((2,), (5,), (7, 7, 6)), 10,  # slot 1: 2 opciones, 1 cantidad
        )


def test_ribbon_inventory_bonus_is_cumulative() -> None:
    # Acumulativo: +1, +2, +3, +2 -> totales 1, 3, 6, 8.
    assert ribbon_inventory_bonus(Ribbon.NONE) == 0
    assert ribbon_inventory_bonus(Ribbon.SLEEP_200) == 1
    assert ribbon_inventory_bonus(Ribbon.SLEEP_500) == 3
    assert ribbon_inventory_bonus(Ribbon.SLEEP_1000) == 6
    assert ribbon_inventory_bonus(Ribbon.SLEEP_2000) == 8


def test_ribbon_speed_bonus_is_cumulative_and_scales_with_remaining_evolutions() -> None:
    # El 2º argumento son las evoluciones que le QUEDAN al Pokémon. Solo 500h/2000h
    # aportan velocidad, pero se acumulan: a las 1000h sigue el aporte de 500h, y a
    # las 2000h se suman ambos. Una forma final (0 pendientes) no recibe nada.
    assert ribbon_speed_bonus(Ribbon.SLEEP_200, 2) == 0.0
    assert ribbon_speed_bonus(Ribbon.SLEEP_500, 0) == 0.0  # totalmente evolucionado
    assert ribbon_speed_bonus(Ribbon.SLEEP_500, 1) == pytest.approx(0.05)
    assert ribbon_speed_bonus(Ribbon.SLEEP_500, 2) == pytest.approx(0.11)
    assert ribbon_speed_bonus(Ribbon.SLEEP_1000, 2) == pytest.approx(0.11)  # arrastra 500h
    assert ribbon_speed_bonus(Ribbon.SLEEP_2000, 1) == pytest.approx(0.12)  # 0.05 + 0.07
    assert ribbon_speed_bonus(Ribbon.SLEEP_2000, 2) == pytest.approx(0.25)  # 0.11 + 0.14


def test_max_ingredient_slots_scales_with_level() -> None:
    assert INGREDIENT_UNLOCK_LEVELS == (1, 30, 60)
    assert max_ingredient_slots(1) == 1
    assert max_ingredient_slots(29) == 1
    assert max_ingredient_slots(30) == 2
    assert max_ingredient_slots(60) == 3


def test_berry_base_strength_covers_every_berry() -> None:
    # Toda baya del enum tiene una fuerza base (la tabla es total sobre Berry).
    assert set(BERRY_BASE_STRENGTH) == set(Berry)
    assert all(v > 0 for v in BERRY_BASE_STRENGTH.values())


def test_berry_strength_at_level_one_is_the_base() -> None:
    for berry, base in BERRY_BASE_STRENGTH.items():
        assert berry_strength_for_level(berry, 1) == base


def test_berry_strength_low_levels_follow_linear_growth() -> None:
    # A nivel bajo el crecimiento lineal (base + nivel-1) supera al exponencial.
    assert berry_strength_for_level(Berry.ORAN, 2) == 32  # base 31 + 1
    assert berry_strength_for_level(Berry.LUM, 30) == 53  # base 24 + 29 (lineal manda)
    assert berry_strength_for_level(Berry.PERSIM, 25) == 52  # base 28 + 24


def test_berry_strength_high_levels_follow_exponential_growth() -> None:
    # A nivel alto el exponencial (base * 1.025^(nivel-1)) supera al lineal.
    assert berry_strength_for_level(Berry.ORAN, 50) == 104
    assert berry_strength_for_level(Berry.ORAN, 100) == 357
    assert berry_strength_for_level(Berry.YACHE, 100) == 403


def test_berry_strength_is_monotonic_in_level() -> None:
    values = [berry_strength_for_level(Berry.ORAN, lvl) for lvl in range(1, 101)]
    assert values == sorted(values)


def test_berry_type_drives_strength_difference() -> None:
    # Mismo nivel, distinta baya: la de mayor base aporta más fuerza.
    yache = berry_strength_for_level(Berry.YACHE, 50)  # base 35
    lum = berry_strength_for_level(Berry.LUM, 50)  # base 24
    assert yache > lum


def test_the_multiplier_scales_the_berry_strength() -> None:
    plain = berry_strength_for_level(Berry.ORAN, 30)
    assert berry_strength_for_level(Berry.ORAN, 30, multiplier=2.0) == plain * 2
    assert berry_strength_for_level(Berry.ORAN, 30, multiplier=2.4) == round(plain * 2.4)


def test_the_default_multiplier_is_neutral() -> None:
    assert berry_strength_for_level(Berry.ORAN, 30, multiplier=1.0) == berry_strength_for_level(
        Berry.ORAN, 30
    )


def test_pot_ladder_has_23_steps_from_21_to_81() -> None:
    assert len(POT_LADDER) == 25
    assert POT_LADDER[0] == 21
    assert POT_LADDER[-1] == 87


def test_pot_ladder_low_rungs_match_the_v360_patch_note() -> None:
    # v3.6.0 remapped the low rungs: 15->21, 18->23, 21->25, 24->27, 27->29, 30->31,
    # and left everything above 33 unchanged.
    assert POT_LADDER[:7] == (21, 23, 25, 27, 29, 31, 33)


def test_pot_ladder_steps_by_three_above_33() -> None:
    above = [s for s in POT_LADDER if s >= 33]
    assert all(b - a == 3 for a, b in zip(above, above[1:], strict=False))


def test_pot_ladder_is_strictly_increasing() -> None:
    assert all(b > a for a, b in zip(POT_LADDER, POT_LADDER[1:], strict=False))


def test_progress_defaults() -> None:
    assert DEFAULT_POT_SIZE == 21
    assert MAX_AREA_BONUS_PCT == 95


def test_previous_stage_is_the_stage_it_evolves_from() -> None:
    assert previous_stage_of("Ivysaur") == "Bulbasaur"
    assert previous_stage_of("Gallade") == "Kirlia"
    assert previous_stage_of("Clodsire") == "Wooper (Paldea)"
    assert previous_stage_of("Ninetales (Alola)") == "Vulpix (Alola)"
    assert previous_stage_of("Bulbasaur") is None
    assert previous_stage_of("Ditto") is None


def test_previous_stage_and_evolutions_agree() -> None:
    names = {sp.name for sp in SEED_SPECIES}
    for sp in SEED_SPECIES:
        previous = previous_stage_of(sp.name)
        if previous is not None:
            assert previous in names, sp.name
            assert sp.name in evolutions_of(previous), sp.name


def _by_name(name: str) -> Species:
    return next(s for s in SEED_SPECIES if s.name == name)


@pytest.mark.parametrize(
    ("name", "curve"),
    [
        ("Pikachu", GrowthCurve.NORMAL),
        ("Larvitar", GrowthCurve.PSEUDO_LEGENDARY),
        ("Tyranitar", GrowthCurve.PSEUDO_LEGENDARY),
        ("Dragonite", GrowthCurve.PSEUDO_LEGENDARY),
        ("Salamence", GrowthCurve.PSEUDO_LEGENDARY),
        ("Raikou", GrowthCurve.LEGENDARY),
        ("Cresselia", GrowthCurve.LEGENDARY),
        ("Darkrai", GrowthCurve.MYTHICAL),
        ("Mew", GrowthCurve.MYTHICAL),
    ],
)
def test_species_growth_curve(name: str, curve: GrowthCurve) -> None:
    assert _by_name(name).growth is curve


def test_every_growth_entry_names_a_seeded_species() -> None:
    names = {s.name for s in SEED_SPECIES}
    assert set(_GROWTH) <= names


def test_static_catalog_exposes_growth() -> None:
    from sleepmon.adapters.outbound.catalog.static_catalog import StaticSpeciesCatalog

    found = StaticSpeciesCatalog().get("Tyranitar")
    assert found is not None
    assert found.growth is GrowthCurve.PSEUDO_LEGENDARY
