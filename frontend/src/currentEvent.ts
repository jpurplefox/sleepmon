// The event running now, preloaded into Team Analysis's event bonus (PRD 0012).
// Update it each week by hand; set it to `null` when no event is running.
import type { EventEffect } from "./eventBonus";

export interface PresetEvent {
  name: string;
  /** Local start time (inclusive), as the game announces it. */
  start: Date;
  /** Local end time (exclusive). */
  end: Date;
  effects: Omit<EventEffect, "id">[];
}

// Running: New Year 2027, week 1 (Dec 28 – Jan 4). Every helper's main skill is 1.25× as likely
// to trigger and triggers 1 level higher. Not modeled: the Candy, Drowsy Power and Sleep EXP
// bonuses. Week 2 (Jan 4 – Jan 11, 4:00 a.m.) swaps these for final dish strength ×1.25:
// replace this preset with it on Jan 4.
export const CURRENT_EVENT: PresetEvent | null = {
  name: "New Year 2027 (Week 1)",
  start: new Date(2026, 11, 28, 4, 0),
  end: new Date(2027, 0, 4, 4, 0),
  effects: [
    { kind: "skill_trigger", value: 1.25, scope: { kind: "team" } },
    { kind: "skill_level", value: 1, scope: { kind: "team" } },
  ],
};

/** The preset's effects if it is running at `now`; otherwise none. */
export function presetEffects(
  event: PresetEvent | null,
  now: Date,
  newId: () => string,
): EventEffect[] {
  if (!event || now < event.start || now >= event.end) return [];
  return event.effects.map((e) => ({ id: newId(), ...e }));
}
