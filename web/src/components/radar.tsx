import { useMemo } from "react";
import type { Match } from "@/lib/api";
import { blipPosition, companyName } from "@/lib/jobs";
import { cn } from "@/lib/utils";

const RINGS = [75, 50, 25];

interface RadarProps {
  /** Every match, so a job keeps its place while filters change. */
  matches: Match[];
  visible: Set<string>;
  roles: string[];
  active: string | null;
  onActive: (key: string | null) => void;
  onOpen: (key: string) => void;
}

/** A picture of the list beside it. Screen readers and keyboards use the list. */
export function Radar({ matches, visible, roles, active, onActive, onOpen }: RadarProps) {
  const blips = useMemo(
    () =>
      matches.map((match, index) => {
        const role = Math.max(roles.indexOf(match.profiles[0]), 0);
        return { match, role, ...blipPosition(match.score, index, role, roles.length) };
      }),
    [matches, roles],
  );
  const current = matches.find((m) => m.key === active);

  return (
    <figure aria-hidden="true">
      <div className="relative">
        <div className="radar-sweep pointer-events-none absolute inset-[2.9%] rounded-full" />
        <svg viewBox="-106 -106 212 212" className="relative block w-full">
          <circle r="100" className="fill-card/60 stroke-border" strokeWidth="0.8" />
          {roles.length > 1 &&
            roles.map((role, i) => (
              <line key={role} y2="-100" transform={`rotate(${(i * 360) / roles.length})`} className="stroke-border" strokeWidth="0.6" />
            ))}
          {RINGS.map((score) => {
            const radius = 8 + (100 - score) * 0.88;
            return (
              <g key={score}>
                <circle r={radius} fill="none" className="stroke-border" strokeWidth="0.6" strokeDasharray="1.5 2" />
                <text y={-radius + 2} textAnchor="middle" className="fill-muted-foreground stroke-background text-[5.5px] font-medium [paint-order:stroke]" strokeWidth="3">
                  {score}
                </text>
              </g>
            );
          })}
          <circle r="1.6" className="fill-foreground" />
          {blips.map(({ match, role, turn, x, y }) => {
            const isActive = match.key === active;
            return (
              <g
                key={match.key}
                transform={`translate(${x} ${y})`}
                className={cn("cursor-pointer transition-opacity duration-300", !visible.has(match.key) && "pointer-events-none opacity-10")}
                onPointerEnter={() => onActive(match.key)}
                onPointerLeave={() => onActive(null)}
                onClick={() => onOpen(match.key)}
              >
                <circle r="6" fill="transparent" />
                {isActive && <circle r="6.5" fill="none" stroke={`var(--role-${role})`} strokeWidth="1" />}
                <circle
                  r={isActive ? 3.6 : 2.6}
                  fill={`var(--role-${role})`}
                  className="radar-blip stroke-background transition-[r] duration-150"
                  strokeWidth="0.7"
                  style={{ animationDelay: `${turn * 1.62}s` }}
                />
              </g>
            );
          })}
        </svg>
      </div>
      <figcaption className="mt-2 h-10 text-center text-sm text-balance">
        {current ? (
          <span className="line-clamp-2">
            <strong className="tabular-nums">{current.score}</strong> {current.title}, {companyName(current.company)}
          </span>
        ) : (
          <span className="text-muted-foreground">Closer to the centre is a better fit</span>
        )}
      </figcaption>
    </figure>
  );
}
