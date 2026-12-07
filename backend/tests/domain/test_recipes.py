import pytest

from sleepmon.domain.catalog_data import MAX_RECIPE_LEVEL, recipe_level_bonus
from sleepmon.domain.recipes import SEED_RECIPES, Recipe, recipe_strength
from sleepmon.domain.value_objects import Ingredient, RecipeType

I = Ingredient  # noqa: E741


def _recipe(base: int = 100) -> Recipe:
    return Recipe(
        name="Test Curry",
        type=RecipeType.CURRY,
        ingredients=((I.HONEY, 7), (I.BEAN_SAUSAGE, 5)),
        base_strength=base,
    )


def test_recipe_strength_at_level_1_is_base() -> None:
    assert recipe_strength(_recipe(base=100), 1) == 100


def test_recipe_strength_grows_with_level() -> None:
    r = _recipe(base=100)
    assert recipe_strength(r, MAX_RECIPE_LEVEL) > recipe_strength(r, 1)


def test_recipe_strength_uses_level_bonus_multiplier() -> None:
    r = _recipe(base=200)
    assert recipe_strength(r, 10) == round(200 * recipe_level_bonus(10))


def test_recipe_strength_rejects_out_of_range_level() -> None:
    with pytest.raises(ValueError):
        recipe_strength(_recipe(), 0)
    with pytest.raises(ValueError):
        recipe_strength(_recipe(), MAX_RECIPE_LEVEL + 1)


def test_recipe_total_ingredients() -> None:
    assert _recipe().total_ingredients == 12


def test_seed_recipes_cover_the_three_types() -> None:
    types = {r.type for r in SEED_RECIPES}
    assert types == {RecipeType.CURRY, RecipeType.SALAD, RecipeType.DESSERT}


def test_seed_recipes_have_unique_names() -> None:
    names = [r.name for r in SEED_RECIPES]
    assert len(names) == len(set(names))


def test_seed_recipes_are_well_formed() -> None:
    assert SEED_RECIPES, "el dataset no puede estar vacío"
    for r in SEED_RECIPES:
        assert r.base_strength > 0, r.name
        assert r.ingredients, r.name
        for ingredient, count in r.ingredients:
            assert isinstance(ingredient, Ingredient), r.name
            assert count > 0, r.name


def test_recipe_level_bonus_is_monotone_non_decreasing() -> None:
    from sleepmon.domain.catalog_data import RECIPE_LEVEL_BONUS
    assert all(
        RECIPE_LEVEL_BONUS[i] <= RECIPE_LEVEL_BONUS[i + 1]
        for i in range(len(RECIPE_LEVEL_BONUS) - 1)
    )


@pytest.mark.parametrize(
    ("name", "base_strength"),
    [
        ('"Seed Bomb" Naan and Curry', 7950),
        ('"Grass Knot" Salad Wrap', 26350),
        ("Slowpoke Tail Roll Cake", 19846),
    ],
)
def test_snackable_nuts_recipes_are_in_the_catalog(name: str, base_strength: int) -> None:
    recipe = next(r for r in SEED_RECIPES if r.name == name)
    assert recipe.base_strength == base_strength
    assert recipe.ingredients[0][0] is I.SNACKABLE_NUTS
