from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from litestar.testing import TestClient

from sleepmon.adapters.inbound.http.app import create_app
from sleepmon.adapters.outbound.auth.jwt_access_token import JwtAccessTokenService
from sleepmon.adapters.outbound.auth.refresh_token import SecretsRefreshTokenCodec
from sleepmon.adapters.outbound.catalog.static_catalog import StaticSpeciesCatalog
from sleepmon.adapters.outbound.catalog.static_recipe_catalog import StaticRecipeCatalog
from sleepmon.application.auth_service import DefaultAuthService
from sleepmon.application.progress_service import DefaultPlayerProgressService
from sleepmon.application.saved_team_service import DefaultSavedTeamService
from sleepmon.application.services import DefaultProductionService, DefaultTeamService
from sleepmon.domain.value_objects import Island
from tests.fakes import (
    InMemoryPlayerProgressRepository,
    InMemoryRefreshTokenRepository,
    InMemorySavedTeamRepository,
    InMemoryTeamRepository,
    InMemoryUserRepository,
    StubIdentityProvider,
)

ACCESS = JwtAccessTokenService("test-secret", timedelta(minutes=15))
USER_ID = uuid4()


def _pokemon_json(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "species": "Pikachu",
        "level": 30,
        "nature": "Adamant",
        "ingredients": ["Fancy Apple", "Warming Ginger", "Fancy Egg"],
        "sub_skills": ["Helping Speed S"],
    }
    payload.update(overrides)
    return payload


def _slots_json(*pokemon: dict[str, object]) -> list[dict[str, object]]:
    """One single-Pokémon slot per config, with generated entry ids."""
    return [
        {"entries": [{"id": f"e{i}", "pokemon": p}]}
        for i, p in enumerate(pokemon or (_pokemon_json(),))
    ]


@pytest.fixture
def client() -> TestClient:
    repository = InMemoryTeamRepository()
    service = DefaultTeamService(
        repository,
        StaticSpeciesCatalog(),
        InMemoryPlayerProgressRepository(),
        InMemorySavedTeamRepository(),
    )
    production_service = DefaultProductionService(StaticSpeciesCatalog(), StaticRecipeCatalog())
    # Un ``AuthService`` real cableado con dobles en memoria: sin esto, ``create_app``
    # abriría un pool Postgres real (no hay DB en este entorno de test).
    auth_service = DefaultAuthService(
        identity=StubIdentityProvider(),
        users=InMemoryUserRepository(),
        tokens=InMemoryRefreshTokenRepository(),
        access=ACCESS,
        refresh=SecretsRefreshTokenCodec(),
        clock=lambda: datetime.now(UTC),
        refresh_ttl=timedelta(days=30),
    )
    app = create_app(
        service=service,
        production_service=production_service,
        catalog=StaticSpeciesCatalog(),
        recipe_catalog=StaticRecipeCatalog(),
        access=ACCESS,
        auth_service=auth_service,
        progress_service=DefaultPlayerProgressService(
            InMemoryPlayerProgressRepository(), StaticRecipeCatalog()
        ),
        saved_team_service=DefaultSavedTeamService(
            InMemorySavedTeamRepository(),
            InMemoryTeamRepository(),
            StaticRecipeCatalog(),
            clock=lambda: datetime.now(UTC),
        ),
    )
    with TestClient(app=app) as client:
        yield client


@pytest.fixture
def auth_header() -> dict[str, str]:
    return {"Authorization": f"Bearer {ACCESS.issue(USER_ID)}"}


def test_reserved_route_without_token_is_401(client: TestClient) -> None:
    assert client.get("/team").status_code == 401


def test_reserved_route_with_token_is_ok(client: TestClient, auth_header: dict[str, str]) -> None:
    assert client.get("/team", headers=auth_header).status_code == 200


def test_open_routes_need_no_token(client: TestClient) -> None:
    assert client.get("/catalog").status_code == 200
    assert client.post("/production", json=valid_payload()).status_code == 200


def valid_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "species": "Pikachu",
        "level": 30,
        "nature": "Adamant",
        "ingredients": ["Fancy Apple", "Warming Ginger", "Fancy Egg"],
        "sub_skills": ["Helping Speed S"],
    }
    payload.update(overrides)
    return payload


def test_catalog_endpoint_lists_reference_data(client: TestClient) -> None:
    res = client.get("/catalog")
    assert res.status_code == 200
    body = res.json()
    assert len(body["natures"]) == 25
    assert len(body["sub_skills"]) == 17
    assert len(body["ingredients"]) == 20
    assert any(sp["name"] == "Pikachu" for sp in body["species"])

    # Los slots de ingrediente viajan EN ORDEN de juego (1º, 2º, 3º), como
    # prefijos crecientes — no alfabéticos. Caterpie: miel, luego tomate, luego beans.
    caterpie = next(sp for sp in body["species"] if sp["name"] == "Caterpie")
    assert caterpie["ingredient_slots"] == [
        ["Honey"],
        ["Honey", "Snoozy Tomato"],
        ["Honey", "Snoozy Tomato", "Greengrass Soybeans"],
    ]

    # La tabla de bonus por nivel de receta: 70 entradas, índice 0 = nivel 1 = 1.0.
    assert len(body["recipe_level_bonus"]) == 70
    assert body["recipe_level_bonus"][0] == 1.0

    # Fuerza base por ingrediente: 19 entradas, una por ingrediente.
    ing_str = body["ingredient_strengths"]
    assert len(ing_str) == 20
    assert ing_str["Slowpoke Tail"] == 342
    assert ing_str["Fancy Apple"] == 90


def test_catalog_species_list_their_evolutions(client: TestClient) -> None:
    species = {sp["name"]: sp for sp in client.get("/catalog").json()["species"]}
    assert species["Bulbasaur"]["evolutions"] == ["Ivysaur"]
    assert species["Kirlia"]["evolutions"] == ["Gardevoir", "Gallade"]
    assert species["Venusaur"]["evolutions"] == []
    assert species["Ivysaur"]["previous_stage"] == "Bulbasaur"
    assert species["Bulbasaur"]["previous_stage"] is None


def test_catalog_islands_expose_ratings(client: TestClient) -> None:
    body = client.get("/catalog").json()
    islands = {i["name"]: i for i in body["islands"]}
    green = islands["Greengrass Isle"]
    assert len(green["ratings"]) == 35
    assert green["ratings"][0] == {"tier": "basic", "level": 1, "required_strength": 0}
    assert green["ratings"][-1] == {
        "tier": "master",
        "level": 20,
        "required_strength": 3245795,
    }


def test_catalog_serves_the_pot_ladder(client: TestClient) -> None:
    body = client.get("/catalog").json()
    assert body["pot_ladder"][0] == 21
    assert body["pot_ladder"][-1] == 87
    assert len(body["pot_ladder"]) == 25


def test_catalog_lists_the_versatile_skills(client: TestClient) -> None:
    body = client.get("/catalog").json()
    assert len(body["versatile_skills"]) == 12
    assert "Metronome" in body["versatile_skills"]


def test_member_carries_mew_chosen_skill(client: TestClient, auth_header: dict[str, str]) -> None:
    mew = valid_payload(
        species="Mew", ingredients=["Fancy Egg"] * 3, versatile_skill="Charge Strength M"
    )
    created = client.post("/team", json=mew, headers=auth_header).json()
    assert created["versatile_skill"] == "Charge Strength M"
    listing = client.get("/team", headers=auth_header).json()
    assert listing[0]["versatile_skill"] == "Charge Strength M"
    assert listing[0]["production"]["skill_strength"] is not None


def test_other_members_have_no_versatile_skill(
    client: TestClient, auth_header: dict[str, str]
) -> None:
    created = client.post("/team", json=valid_payload(), headers=auth_header).json()
    assert created["versatile_skill"] is None


def test_production_accepts_a_null_versatile_skill(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Pikachu",
            "level": 30,
            "ingredients": ["Fancy Apple", "Warming Ginger", "Fancy Egg"],
            "versatile_skill": None,
        },
    )
    assert res.status_code == 200


def test_production_takes_mew_chosen_skill(client: TestClient) -> None:
    body = client.post(
        "/production",
        json={
            "species": "Mew",
            "level": 30,
            "ingredients": ["Fancy Egg"] * 3,
            "versatile_skill": "Charge Energy S",
        },
    ).json()
    assert body["skill_percentage"] == 6.4
    assert body["skill_self_energy"] is not None


def test_create_and_list_member(client: TestClient, auth_header: dict[str, str]) -> None:
    res = client.post("/team", json=valid_payload(), headers=auth_header)
    assert res.status_code == 201
    created = res.json()
    assert created["species"] == "Pikachu"

    listing = client.get("/team", headers=auth_header).json()
    assert len(listing) == 1
    assert listing[0]["id"] == created["id"]


def test_create_member_without_nature(client: TestClient, auth_header: dict[str, str]) -> None:
    # naturaleza opcional: nature="" = "sin naturaleza".
    res = client.post("/team", json=valid_payload(nature=""), headers=auth_header)
    assert res.status_code == 201
    created = res.json()
    assert created["nature"] == ""

    listing = client.get("/team", headers=auth_header).json()
    assert listing[0]["nature"] == ""

    # No aparece en la distribución de naturalezas.
    dist = client.get("/team/distributions", headers=auth_header).json()
    assert dist["natures"] == {}


def test_create_member_nature_omitted_defaults_to_empty(
    client: TestClient,
    auth_header: dict[str, str],
) -> None:
    # El campo nature es opcional en el payload (default vacío).
    payload = valid_payload()
    del payload["nature"]
    res = client.post("/team", json=payload, headers=auth_header)
    assert res.status_code == 201
    assert res.json()["nature"] == ""


def test_create_member_with_ribbon_roundtrips(
    client: TestClient,
    auth_header: dict[str, str],
) -> None:
    res = client.post("/team", json=valid_payload(ribbon="500h"), headers=auth_header)
    assert res.status_code == 201
    assert res.json()["ribbon"] == "500h"
    assert client.get("/team", headers=auth_header).json()[0]["ribbon"] == "500h"


def test_ribbon_defaults_to_empty_when_omitted(
    client: TestClient,
    auth_header: dict[str, str],
) -> None:
    res = client.post("/team", json=valid_payload(), headers=auth_header)
    assert res.status_code == 201
    assert res.json()["ribbon"] == ""


def test_production_ribbon_raises_inventory(client: TestClient) -> None:
    body = {
        "species": "Pikachu",
        "level": 60,
        "ingredients": ["Fancy Apple", "Warming Ginger", "Fancy Egg"],
    }
    base = client.post("/production", json=body).json()
    ribboned = client.post("/production", json={**body, "ribbon": "500h"}).json()
    # Acumulativo: a las 500h ya se ganaron 200h(+1) y 500h(+2) -> +3 de inventario;
    # en una línea de 3 etapas (Pikachu) además acelera la ayuda.
    assert ribboned["inventory"] == base["inventory"] + 3
    assert ribboned["seconds_per_help"] < base["seconds_per_help"]


def test_distributions_endpoint(client: TestClient, auth_header: dict[str, str]) -> None:
    client.post("/team", json=valid_payload(), headers=auth_header)
    dist = client.get("/team/distributions", headers=auth_header).json()
    assert dist["natures"]["Adamant"] == 1
    assert dist["ingredients"]["Fancy Apple"] == 1


def test_unknown_species_returns_400(client: TestClient, auth_header: dict[str, str]) -> None:
    res = client.post("/team", json=valid_payload(species="Mewtwo"), headers=auth_header)
    assert res.status_code == 400
    assert "Mewtwo" in res.json()["detail"]


def test_too_many_ingredients_returns_400(client: TestClient, auth_header: dict[str, str]) -> None:
    # Más ingredientes que slots de la especie: 400 limpio, no 500.
    res = client.post(
        "/team",
        json=valid_payload(
            level=60,
            ingredients=["Fancy Apple", "Warming Ginger", "Fancy Apple", "Warming Ginger"],
        ),
        headers=auth_header,
    )
    assert res.status_code == 400


def test_production_endpoint_returns_estimate(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Pikachu",
            "level": 60,
            "ingredients": ["Fancy Apple", "Warming Ginger", "Fancy Egg"],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["helps_per_day"] > 0
    assert body["berry"] == "Grepa"  # baya de Pikachu
    # Skill independiente: baya + ingrediente = 100; el skill va aparte.
    assert body["berry_percentage"] + body["ingredient_percentage"] == pytest.approx(100)
    assert [s["ingredient"] for s in body["ingredients"]] == [
        "Fancy Apple",
        "Warming Ginger",
        "Fancy Egg",
    ]
    assert body["skill_triggers"] >= 0
    # Fuerza directa de las bayas: cantidad × fuerza por baya del nivel (Grepa L60 = 107).
    assert body["berry_strength"] == pytest.approx(body["berry_amount"] * 107)


def test_production_unknown_species_returns_400(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Mewtwo",
            "level": 60,
            "ingredients": ["Fancy Apple", "Warming Ginger", "Fancy Egg"],
        },
    )
    assert res.status_code == 400


def test_production_requires_three_ingredients(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={"species": "Pikachu", "level": 30, "ingredients": ["Fancy Apple", "Warming Ginger"]},
    )
    assert res.status_code == 400


def test_get_missing_member_returns_404(client: TestClient, auth_header: dict[str, str]) -> None:
    res = client.get("/team/00000000-0000-0000-0000-000000000000", headers=auth_header)
    assert res.status_code == 404


def test_update_and_delete_flow(client: TestClient, auth_header: dict[str, str]) -> None:
    member_id = client.post("/team", json=valid_payload(), headers=auth_header).json()["id"]

    upd = client.put(
        f"/team/{member_id}", json=valid_payload(level=60, nature="Modest"), headers=auth_header
    )
    assert upd.status_code == 200
    assert upd.json()["level"] == 60

    assert client.delete(f"/team/{member_id}", headers=auth_header).status_code == 204
    assert client.get("/team", headers=auth_header).json() == []


def test_member_skill_level_roundtrips_and_defaults(
    client: TestClient,
    auth_header: dict[str, str],
) -> None:
    # Omitido -> default 1.
    created = client.post("/team", json=valid_payload(), headers=auth_header).json()
    assert created["skill_level"] == 1
    # Explícito -> se preserva.
    with_skill = client.post("/team", json=valid_payload(skill_level=5), headers=auth_header).json()
    assert with_skill["skill_level"] == 5
    assert client.get(f"/team/{with_skill['id']}", headers=auth_header).json()["skill_level"] == 5


def test_production_exposes_skill_ingredients_for_ingredient_draw(client: TestClient) -> None:
    body = {
        "species": "Crustle",
        "level": 60,
        "ingredients": ["Glossy Avocado", "Soft Potato", "Pure Oil"],
        "skill_level": 7,
    }
    res = client.post("/production", json=body)
    assert res.status_code == 200
    payload = res.json()
    pool = {s["ingredient"] for s in payload["skill_ingredients"]}
    assert pool == {"Glossy Avocado", "Soft Potato", "Pure Oil"}
    each = payload["skill_triggers"] * 18 / 3
    assert all(s["amount"] == pytest.approx(each) for s in payload["skill_ingredients"])


def test_production_skill_ingredients_empty_for_other_skills(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Pikachu",
            "level": 60,
            "ingredients": ["Fancy Apple", "Warming Ginger", "Fancy Egg"],
        },
    )
    assert res.status_code == 200
    assert res.json()["skill_ingredients"] == []


def test_production_invalid_skill_level_returns_400(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Crustle",
            "level": 60,
            "ingredients": ["Glossy Avocado", "Soft Potato", "Pure Oil"],
            "skill_level": 9,
        },
    )
    assert res.status_code == 400


def test_production_exposes_skill_energy_for_e4e(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Sylveon",
            "level": 60,
            "ingredients": ["Moomoo Milk", "Soothing Cacao", "Bean Sausage"],
            "skill_level": 6,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["skill_energy"] == pytest.approx(body["skill_triggers"] * 18)
    assert body["skill_ingredients"] == []


def test_production_skill_energy_null_for_non_e4e(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Crustle",
            "level": 60,
            "ingredients": ["Glossy Avocado", "Soft Potato", "Pure Oil"],
        },
    )
    assert res.status_code == 200
    assert res.json()["skill_energy"] is None


def test_production_exposes_skill_ingredient_total_for_magnet(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Bulbasaur",
            "level": 60,
            "ingredients": ["Honey", "Snoozy Tomato", "Soft Potato"],
            "skill_level": 7,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["skill_ingredient_total"] == pytest.approx(body["skill_triggers"] * 24)
    assert body["skill_ingredients"] == []
    assert body["skill_energy"] is None


def test_production_skill_ingredient_total_null_for_non_magnet(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Sylveon",
            "level": 60,
            "ingredients": ["Moomoo Milk", "Soothing Cacao", "Bean Sausage"],
        },
    )
    assert res.status_code == 200
    assert res.json()["skill_ingredient_total"] is None


def test_production_exposes_skill_cooking_ingredients_for_cooking_power_up(
    client: TestClient,
) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Flareon",
            "level": 60,
            "ingredients": ["Moomoo Milk", "Soothing Cacao", "Bean Sausage"],
            "skill_level": 7,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["skill_cooking_ingredients"] == pytest.approx(body["skill_triggers"] * 31)
    assert body["skill_ingredients"] == []
    assert body["skill_energy"] is None
    assert body["skill_ingredient_total"] is None


def test_production_skill_cooking_null_for_non_cooking_skill(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Crustle",
            "level": 60,
            "ingredients": ["Glossy Avocado", "Soft Potato", "Pure Oil"],
        },
    )
    assert res.status_code == 200
    assert res.json()["skill_cooking_ingredients"] is None


def test_production_exposes_skill_strength_for_charge_strength(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Pikachu",
            "level": 60,
            "ingredients": ["Fancy Apple", "Warming Ginger", "Fancy Egg"],
            "skill_level": 7,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["skill_strength"] == pytest.approx(body["skill_triggers"] * 3212)


def test_production_skill_strength_null_for_non_charge(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Crustle",
            "level": 60,
            "ingredients": ["Glossy Avocado", "Soft Potato", "Pure Oil"],
        },
    )
    assert res.status_code == 200
    assert res.json()["skill_strength"] is None


def test_production_exposes_skill_self_energy_for_charge_energy(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Rattata",
            "level": 60,
            "ingredients": ["Fancy Apple", "Greengrass Soybeans", "Bean Sausage"],
            "skill_level": 6,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["skill_self_energy"] == pytest.approx(body["skill_triggers"] * 43)
    assert body["skill_energy"] is None


def test_production_exposes_tasty_chance_for_tasty_chance_skill(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Sneasel",
            "level": 60,
            "ingredients": ["Bean Sausage", "Bean Sausage", "Bean Sausage"],
            "skill_level": 6,
        },
    )
    assert res.status_code == 200
    body = res.json()
    # Se acumula con los disparos (× 10% del nivel 6), sin tope.
    assert body["skill_tasty_chance"] == pytest.approx(body["skill_triggers"] * 10)


def test_production_tasty_chance_null_for_other_skills(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Crustle",
            "level": 60,
            "ingredients": ["Glossy Avocado", "Soft Potato", "Pure Oil"],
        },
    )
    assert res.status_code == 200
    assert res.json()["skill_tasty_chance"] is None


def test_production_exposes_extra_helpful_multiplier(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Jolteon",
            "level": 60,
            "ingredients": ["Moomoo Milk", "Moomoo Milk", "Moomoo Milk"],
            "skill_level": 7,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["skill_extra_helpful"] == pytest.approx(body["skill_triggers"] * 12)


def test_production_exposes_candy_and_berry_juice(client: TestClient) -> None:
    delibird = client.post(
        "/production",
        json={"species": "Delibird", "level": 30, "ingredients": ["Fancy Egg"] * 3},
    ).json()
    assert delibird["skill_candy"] == pytest.approx(delibird["skill_triggers"] * 4 / 3)
    assert delibird["skill_berry_juice"] is None
    shuckle = client.post(
        "/production",
        json={"species": "Shuckle", "level": 30, "ingredients": ["Pure Oil"] * 3},
    ).json()
    assert shuckle["skill_berry_juice"] == pytest.approx(shuckle["skill_triggers"] * 0.185)
    assert shuckle["skill_candy"] is None


def test_production_exposes_the_bad_dreams_energy_drain(client: TestClient) -> None:
    darkrai = client.post(
        "/production",
        json={"species": "Darkrai", "level": 30, "ingredients": ["Rousing Coffee"] * 3},
    ).json()
    assert darkrai["skill_energy_drain"] == pytest.approx(darkrai["skill_triggers"] * 12)


def test_production_exposes_random_energy_for_energizing_cheer(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Vulpix",
            "level": 60,
            "ingredients": ["Greengrass Soybeans", "Greengrass Soybeans", "Greengrass Soybeans"],
            "skill_level": 6,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["skill_random_energy"] == pytest.approx(body["skill_triggers"] * 50)
    assert body["skill_energy"] is None
    assert body["skill_self_energy"] is None


def test_production_plusle_magnet_plus_total(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Plusle",
            "level": 60,
            "ingredients": ["Rousing Coffee", "Rousing Coffee", "Rousing Coffee"],
            "skill_level": 7,
        },
    )
    assert res.status_code == 200
    body = res.json()
    # Base al azar (18 a nivel 7) en el total; el bonus específico (café) va a
    # skill_ingredients (sección Ingredientes).
    assert body["skill_ingredient_total"] == pytest.approx(body["skill_triggers"] * 18)
    assert body["skill_ingredients"] == [
        {"ingredient": "Rousing Coffee", "amount": pytest.approx(body["skill_triggers"] * 12)}
    ]


def test_production_minun_pot_and_random_energy(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Minun",
            "level": 60,
            "ingredients": ["Honey", "Honey", "Honey"],
            "skill_level": 7,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["skill_cooking_ingredients"] == pytest.approx(body["skill_triggers"] * 24)
    assert body["skill_random_energy"] == pytest.approx(body["skill_triggers"] * 35)


def test_recipes_endpoint_lists_recipes(client: TestClient) -> None:
    res = client.get("/recipes")
    assert res.status_code == 200
    body = res.json()
    assert body, "debe devolver al menos una receta"
    types = {r["type"] for r in body}
    assert types == {"Curry", "Salad", "Dessert"}
    first = body[0]
    assert {"name", "type", "ingredients", "base_strength"} <= first.keys()
    assert all({"ingredient", "count"} <= ing.keys() for ing in first["ingredients"])


def test_team_production_needs_no_token(client: TestClient) -> None:
    """The roster is pure computation: no session, no prompt, no 401."""
    res = client.post(
        "/teams/production",
        json={"slots": _slots_json(_pokemon_json()), "meals": [None, None, None]},
    )
    assert res.status_code == 200


def test_team_production_endpoint(client: TestClient) -> None:
    res = client.post(
        "/teams/production",
        json={"slots": _slots_json(_pokemon_json()), "meals": [None, None, None]},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["member_count"] == 1
    assert "grand_total_strength" in body
    assert isinstance(body["ingredients"], list)
    assert isinstance(body["members"], list)
    # Each member now carries a full production object.
    member = body["members"][0]
    prod = member["production"]
    assert isinstance(prod, dict)
    for key in (
        "berry_amount",
        "ingredients",
        "skill_triggers",
        "inventory",
        "seconds_per_help",
        "helps_per_day",
        "berry",
        "berry_strength",
        "sleep_sessions",
        "inventory_fill_hours",
    ):
        assert key in prod, f"missing key {key!r} in member production"
    session = prod["sleep_sessions"][0]
    assert session["kind"] == "night"
    assert session["hours"] == pytest.approx(8.5)
    assert set(session) == {"kind", "hours", "overflow_hours", "skill_chances"}


def test_team_production_exposes_effective_skill_level(client: TestClient) -> None:
    body = client.post(
        "/teams/production",
        json={"slots": _slots_json(_pokemon_json()), "meals": [None, None, None]},
    ).json()
    member = body["members"][0]["production"]
    # No expert map selected: the effective level equals the member's own.
    assert member["effective_skill_level"] == 1


def test_team_production_main_favorite_bumps_effective_skill_level(client: TestClient) -> None:
    body = client.post(
        "/teams/production",
        json={
            "slots": _slots_json(_pokemon_json()),
            "meals": [None, None, None],
            "island": "Cyan Beach (Expert)",
            "favorite_berries": ["Grepa"],
            "main_favorite": "Grepa",
        },
    ).json()
    member = body["members"][0]["production"]
    # Gathering the map's main favorite (Pikachu's berry is Grepa) grants +1 Main
    # Skill level, capped at the skill's max (Charge Strength S caps at 7).
    assert member["effective_skill_level"] == 2
    assert member["skill_level_bonus"] == 1


def test_production_exposes_the_skill_level_bonus(client: TestClient) -> None:
    body = client.post("/production", json=valid_payload()).json()
    assert body["skill_level_bonus"] == 0


def test_team_production_exposes_extra_tasty(client: TestClient) -> None:
    body = client.post(
        "/teams/production",
        json={"slots": _slots_json(_pokemon_json()), "meals": [None, None, None]},
    ).json()
    # Sin main skill de Tasty Chance, la chance/multiplicador son la base del juego.
    assert body["extra_tasty_rate"] == pytest.approx(2.7 / 21)
    assert body["extra_tasty_multiplier"] == pytest.approx(24.6 / 21)


def test_team_production_endpoint_rejects_too_many(client: TestClient) -> None:
    res = client.post(
        "/teams/production",
        json={
            "slots": _slots_json(*(_pokemon_json() for _ in range(6))),
            "meals": [None, None, None],
        },
    )
    assert res.status_code == 400


def test_team_production_endpoint_with_recipe(client: TestClient) -> None:
    recipe = client.get("/recipes").json()[0]
    res = client.post(
        "/teams/production",
        json={
            "slots": _slots_json(_pokemon_json()),
            "meals": [{"recipe": recipe["name"], "level": 1}, None, None],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["kitchen"]["recipe_strength"] == recipe["base_strength"]
    assert body["grand_total_strength"] == pytest.approx(
        body["total_strength"] + body["kitchen"]["total"]
    )
    assert "cooking_strength" not in body


def test_team_production_cooking_meals_have_breakdown_fields(client: TestClient) -> None:
    """cooking_meals incluye level, strength e ingredients (desglose X/Y por ingrediente)."""
    recipe = client.get("/recipes").json()[0]
    res = client.post(
        "/teams/production",
        json={
            "slots": _slots_json(_pokemon_json()),
            "meals": [{"recipe": recipe["name"], "level": 2}, None, None],
        },
    )
    assert res.status_code == 200
    body = res.json()
    cooking_meals = body["cooking_meals"]
    assert len(cooking_meals) == 1

    meal = cooking_meals[0]
    # Campos nuevos presentes
    assert "level" in meal, "missing 'level' in cooking_meals[0]"
    assert "strength" in meal, "missing 'strength' in cooking_meals[0]"
    assert "ingredients" in meal, "missing 'ingredients' in cooking_meals[0]"

    # Tipos correctos
    assert isinstance(meal["level"], int)
    assert isinstance(meal["strength"], float)
    assert isinstance(meal["ingredients"], list)

    # Level coincide con lo enviado
    assert meal["level"] == 2

    # Hay al menos un ingrediente con los tres campos
    assert len(meal["ingredients"]) > 0
    first_ing = meal["ingredients"][0]
    assert "ingredient" in first_ing, "missing 'ingredient' key"
    assert "required" in first_ing, "missing 'required' key"
    assert "available" in first_ing, "missing 'available' key"
    assert isinstance(first_ing["ingredient"], str)
    assert isinstance(first_ing["required"], int)
    assert isinstance(first_ing["available"], (int, float))


def test_team_production_returns_skill_effects(client: TestClient) -> None:
    """/teams/production incluye skill_effects como lista de {kind, total, triggers}."""
    res = client.post(
        "/teams/production",
        json={"slots": _slots_json(_pokemon_json()), "meals": [None, None, None]},
    )
    assert res.status_code == 200
    body = res.json()

    assert "skill_effects" in body, "missing 'skill_effects' in response"
    assert isinstance(body["skill_effects"], list)

    # Puede ser vacía (si la especie no activa ningún efecto) o tener entradas.
    for effect in body["skill_effects"]:
        assert "kind" in effect, "missing 'kind' in skill_effect entry"
        assert "total" in effect, "missing 'total' in skill_effect entry"
        assert "triggers" in effect, "missing 'triggers' in skill_effect entry"
        assert isinstance(effect["kind"], str)
        assert isinstance(effect["total"], (int, float))
        assert isinstance(effect["triggers"], (int, float))


def test_team_production_endpoint_split_slot(client: TestClient) -> None:
    full = client.post(
        "/teams/production",
        json={"slots": _slots_json(_pokemon_json()), "meals": [None, None, None]},
    ).json()
    split = client.post(
        "/teams/production",
        json={
            "slots": [
                {
                    "entries": [
                        {"id": "a", "pokemon": _pokemon_json(), "weight": 0.5},
                        {"id": "b", "pokemon": _pokemon_json(), "weight": 0.5},
                    ]
                }
            ],
            "meals": [None, None, None],
        },
    ).json()
    # Dos copias al 50% en un slot ≈ un Pokémon completo.
    assert split["total_strength"] == pytest.approx(full["total_strength"])
    assert split["member_count"] == 2


def test_team_production_endpoint_rejects_weights_not_one(client: TestClient) -> None:
    res = client.post(
        "/teams/production",
        json={
            "slots": [
                {
                    "entries": [
                        {"id": "a", "pokemon": _pokemon_json(), "weight": 0.5},
                        {"id": "b", "pokemon": _pokemon_json(), "weight": 0.4},
                    ]
                }
            ],
            "meals": [None, None, None],
        },
    )
    assert res.status_code == 400


# ---------------------------------------------------------------------------
# Task 5: islands en /catalog y campos base/bonus en /teams/production
# ---------------------------------------------------------------------------


def test_catalog_lists_islands(client: TestClient) -> None:
    body = client.get("/catalog").json()
    islands = {i["name"]: i for i in body["islands"]}
    # Compared against the enum, not a hardcoded count: adding an area must not
    # break this test, but silently dropping one still must.
    assert len(islands) == len(Island)
    assert islands["Cyan Beach"]["favorite_berries"] == ["Oran", "Pamtre", "Pecha"]
    assert islands["Cyan Beach"]["user_picks"] is False
    assert islands["Greengrass Isle"]["favorite_berries"] == []
    assert islands["Greengrass Isle"]["user_picks"] is True


def test_production_accepts_island_bonus_and_favorites(client: TestClient) -> None:
    res = client.post(
        "/teams/production",
        json={
            "slots": _slots_json(_pokemon_json()),
            "meals": [],
            "favorite_berries": ["Oran"],
            "island_bonus": 0.3,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["island_bonus"] == 0.3
    assert body["total_berry_strength"] == pytest.approx(body["total_berry_strength_base"] * 1.3)


def test_production_rejects_bonus_over_max(client: TestClient) -> None:
    res = client.post(
        "/teams/production",
        json={"slots": _slots_json(_pokemon_json()), "meals": [], "island_bonus": 0.96},
    )
    assert res.status_code in (400, 422)


def test_team_production_accepts_good_camp_ticket(client: TestClient) -> None:
    off = client.post(
        "/teams/production",
        json={"slots": _slots_json(_pokemon_json()), "meals": []},
    )
    on = client.post(
        "/teams/production",
        json={"slots": _slots_json(_pokemon_json()), "meals": [], "good_camp_ticket": True},
    )
    assert off.status_code == 200
    assert on.status_code == 200
    off_member = off.json()["members"][0]["production"]
    on_member = on.json()["members"][0]["production"]
    # Con GCT ayuda más rápido → menos segundos por ayuda y más ayudas/día.
    assert on_member["seconds_per_help"] < off_member["seconds_per_help"]
    assert on_member["inventory"] > off_member["inventory"]


def test_the_catalog_marks_the_expert_areas(client: TestClient) -> None:
    catalog = client.get("/catalog").json()
    expert = {i["name"] for i in catalog["islands"] if i["expert"]}
    assert expert == {"Greengrass Isle (Expert)", "Cyan Beach (Expert)"}


def test_the_catalog_gives_each_expert_area_its_speed_effects(client: TestClient) -> None:
    islands = {i["name"]: i for i in client.get("/catalog").json()["islands"]}
    assert islands["Greengrass Isle (Expert)"]["expert_speed"] == {"main": 0.9, "penalty": 1.15}
    assert islands["Cyan Beach (Expert)"]["expert_speed"] == {"main": 0.8, "penalty": 1.35}
    assert islands["Cyan Beach"]["expert_speed"] is None


def test_team_production_has_no_excluded_count(client: TestClient) -> None:
    """Configs are refused up front, so there is nothing to exclude afterwards."""
    body = client.post(
        "/teams/production",
        json={"slots": _slots_json(_pokemon_json()), "meals": [None, None, None]},
    ).json()
    assert "excluded_count" not in body
    assert body["members"][0]["id"] == "e0"


def test_team_production_rejects_a_bad_config(client: TestClient) -> None:
    body = client.post(
        "/teams/production",
        json={
            "slots": _slots_json(_pokemon_json(species="Missingno")),
            "meals": [None, None, None],
        },
    )
    assert body.status_code == 400
    assert "Missingno" in body.json()["detail"]


def test_production_map_terms_apply_the_expert_speed(client: TestClient) -> None:
    body = {
        "species": "Pikachu",
        "level": 60,
        "ingredients": ["Fancy Apple", "Warming Ginger", "Fancy Egg"],
    }
    plain = client.post("/production", json=body).json()
    main = client.post(
        "/production",
        json={
            **body,
            "island": "Cyan Beach (Expert)",
            "favorite_berries": ["Grepa"],
            "main_favorite": "Grepa",
        },
    ).json()
    assert main["seconds_per_help"] == pytest.approx(plain["seconds_per_help"] * 0.8, abs=1)


def test_production_bad_favorite_returns_400(client: TestClient) -> None:
    res = client.post(
        "/production",
        json={
            "species": "Pikachu",
            "level": 60,
            "ingredients": ["Fancy Apple", "Warming Ginger", "Fancy Egg"],
            "favorite_berries": ["Durian"],
        },
    )
    assert res.status_code == 400


def test_team_production_accepts_pot_size(client: TestClient) -> None:
    body = client.post(
        "/teams/production",
        json={"slots": _slots_json(_pokemon_json()), "meals": [None, None, None], "pot_size": 33},
    ).json()
    assert body["kitchen"]["pot"]["base_daily"] == 99


def test_team_production_rejects_bad_pot_size(client: TestClient) -> None:
    res = client.post(
        "/teams/production",
        json={"slots": _slots_json(_pokemon_json()), "meals": [None, None, None], "pot_size": 22},
    )
    assert res.status_code == 400


def test_team_production_accepts_event_effects(client: TestClient) -> None:
    body = {"slots": _slots_json(_pokemon_json()), "meals": [None, None, None]}
    plain = client.post("/teams/production", json=body)
    res = client.post(
        "/teams/production",
        json={
            **body,
            "event_effects": [
                {"kind": "skill_trigger", "value": 1.5, "scope": "type", "target": "Electric"},
                {"kind": "dish_strength", "value": 1.25},
                {"kind": "extra_berries", "value": 1},
            ],
        },
    )
    assert res.status_code == 200
    assert res.json()["total_berry_amount"] > plain.json()["total_berry_amount"]


def test_team_production_rejects_bad_event_effect(client: TestClient) -> None:
    res = client.post(
        "/teams/production",
        json={
            "slots": _slots_json(_pokemon_json()),
            "meals": [None, None, None],
            "event_effects": [{"kind": "extra_berries", "value": 9}],
        },
    )
    assert res.status_code == 400


def test_berry_burst_fields_are_serialized(client: TestClient) -> None:
    sceptile = {
        "species": "Sceptile",
        "level": 30,
        "ingredients": ["Fancy Egg", "Fancy Egg", "Fancy Egg"],
    }
    # /production (Comparison): per-teammate count, no teammate list.
    response = client.post("/production", json=sceptile)
    assert response.status_code == 200
    body = response.json()
    assert body["skill_berries_per_teammate"] > 0
    assert body["skill_berry_amount"] > 0
    assert body["teammate_berries"] is None

    # Team endpoint with Sceptile + Pikachu: rows and the burster's list.
    team_response = client.post(
        "/teams/production",
        json={
            "slots": _slots_json(_pokemon_json(**sceptile), _pokemon_json()),
            "meals": [None, None, None],
        },
    )
    assert team_response.status_code == 200
    team = team_response.json()
    member = next(m for m in team["members"] if m["species"] == "Sceptile")
    assert member["production"]["teammate_berries"][0]["berry"] == "Grepa"
    grepa = next(r for r in team["berries"] if r["berry"] == "Grepa")
    assert [s["kind"] for s in grepa["sources"]] == ["helps", "skill"]


def test_production_accepts_a_sleep_schedule(client: TestClient) -> None:
    body = client.post(
        "/production", json={**_pokemon_json(), "sleep": {"night_minutes": 390, "nap_minutes": 120}}
    ).json()
    assert [s["kind"] for s in body["sleep_sessions"]] == ["night", "nap"]


def test_production_rejects_an_invalid_sleep_schedule(client: TestClient) -> None:
    response = client.post("/production", json={**_pokemon_json(), "sleep": {"night_minutes": 500}})
    assert response.status_code == 400


def test_team_production_accepts_a_sleep_schedule(client: TestClient) -> None:
    body = client.post(
        "/teams/production",
        json={
            "slots": _slots_json(_pokemon_json()),
            "meals": [None, None, None],
            "sleep": {"night_minutes": 390, "nap_minutes": 120},
        },
    ).json()
    prod = body["members"][0]["production"]
    assert [s["kind"] for s in prod["sleep_sessions"]] == ["night", "nap"]


def test_team_listing_carries_the_level_up(
    client: TestClient, auth_header: dict[str, str]
) -> None:
    client.post(
        "/team",
        json=valid_payload(level=15, nature="Bashful", sub_skills=[]),
        headers=auth_header,
    )
    client.post("/team", json=valid_payload(level=75), headers=auth_header)
    rows = {m["level"]: m for m in client.get("/team", headers=auth_header).json()}
    up = rows[15]["production"]["level_up"]
    assert (up["target_level"], up["candies"], up["dream_shards"]) == (25, 129, 9987)
    assert up["at_target"]["helps_per_day"] > rows[15]["production"]["helps_per_day"]
    assert up["at_target"]["level_up"] is None
    assert rows[75]["production"]["level_up"] is None


def test_production_returns_main_ingredient_at_60(client: TestClient) -> None:
    res = client.post(
        "/production",
        json=valid_payload(
            level=15, ingredients=["Fancy Apple", "Warming Ginger", "Warming Ginger"]
        ),
    )
    assert res.json()["main_ingredient_at_60"] == "Warming Ginger"


def test_box_entries_return_main_ingredient_at_60(
    client: TestClient, auth_header: dict[str, str]
) -> None:
    client.post(
        "/team",
        json=valid_payload(
            level=15, ingredients=["Fancy Apple", "Warming Ginger", "Warming Ginger"]
        ),
        headers=auth_header,
    )
    (entry,) = client.get("/team", headers=auth_header).json()
    assert entry["production"]["main_ingredient_at_60"] == "Warming Ginger"


def test_production_reports_comparison_raise(client: TestClient) -> None:
    body = client.post(
        "/production", json=valid_payload(level=15, nature="", comparison_level=60)
    ).json()
    assert body["comparison_raise"] == {
        "from_level": 15,
        "to_level": 60,
        "candies": 1803,
        "dream_shards": 535149,
    }


def test_production_without_comparison_level_has_no_raise(client: TestClient) -> None:
    assert client.post("/production", json=valid_payload()).json()["comparison_raise"] is None


def test_production_rejects_comparison_level_off_the_list(client: TestClient) -> None:
    assert client.post("/production", json=valid_payload(comparison_level=40)).status_code == 400


def test_production_exposes_meal_coverage(client: TestClient) -> None:
    body = client.post(
        "/production",
        json=valid_payload(
            species="Magnezone",
            level=60,
            ingredients=["Pure Oil", "Pure Oil", "Pure Oil"],
            sub_skills=[],
        ),
    ).json()
    cov = body["meal_coverage"]
    assert set(cov) == {"one_proc", "two_procs"}
    one = cov["one_proc"]
    assert set(one) == {"day", "week", "week_one_miss"}
    assert 0 <= one["week"] <= one["day"] <= 1
    assert one["week"] <= one["week_one_miss"] <= 1


def test_production_without_cooking_power_up_has_no_meal_coverage(client: TestClient) -> None:
    body = client.post("/production", json=valid_payload()).json()
    assert body["meal_coverage"] is None


def test_team_production_members_carry_meal_coverage(client: TestClient) -> None:
    magnezone = _pokemon_json(
        species="Magnezone",
        level=60,
        ingredients=["Pure Oil", "Pure Oil", "Pure Oil"],
        sub_skills=[],
    )
    res = client.post(
        "/teams/production",
        json={"slots": _slots_json(magnezone), "meals": [None, None, None]},
    )
    assert res.status_code == 200
    cov = res.json()["members"][0]["production"]["meal_coverage"]
    one = cov["one_proc"]
    assert set(one) == {"day", "week", "week_one_miss"}
    assert 0 <= one["week"] <= one["day"] <= 1
    assert one["week"] <= one["week_one_miss"] <= 1
