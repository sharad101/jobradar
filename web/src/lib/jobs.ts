import type { Application, Match, Status } from "./api";

export const BOARD_STATUSES = ["saved", "applied", "interviewing", "offer", "rejected"] as const satisfies Status[];

export const STATUS_LABEL: Record<Status, string> = {
  saved: "Saved",
  applied: "Applied",
  interviewing: "Interviewing",
  offer: "Offer",
  rejected: "Rejected",
  hidden: "Hidden",
};

/** A job on screen: one of the matches, one being tracked, or both. */
export interface JobView {
  match?: Match;
  application?: Application;
}

const relative = new Intl.RelativeTimeFormat("en", { numeric: "auto" });

export function ago(date: string, now = Date.now()): string {
  const minutes = Math.round((new Date(date).getTime() - now) / 60_000);
  if (Math.abs(minutes) < 60) return relative.format(minutes, "minute");
  const hours = Math.round(minutes / 60);
  if (Math.abs(hours) < 24) return relative.format(hours, "hour");
  return relative.format(Math.round(hours / 24), "day");
}

/** Employer boards only give a web name, such as "trm-labs". */
export function companyName(name: string): string {
  return /^[a-z0-9-]+$/.test(name) ? name.replace(/(^|-)([a-z])/g, (_, dash, c) => (dash && " ") + c.toUpperCase()) : name;
}

const GOLDEN = 0.618034;

/**
 * Where a job sits on the radar, on a circle of radius 100. A better score is
 * closer to the centre and each role has its own slice. `turn` runs from 0 to 1,
 * clockwise from the top. Stepping by the golden ratio keeps neighbours apart.
 */
export function blipPosition(score: number, index: number, slice: number, slices: number) {
  const turn = (slice + 0.06 + 0.88 * ((index * GOLDEN) % 1)) / slices;
  const radius = 8 + (100 - score) * 0.88;
  const angle = turn * 2 * Math.PI;
  return { turn, x: radius * Math.sin(angle), y: -radius * Math.cos(angle) };
}

export function filterMatches(matches: Match[], role: string, search: string): Match[] {
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  return matches.filter((m) => {
    if (role !== "all" && !m.profiles.includes(role)) return false;
    const text = `${m.title} ${companyName(m.company)} ${m.location}`.toLowerCase();
    return words.every((word) => text.includes(word));
  });
}
