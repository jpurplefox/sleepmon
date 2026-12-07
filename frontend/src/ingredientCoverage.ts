import { combinedIngredientTotals } from "./ingredientProduction";
import type { MemberProduction } from "./types";

// Box coverage only (PRD 0001): which ingredient a Pokémon covers. Production
// figures and the Comparison's main ingredient keep using mainIngredient.

export const SLOWPOKE_TAIL = "Slowpoke Tail";

// Amounts this close count as a tie (float noise between equal slots).
const TIE_TOLERANCE = 1e-6;

/** Highest combined amount; a tie goes to the stronger ingredient (Ditto ABC → Slowpoke Tail). */
export function coverageMainIngredient(
  prod: MemberProduction,
  strengths: Record<string, number>,
): string | null {
  let best: string | null = null;
  let bestAmount = 0;
  for (const [ing, amount] of combinedIngredientTotals(prod)) {
    if (amount <= 0) continue;
    const tie = best !== null && Math.abs(amount - bestAmount) <= TIE_TOLERANCE * bestAmount;
    const stronger = (strengths[ing] ?? 0) > (strengths[best ?? ""] ?? 0);
    if (tie ? stronger : amount > bestAmount) {
      best = ing;
      bestAmount = Math.max(amount, bestAmount);
    }
  }
  return best;
}

/**
 * The ingredient a member covers, or null. Ingredient-role Pokémon cover their main
 * ingredient; any other one that produces Slowpoke Tail (the Slowpoke line) covers it,
 * since no Ingredients specialist leads with it.
 */
export function coveredIngredient(
  prod: MemberProduction | null | undefined,
  isIngredientRole: boolean,
  strengths: Record<string, number>,
): string | null {
  if (!prod) return null;
  if (isIngredientRole) return coverageMainIngredient(prod, strengths);
  return (combinedIngredientTotals(prod).get(SLOWPOKE_TAIL) ?? 0) > 0 ? SLOWPOKE_TAIL : null;
}
