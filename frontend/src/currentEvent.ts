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

// Scheduled: Holiday 2026 (Dec 21 – Dec 28). Ice-type helpers bring 1 extra ingredient per
// ingredient help, and their main skills are 1.25× as likely to trigger and trigger 3 levels
// higher. Not modeled: Dream Shard bonuses, Rawst as a Snorlax favorite Berry, and the Candy
// Boost. No event touches production between Super Skill Week Part 4's end (Dec 14) and this one.
export const CURRENT_EVENT: PresetEvent | null = {
  name: "Holiday 2026",
  start: new Date(2026, 11, 21, 4, 0),
  end: new Date(2026, 11, 28, 4, 0),
  effects: [
    { kind: "extra_ingredients", value: 1, scope: { kind: "type", type: "Ice" } },
    { kind: "skill_trigger", value: 1.25, scope: { kind: "type", type: "Ice" } },
    { kind: "skill_level", value: 3, scope: { kind: "type", type: "Ice" } },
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
