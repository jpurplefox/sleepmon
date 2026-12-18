// Sprites de PokéAPI (gratuitos, servidos desde GitHub) por número de Pokédex.
const SPRITE_BASE =
  "https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon";

// Regional forms share the base dex; PokéAPI serves their art under a form id.
const FORM_SPRITE_IDS: Record<string, number> = {
  "Vulpix (Alola)": 10103,
  "Ninetales (Alola)": 10104,
  "Growlithe (Hisui)": 10229,
  "Arcanine (Hisui)": 10230,
  "Wooper (Paldea)": 10253,
};

export function spriteUrl(dex: number, species?: string): string {
  const id = (species && FORM_SPRITE_IDS[species]) || dex;
  return `${SPRITE_BASE}/${id}.png`;
}
