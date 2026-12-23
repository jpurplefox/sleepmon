import { describe, expect, it } from "vitest";
import { spriteUrl } from "./sprites";

describe("spriteUrl", () => {
  it("uses the national dex for a base species", () => {
    expect(spriteUrl(37, "Vulpix")).toMatch(/\/37\.png$/);
  });

  it("uses PokéAPI's form id for a regional form", () => {
    expect(spriteUrl(37, "Vulpix (Alola)")).toMatch(/\/10103\.png$/);
    expect(spriteUrl(59, "Arcanine (Hisui)")).toMatch(/\/10230\.png$/);
    expect(spriteUrl(194, "Wooper (Paldea)")).toMatch(/\/10253\.png$/);
  });

  it("keeps the base sprite for costume variants", () => {
    expect(spriteUrl(25, "Pikachu (Holiday)")).toMatch(/\/25\.png$/);
  });
});
