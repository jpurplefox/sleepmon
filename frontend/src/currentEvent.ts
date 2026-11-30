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

// Scheduled: Super Skill Week Part 4 (Dec 7 – Dec 14). Skills specialists' main skills are 1.5×
// as likely to trigger and trigger 3 levels higher. Not modeled: the Mini Candy Boost. New Moon
// Day #20 (Dec 8 – 11) doesn't touch production. Replace it with the next production-affecting
// event once this one ends.
export const CURRENT_EVENT: PresetEvent | null = {
  name: "Super Skill Week Part 4",
  start: new Date(2026, 11, 7, 4, 0),
  end: new Date(2026, 11, 14, 4, 0),
  effects: [
    { kind: "skill_trigger", value: 1.5, scope: { kind: "specialty", specialty: "Skills" } },
    { kind: "skill_level", value: 3, scope: { kind: "specialty", specialty: "Skills" } },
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
