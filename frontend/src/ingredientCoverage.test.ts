import { describe, expect, it } from "vitest";

import { coverageMainIngredient, coveredIngredient } from "./ingredientCoverage";
import type { MemberProduction, SlotProduction } from "./types";

const STRENGTHS = { "Pure Oil": 121, "Large Leek": 185, "Slowpoke Tail": 342, "Snoozy Tomato": 110 };

const slot = (ingredient: string, amount: number): SlotProduction => ({ ingredient, amount });

function makeProd(ingredients: SlotProduction[]): MemberProduction {
  return {
    berries: 0,
    berry_strength: 0,
    ingredients,
    ingredients_total: ingredients.reduce((a, s) => a + s.amount, 0),
    skill_triggers: 0,
    skill_ingredients: [],
    skill_ingredient_total: null,
    skill_energy: null,
    skill_cooking_ingredients: null,
    skill_strength: null,
    skill_self_energy: null,
    skill_dream_shards: null,
    skill_tasty_chance: null,
    skill_extra_helpful: null,
    skill_random_energy: null,
    skill_berry_amount: null,
    skill_berries_per_teammate: null,
  };
}

// Ditto ABC: Pure Oil x2, Large Leek x3, Slowpoke Tail x3 — Leek and Tail tie.
const dittoAbc = makeProd([slot("Pure Oil", 4), slot("Large Leek", 6), slot("Slowpoke Tail", 6)]);

describe("coverageMainIngredient", () => {
  it("breaks a tie by strength: Ditto ABC covers Slowpoke Tail, not Large Leek", () => {
    expect(coverageMainIngredient(dittoAbc, STRENGTHS)).toBe("Slowpoke Tail");
  });

  it("treats float noise as a tie", () => {
    const prod = makeProd([slot("Large Leek", 6.0000000001), slot("Slowpoke Tail", 6)]);
    expect(coverageMainIngredient(prod, STRENGTHS)).toBe("Slowpoke Tail");
  });

  it("keeps the higher amount when there is no tie, whatever the strength", () => {
    const prod = makeProd([slot("Large Leek", 7), slot("Slowpoke Tail", 6)]);
    expect(coverageMainIngredient(prod, STRENGTHS)).toBe("Large Leek");
  });

  it("returns null with no specific ingredient", () => {
    expect(coverageMainIngredient(makeProd([]), STRENGTHS)).toBeNull();
  });
});

describe("coveredIngredient", () => {
  it("an ingredient-role Pokémon covers its main ingredient", () => {
    expect(coveredIngredient(dittoAbc, true, STRENGTHS)).toBe("Slowpoke Tail");
  });

  it("a Slowpoke-line Skills specialist covers Slowpoke Tail even when it isn't its main", () => {
    const slowbro = makeProd([slot("Soothing Cacao", 1), slot("Slowpoke Tail", 2), slot("Snoozy Tomato", 5)]);
    expect(coveredIngredient(slowbro, false, STRENGTHS)).toBe("Slowpoke Tail");
  });

  it("a Skills specialist without Slowpoke Tail covers nothing", () => {
    const slowpokeAaa = makeProd([slot("Soothing Cacao", 7)]);
    expect(coveredIngredient(slowpokeAaa, false, STRENGTHS)).toBeNull();
  });

  it("no production covers nothing", () => {
    expect(coveredIngredient(null, true, STRENGTHS)).toBeNull();
  });
});
