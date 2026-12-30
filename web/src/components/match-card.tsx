import { memo } from "react";
import { motion } from "motion/react";
import { Bookmark, BookmarkCheck, EyeOff, Undo2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Application, Match, Status } from "@/lib/api";
import { ago, companyName, STATUS_LABEL, type JobView } from "@/lib/jobs";
import { cn } from "@/lib/utils";

interface MatchCardProps {
  match: Match;
  application?: Application;
  role: number;
  active: boolean;
  onActive: (key: string | null) => void;
  onOpen: (key: string) => void;
  onStatus: (change: JobView & { status: Status }) => void;
}

// memo: pointing at one job redraws two cards, not the whole list.
export const MatchCard = memo(function MatchCard({ match, application, role, active, onActive, onOpen, onStatus }: MatchCardProps) {
  const status = application?.status;
  const hidden = status === "hidden";

  return (
    <motion.li
      layout="position"
      exit={{ opacity: 0, x: 40 }}
      transition={{ duration: 0.2 }}
      onPointerEnter={() => onActive(match.key)}
      onPointerLeave={() => onActive(null)}
      className={cn(
        "relative flex items-center gap-4 rounded-xl border bg-card px-4 py-3.5 transition-colors has-[.job-title:focus-visible]:ring-3 has-[.job-title:focus-visible]:ring-ring/50",
        active && "border-ring/60 bg-muted/60",
      )}
    >
      <div className="w-10 shrink-0 text-center">
        <div className="text-2xl leading-none font-semibold tabular-nums">{match.score}</div>
        <div className="mt-2 h-1 overflow-hidden rounded-full bg-muted">
          <div className="h-full rounded-full" style={{ width: `${match.score}%`, background: `var(--role-${role})` }} />
        </div>
      </div>

      <div className="min-w-0 flex-1">
        <h3 className="leading-snug font-semibold text-pretty">
          <button type="button" className="job-title cursor-pointer text-left outline-none after:absolute after:inset-0" onClick={() => onOpen(match.key)}>
            {match.title}
          </button>
        </h3>
        <p className="mt-0.5 text-sm text-muted-foreground">
          {companyName(match.company)}
          <span className="mx-1.5" aria-hidden="true">·</span>
          {ago(match.posted_at)}
          {match.salary && <span className="block font-medium text-foreground sm:ml-3 sm:inline">{match.salary}</span>}
        </p>
      </div>

      <div className="relative z-10 flex shrink-0 items-center gap-1">
        {hidden ? (
          <Button variant="outline" onClick={() => onStatus({ match, application, status: "saved" })}>
            <Undo2 /> Save instead
          </Button>
        ) : status ? (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-secondary px-3 py-1 text-sm font-medium">
            <BookmarkCheck className="size-3.5" aria-hidden="true" /> {STATUS_LABEL[status]}
          </span>
        ) : (
          <>
            <Button variant="ghost" size="icon-lg" aria-label={`Hide ${match.title}`} title="Hide" onClick={() => onStatus({ match, status: "hidden" })}>
              <EyeOff />
            </Button>
            <Button variant="outline" size="icon-lg" aria-label={`Save ${match.title}`} title="Save" onClick={() => onStatus({ match, status: "saved" })}>
              <Bookmark />
            </Button>
          </>
        )}
      </div>
    </motion.li>
  );
});
