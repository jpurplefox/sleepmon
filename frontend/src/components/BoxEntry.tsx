import { useMemo, useState, useSyncExternalStore } from "react";

import { berryIcon } from "../berries";
import { RIBBONS } from "../constants";
import { useI18n } from "../i18n";
import { ingredientIcon } from "../ingredients";
import { statIcon } from "../natures";
import { spriteUrl } from "../sprites";
import type { Member, Nature, Species } from "../types";
import { effectiveSkill } from "../versatile";
import { CHARGE_STRENGTH_ICON, GENERIC_BERRY_ICON, mainSkillIcon } from "../skillIcons";
import { ActionMenu } from "./ActionMenu";
import { IconChevronDown, IconCompare, IconEdit, IconTrash } from "./icons";
import { IngredientLineup } from "./IngredientLineup";
import { LevelUpCell } from "./LevelUpCell";
import { MemberConfig } from "./MemberConfig";
import { RibbonIcon } from "./RibbonIcon";

// Producción diaria: un decimal, separador de miles. Suficiente para leer el
// panorama sin el ruido de dos decimales de la card comparativa.
const fmt = (n: number) =>
  n.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
// Para magnitudes grandes y enteras (Vigor, fragmentos de sueño).
const fmtInt = (n: number) => n.toLocaleString("en-US", { maximumFractionDigits: 0 });

// Ancho a partir del cual la card deja de ser una fila plegable y pasa a las
// columnas (mismo corte que el bloque "COMPACTO MOBILE" de styles.css).
const MOBILE_QUERY = "(max-width: 640px)";

// El plegado solo existe en mobile: arriba de ese ancho no se renderiza ni el
// disparador ni las etiquetas, así aria-expanded nunca miente sobre lo que se ve.
function useIsMobile(): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const mq = window.matchMedia(MOBILE_QUERY);
      mq.addEventListener("change", onChange);
      return () => mq.removeEventListener("change", onChange);
    },
    () => window.matchMedia(MOBILE_QUERY).matches,
    () => false,
  );
}

interface Props {
  member: Member;
  species?: Species;
  nature?: Nature;
  tierBySubSkill: (name: string) => string | undefined;
  onEdit: () => void;
  onDelete: (id: string) => void;
  onCompare: () => void;
}

// Entrada de overview de la Caja: una card por Pokémon en tres zonas (identidad ·
// config · producción). Reemplaza a MemberCard. La config reusa el mismo lenguaje
// visual que el picker (MemberConfig). Las métricas de producción son de igual
// jerarquía y van en color neutro.
export function BoxEntry({
  member,
  species,
  nature,
  tierBySubSkill,
  onEdit,
  onDelete,
  onCompare,
}: Props) {
  const { t, berry, ingredient, mainSkill } = useI18n();
  // Compare/Edit/Delete live in a "···" overflow menu (always-visible buttons crowd
  // a long list). Delete opens a confirmation modal, handled by the page.
  // On mobile the card starts folded: identity plus the metric that defines the
  // Pokémon. The rest (build and full production) unfolds on tap.
  const isMobile = useIsMobile();
  const [expanded, setExpanded] = useState(false);

  const prod = member.production;
  const ribbonIdx = RIBBONS.findIndex((r) => r.name === member.ribbon);

  // Nivel de la main skill: se muestra en la columna de skill (junto a los
  // disparos), ya no en la fila de config. Mismo ícono/lenguaje que MemberConfig.
  const skill = effectiveSkill(species?.main_skill, member.versatile_skill);
  const skillIcon = mainSkillIcon(skill);
  const skillName = mainSkill(skill ?? "");
  const skillLv = t("prod.skillLv", { level: member.skill_level });

  // Producción combinada por ingrediente: para cada ingrediente, la mecánica
  // normal (production.ingredients) + lo que aporta la main skill específica
  // (production.skill_ingredients). Mismo patrón "combined" que ProductionCard. El
  // pool de la skill puede incluir ingredientes que ningún slot normal produce
  // (slots bloqueados por nivel), así que se agregan al final conservando el orden.
  const combined = useMemo(() => {
    if (!prod) return [];
    const normal = new Map<string, number>();
    const order: string[] = [];
    for (const s of prod.ingredients) {
      if (!normal.has(s.ingredient)) order.push(s.ingredient);
      normal.set(s.ingredient, (normal.get(s.ingredient) ?? 0) + s.amount);
    }
    const skill = new Map<string, number>();
    for (const s of prod.skill_ingredients) {
      skill.set(s.ingredient, (skill.get(s.ingredient) ?? 0) + s.amount);
      if (!normal.has(s.ingredient)) order.push(s.ingredient);
    }
    return order
      .map((ing) => {
        const fromNormal = normal.get(ing) ?? 0;
        const fromSkill = skill.get(ing) ?? 0;
        return { ingredient: ing, total: fromNormal + fromSkill, fromNormal, fromSkill };
      })
      // Slots bloqueados por nivel rinden 0; no se muestran (coherente con
      // INGREDIENT_UNLOCK_LEVELS: solo los desbloqueados producen).
      .filter((g) => g.total > 0);
  }, [prod]);

  // Aporte de la main skill, para mostrarlo junto a sus disparos. Una especie
  // produce una sola de estas salidas (las demás vienen null). NO lleva ícono: sería
  // siempre el mismo que el de la skill (que ya se muestra en la línea de nivel), así
  // que se omite y el número se alinea con un sangrado. Los ingredientes específicos
  // (Ingredient Draw) NO van acá: ya se ven en la columna de ingredientes.
  const skillYield = useMemo<{ text: string; title: string; icon?: string } | null>(() => {
    if (!prod) return null;
    if (prod.skill_berries_per_teammate != null)
      return {
        text: `+${fmt(prod.skill_berries_per_teammate)}`,
        title: t("card.perTeammateTitle"),
        icon: GENERIC_BERRY_ICON,
      };
    if (prod.skill_ingredient_total != null && prod.skill_ingredient_total > 0) {
      const v = fmt(prod.skill_ingredient_total);
      return {
        text: t("box.randomIngredients", { value: v }),
        title: t("box.randomIngredientsTitle", { value: v }),
      };
    }
    if (prod.skill_energy != null)
      return { text: fmt(prod.skill_energy), title: t("card.energyEachTitle") };
    if (prod.skill_self_energy != null)
      return { text: fmt(prod.skill_self_energy), title: t("card.selfEnergyTitle") };
    if (prod.skill_random_energy != null)
      return { text: fmt(prod.skill_random_energy), title: t("card.randomEnergy") };
    // La fuerza por Charge Strength NO va acá: se suma a la fuerza directa de las
    // bayas y se muestra en la zona de producción (junto a las bayas).
    if (prod.skill_dream_shards != null)
      return { text: fmtInt(prod.skill_dream_shards), title: t("card.dreamShardsTitle") };
    if (prod.skill_cooking_ingredients != null)
      return { text: fmt(prod.skill_cooking_ingredients), title: t("card.cookingTitle") };
    if (prod.skill_tasty_chance != null)
      return { text: `+${fmtInt(prod.skill_tasty_chance)}%`, title: t("card.extraTastyTitle") };
    if (prod.skill_extra_helpful != null)
      return { text: `×${fmt(prod.skill_extra_helpful)}`, title: t("card.helpMultTitle") };
    return null;
  }, [prod, t]);

  // Fuerza a Snorlax: se muestra cuando hay algo que mostrar (bayas y/o skill).
  const hasStrength = !!prod && (prod.berry_strength > 0 || prod.skill_strength != null);

  // Resumen plegado (solo mobile): la métrica POR LA QUE existe ese Pokémon en el
  // equipo, según su especialidad. El resto del detalle vive detrás del disparador.
  const summary = (
    <span className="box-entry__summary">
      {species?.specialty === "Ingredients" ? (
        combined.length === 0 ? (
          <span className="box-entry__metric-value">{t("common.dash")}</span>
        ) : (
          combined.map((g) => (
            <span key={g.ingredient} className="box-entry__metric" title={ingredient(g.ingredient)}>
              <img className="mini-icon" src={ingredientIcon(g.ingredient)} alt="" aria-hidden="true" />
              <span className="box-entry__metric-value">{fmt(g.total)}</span>
              <span className="sr-only">
                {t("box.ingredientsPlainAria", {
                  value: fmt(g.total),
                  ingredient: ingredient(g.ingredient),
                })}
              </span>
            </span>
          ))
        )
      ) : species?.specialty === "Skills" ? (
        <>
          <span className="box-entry__metric" title={t("box.triggersTitle")}>
            <span className="box-entry__skill-icon box-entry__skill-icon--inline">
              {skillIcon.kind === "img" ? (
                <img src={skillIcon.src} alt="" aria-hidden="true" />
              ) : (
                <skillIcon.Component aria-hidden="true" />
              )}
            </span>
            <span className="box-entry__metric-value">
              {prod ? `\u00d7${fmt(prod.skill_triggers)}` : t("common.dash")}
            </span>
            <span className="sr-only">
              {t("box.triggersAria", { value: prod ? fmt(prod.skill_triggers) : t("common.dash") })}
            </span>
          </span>
          {skillYield && (
            <span className="box-entry__metric" title={skillYield.title}>
              {skillYield.icon && (
                <img className="mini-icon" src={skillYield.icon} alt="" aria-hidden="true" />
              )}
              <span className="box-entry__metric-value">{skillYield.text}</span>
              <span className="sr-only">{skillYield.title}</span>
            </span>
          )}
        </>
      ) : (
        <>
          <span className="box-entry__metric" title={t("box.berriesTitle")}>
            {species ? (
              <img className="mini-icon" src={berryIcon(species.berry)} alt="" aria-hidden="true" />
            ) : (
              <span className="mini-icon" aria-hidden="true" />
            )}
            <span className="box-entry__metric-value">
              {prod ? fmt(prod.berries) : t("common.dash")}
            </span>
            <span className="sr-only">
              {t("box.berriesAria", {
                value: prod ? fmt(prod.berries) : t("common.dash"),
                berry: species ? berry(species.berry) : "",
              })}
            </span>
          </span>
          {hasStrength && prod && (
            <span className="box-entry__metric" title={t("box.strengthTitle")}>
              <img className="mini-icon" src={CHARGE_STRENGTH_ICON} alt="" aria-hidden="true" />
              <span className="box-entry__metric-value">
                {fmtInt(prod.berry_strength + (prod.skill_strength ?? 0))}
              </span>
              <span className="sr-only">
                {t("box.strengthAria", {
                  value: fmtInt(prod.berry_strength + (prod.skill_strength ?? 0)),
                })}
              </span>
            </span>
          )}
        </>
      )}
    </span>
  );

  // Identidad: sprite + nombre/listón + nivel. En mobile es además el disparador
  // del plegado (botón con aria-expanded) y lleva el resumen y el chevron.
  const identity = (
    <>
      {species && (
        <img className="box-entry__sprite" src={spriteUrl(species.dex, species.name)} alt="" loading="lazy" />
      )}
      <div className="box-entry__id-text">
        <div className="box-entry__title">
          <span className="box-entry__name">{member.species}</span>
          {ribbonIdx > 0 && (
            <RibbonIcon
              index={ribbonIdx}
              size={18}
              title={t("member.ribbon", { hours: RIBBONS[ribbonIdx].hours })}
            />
          )}
        </div>
        <span className="badge badge--level">{t("common.level", { level: member.level })}</span>
        {isMobile && (
          <IconChevronDown
            className={"box-entry__chevron" + (expanded ? " is-open" : "")}
            aria-hidden="true"
          />
        )}
        {/* El resumen es lo que la fila plegada muestra EN LUGAR del detalle: con
            la card abierta sería la misma cifra repetida cuatro filas más abajo. */}
        {isMobile && !expanded && summary}
      </div>
    </>
  );

  const open = !isMobile || expanded;

  return (
    <article className={"card box-entry" + (open ? " is-expanded" : "")}>
      {/* Columna 1 — Identidad: sprite a la izquierda; a su derecha el nombre con
          el listón en una línea y el nivel debajo. En mobile es el
          disparador que pliega/despliega el resto de la card. */}
      {isMobile ? (
        <button
          type="button"
          className="box-entry__identity box-entry__identity--toggle"
          aria-expanded={expanded}
          onClick={() => setExpanded((e) => !e)}
        >
          {identity}
        </button>
      ) : (
        <div className="box-entry__identity">{identity}</div>
      )}

      {/* Etiquetas del detalle desplegado, solo en mobile: sin las columnas, los
          números quedarían sueltos sin nada que diga qué son. En pantallas anchas
          la posición de cada columna ya cumple ese papel. Build and production are
          split by a bare divider: the row labels already say what each block is. */}
      {isMobile && expanded && (
        <>
          <div className="box-entry__divider box-entry__divider--build" aria-hidden="true" />
          <span className="box-entry__label box-entry__label--ing-config">
            {t("member.ingredients")}
          </span>
          <span className="box-entry__label box-entry__label--ss">{t("member.subSkills")}</span>
          <span className="box-entry__label box-entry__label--nature">{t("member.nature")}</span>
          <div className="box-entry__divider box-entry__divider--prod" aria-hidden="true" />
          <span className="box-entry__label box-entry__label--berries">{t("card.berries")}</span>
          {hasStrength && (
            <span className="box-entry__label box-entry__label--strength">
              {t("box.labelStrength")}
            </span>
          )}
          <span className="box-entry__label box-entry__label--ingredients">
            {t("member.ingredients")}
          </span>
          <span className="box-entry__label box-entry__label--skill">{t("box.labelSkill")}</span>
          {/* Third section: the level-up cost, or "max level reached" at 70+. */}
          {prod && (
            <LevelUpCell
              member={member}
              specialty={species?.specialty}
              skill={skill}
              production={prod}
              layout="section"
              tierBySubSkill={tierBySubSkill}
            />
          )}
        </>
      )}

      {/* Column 2 — the build, as the cards stack it: equipped ingredients, sub
          skills, nature. On desktop the three rows share one column (the grid has no
          width for two); the narrow layouts drop the wrapper (display: contents) and
          place each part side by side, as before. Dimmed to recede behind the metrics. */}
      <div className="box-entry__build">
      <div className="box-entry__ing-config">
        <IngredientLineup level={member.level} ingredients={member.ingredients} />
      </div>

      {/* Columna 3 — Config: mismo lenguaje que el picker, en dos líneas
          (naturaleza / sub skills). El nivel de skill y los ingredientes se sacan de
          acá (van a sus propias columnas). Atenuada para retroceder frente a las
          métricas. */}
      <div className="box-entry__config prod-box-item__config">
        <MemberConfig
          level={member.level}
          nature={member.nature}
          ingredients={member.ingredients}
          subSkills={member.sub_skills}
          skillLevel={member.skill_level}
          natureMeta={nature}
          mainSkillName={skill}
          tierBySubSkill={tierBySubSkill}
          showSkillLevel={false}
          showIngredients={false}
          natureAsCard
        />
      </div>
      </div>

      {/* Column 4 — berries + strength, two lines, neutral figures. */}
      <div className="box-entry__berries" role="group" aria-label={t("box.productionAria")}>
        <div className="box-entry__metric" title={t("box.berriesTitle")}>
          {species ? (
            <img className="mini-icon" src={berryIcon(species.berry)} alt="" aria-hidden="true" />
          ) : (
            <span className="mini-icon" aria-hidden="true" />
          )}
          <span className="box-entry__metric-value">
            {prod ? fmt(prod.berries) : t("common.dash")}
          </span>
          <span className="sr-only">
            {t("box.berriesAria", {
              value: prod ? fmt(prod.berries) : t("common.dash"),
              berry: species ? berry(species.berry) : "",
            })}
          </span>
        </div>

        {/* Fuerza a Snorlax: directa por bayas + indirecta por la main skill
            (Charge Strength). Es la métrica que más importa en un Pokémon de bayas,
            por eso va junto a las bayas y no escondida en el aporte de skill. */}
        {hasStrength && prod && (
          <div
            className="box-entry__metric"
            title={
              prod.skill_strength != null
                ? `${t("box.strengthTitle")} · ${t("card.fromBerriesTitle")} ${fmtInt(
                    prod.berry_strength,
                  )} + ${t("card.skillTitle")} ${fmtInt(prod.skill_strength)}`
                : t("box.strengthTitle")
            }
          >
            <img className="mini-icon" src={CHARGE_STRENGTH_ICON} alt="" aria-hidden="true" />
            <span className="box-entry__metric-value">
              {fmtInt(prod.berry_strength + (prod.skill_strength ?? 0))}
            </span>
            {prod.skill_strength != null && (
              <img
                className="box-entry__ing-skill"
                src={statIcon("Main Skill Chance")}
                alt=""
                aria-hidden="true"
                title={t("card.skillTitle")}
              />
            )}
            <span className="sr-only">
              {prod.skill_strength != null
                ? t("box.strengthBreakdownAria", {
                    value: fmtInt(prod.berry_strength + prod.skill_strength),
                    berries: fmtInt(prod.berry_strength),
                    skill: fmtInt(prod.skill_strength),
                  })
                : t("box.strengthAria", { value: fmtInt(prod.berry_strength) })}
            </span>
          </div>
        )}
      </div>

      {/* Columna 5 — Producción de ingredientes: uno por línea, alineados entre
          Pokémon. */}
      <div
        className="box-entry__ingredients"
        title={
          prod
            ? t("box.ingredientsTitle", { total: fmt(prod.ingredients_total) })
            : t("box.ingredientsTitlePlain")
        }
      >
        {combined.length === 0 ? (
          <span className="box-entry__metric-value">{t("common.dash")}</span>
        ) : (
          combined.map((g) => (
            <span
              key={g.ingredient}
              className="box-entry__ing-pair"
              title={
                g.fromSkill > 0
                  ? `${ingredient(g.ingredient)} · ${t("card.normalTitle")} ${fmt(
                      g.fromNormal,
                    )} + ${t("card.skillTitle")} ${fmt(g.fromSkill)}`
                  : ingredient(g.ingredient)
              }
            >
              <img
                className="mini-icon"
                src={ingredientIcon(g.ingredient)}
                alt=""
                aria-hidden="true"
              />
              <span className="box-entry__metric-value">{fmt(g.total)}</span>
              {g.fromSkill > 0 && (
                <img
                  className="box-entry__ing-skill"
                  src={statIcon("Main Skill Chance")}
                  alt=""
                  aria-hidden="true"
                  title={t("card.skillTitle")}
                />
              )}
              <span className="sr-only">
                {g.fromSkill > 0
                  ? t("box.ingredientsBreakdownAria", {
                      value: fmt(g.total),
                      ingredient: ingredient(g.ingredient),
                      normal: fmt(g.fromNormal),
                      skill: fmt(g.fromSkill),
                    })
                  : t("box.ingredientsPlainAria", {
                      value: fmt(g.total),
                      ingredient: ingredient(g.ingredient),
                    })}
              </span>
            </span>
          ))
        )}
      </div>

      {/* Columna 6 — Skill: el ícono de la main skill UNA sola vez (a la izquierda,
          como encabezado del grupo) y al lado las cifras apiladas: nivel · disparos ·
          aporte. Así el aporte (energía, fragmentos, etc.) queda anclado bajo el
          ícono de la skill, sin repetirlo ni dejar el número huérfano. */}
      <div className="box-entry__skill" role="group" aria-label={t("box.skillAria")}>
        <span className="box-entry__skill-icon" title={skillName}>
          {skillIcon.kind === "img" ? (
            <img src={skillIcon.src} alt="" />
          ) : (
            <skillIcon.Component aria-hidden="true" />
          )}
          <span className="sr-only">{skillName}</span>
        </span>
        <div className="box-entry__skill-stats">
          <span className="box-entry__skill-stat" title={skillLv}>
            <span className="box-entry__metric-value" aria-hidden="true">{skillLv}</span>
            <span className="sr-only">{`${skillName} ${skillLv}`}</span>
          </span>
          {/* Disparos por día: "×N" (cuántas veces se activa la skill). La "×" hace
              de marcador en vez de un ícono propio. */}
          <span className="box-entry__skill-stat" title={t("box.triggersTitle")}>
            <span className="box-entry__metric-value">
              {prod ? `×${fmt(prod.skill_triggers)}` : t("common.dash")}
            </span>
            <span className="sr-only">
              {t("box.triggersAria", {
                value: prod ? fmt(prod.skill_triggers) : t("common.dash"),
              })}
            </span>
          </span>
          {/* Aporte de la main skill: energía, ingredientes al azar, etc. Repite el
              ícono de la skill en chico a la derecha del número, como "unidad" de qué
              produce (sin volver a ser un encabezado). */}
          {skillYield && (
            <span className="box-entry__skill-stat box-entry__skill-yield" title={skillYield.title}>
              {skillIcon.kind === "img" ? (
                <img className="box-entry__skill-yield-icon" src={skillIcon.src} alt="" aria-hidden="true" />
              ) : (
                <skillIcon.Component className="box-entry__skill-yield-icon" aria-hidden="true" />
              )}
              {skillYield.icon && (
                <img className="mini-icon" src={skillYield.icon} alt="" aria-hidden="true" />
              )}
              <span className="box-entry__metric-value">{skillYield.text}</span>
              <span className="sr-only">{skillYield.title}</span>
            </span>
          )}
        </div>
      </div>

      {/* Column 7 — level-up cost (PRD 0021). Every entry keeps the cell so the track
          stays aligned across Pokémon: at level 70+ it says the max is reached; empty
          only without production. On a phone it's a section of the expanded detail. */}
      {!isMobile &&
        (prod ? (
          <LevelUpCell
            member={member}
            specialty={species?.specialty}
            skill={skill}
            production={prod}
            layout="cell"
            tierBySubSkill={tierBySubSkill}
          />
        ) : (
          <div className="box-entry__levelup" />
        ))}

      {/* Acciones: overflow "···" con Comparar (primero) + Editar/Eliminar. */}
      <div className="box-entry__actions">
        <ActionMenu
          label={t("box.moreActions", { species: member.species })}
          items={[
            {
              label: t("box.compareMenu"),
              icon: <IconCompare />,
              ariaLabel: t("box.compareAria", { species: member.species }),
              onSelect: onCompare,
            },
            { label: t("common.edit"), icon: <IconEdit />, onSelect: onEdit },
            {
              label: t("member.delete"),
              icon: <IconTrash />,
              tone: "danger",
              separated: true,
              ariaLabel: t("member.deleteAria", { species: member.species }),
              onSelect: () => onDelete(member.id),
            },
          ]}
        />
      </div>
    </article>
  );
}
