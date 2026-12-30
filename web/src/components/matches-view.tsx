import { useDeferredValue, useMemo, useState } from "react";
import { AnimatePresence } from "motion/react";
import { Search } from "lucide-react";
import { MatchCard } from "@/components/match-card";
import { Radar } from "@/components/radar";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useSetStatus } from "@/hooks/use-applications";
import { useUrlParam } from "@/hooks/use-url-param";
import type { Application, Matches } from "@/lib/api";
import { filterMatches } from "@/lib/jobs";
import { cn } from "@/lib/utils";

interface MatchesViewProps {
  data: Matches;
  applications: Application[];
  days: string;
  onDays: (days: string) => void;
  onOpen: (key: string) => void;
}

export function MatchesView({ data, applications, days, onDays, onOpen }: MatchesViewProps) {
  const [role, setRole] = useUrlParam("role", "all");
  const [show, setShow] = useUrlParam("show", "open");
  const [search, setSearch] = useState("");
  const [active, setActive] = useState<string | null>(null);
  const deferredSearch = useDeferredValue(search);
  const setStatus = useSetStatus();

  const roles = useMemo(() => Object.keys(data.profiles), [data.profiles]);
  const byKey = useMemo(() => new Map(applications.map((a) => [a.job_key, a])), [applications]);
  const [open, hidden] = useMemo(() => {
    const isHidden = (key: string) => byKey.get(key)?.status === "hidden";
    return [data.matches.filter((m) => !isHidden(m.key)), data.matches.filter((m) => isHidden(m.key))];
  }, [data.matches, byKey]);

  const showHidden = show === "hidden";
  const listed = showHidden ? hidden : open;
  const visible = useMemo(() => filterMatches(listed, role, deferredSearch), [listed, role, deferredSearch]);
  const visibleKeys = useMemo(() => new Set(visible.map((m) => m.key)), [visible]);

  return (
    <div className="grid gap-x-10 gap-y-6 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
      <div className="mx-auto w-full max-w-md lg:sticky lg:top-6 lg:self-start">
        <Radar matches={data.matches} visible={visibleKeys} roles={roles} active={active} onActive={setActive} onOpen={onOpen} />
        <div role="group" aria-label="Role" className="mt-3 flex flex-wrap justify-center gap-2">
          {["all", ...roles].map((name) => (
            <button
              key={name}
              type="button"
              aria-pressed={role === name}
              onClick={() => setRole(name)}
              className={cn(
                "inline-flex h-9 cursor-pointer items-center gap-2 rounded-full border px-3.5 text-sm font-medium transition-colors outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50",
                role === name && "border-primary bg-primary text-primary-foreground hover:bg-primary",
              )}
            >
              {name !== "all" && <span className="size-2.5 rounded-full" style={{ background: `var(--role-${roles.indexOf(name)})` }} />}
              {name === "all" ? "All" : data.profiles[name]}
              <span className="tabular-nums opacity-70">
                {name === "all" ? listed.length : listed.filter((m) => m.profiles.includes(name)).length}
              </span>
            </button>
          ))}
        </div>
        {data.matches.some((m) => m.source === "himalayas") && (
          <p className="mt-4 text-center text-xs text-muted-foreground">
            Includes remote jobs from{" "}
            <a href="https://himalayas.app" target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">Himalayas</a>
          </p>
        )}
      </div>

      <section aria-label="Matching jobs" className="min-w-0">
        <div className="flex flex-wrap gap-2">
          <div className="relative min-w-48 flex-1">
            <Search className="pointer-events-none absolute top-2.5 left-3 size-4 text-muted-foreground" aria-hidden="true" />
            <Input type="search" aria-label="Search jobs" placeholder="Job title or company" value={search} onChange={(e) => setSearch(e.target.value)} className="h-9 bg-card pl-9" />
          </div>
          <Select value={days} onValueChange={onDays}>
            <SelectTrigger aria-label="Posted" className="bg-card data-[size=default]:h-9"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="3">Last 3 days</SelectItem>
              <SelectItem value="7">Last week</SelectItem>
              <SelectItem value="30">Last month</SelectItem>
            </SelectContent>
          </Select>
          {(hidden.length > 0 || showHidden) && (
            <Button variant={showHidden ? "default" : "ghost"} size="lg" aria-pressed={showHidden} onClick={() => setShow(showHidden ? "open" : "hidden")}>
              Hidden <span className="tabular-nums opacity-70">{hidden.length}</span>
            </Button>
          )}
        </div>

        <p className="sr-only" role="status">{visible.length} jobs shown</p>
        <ul className="mt-4 grid gap-2">
          <AnimatePresence initial={false} mode="popLayout">
            {visible.map((match) => (
              <MatchCard
                key={match.key}
                match={match}
                application={byKey.get(match.key)}
                role={Math.max(roles.indexOf(match.profiles[0]), 0)}
                active={active === match.key}
                onActive={setActive}
                onOpen={onOpen}
                onStatus={setStatus}
              />
            ))}
          </AnimatePresence>
        </ul>
        {visible.length === 0 && (
          <div className="rounded-xl border border-dashed px-6 py-14 text-center">
            <p className="font-semibold">{showHidden ? "No hidden jobs here" : "No jobs fit these filters"}</p>
            <p className="mt-1 text-sm text-muted-foreground">
              {data.last_fetched ? "Try another role, a longer time or a different search." : "Run “uv run jobradar fetch” to download jobs, then reload."}
            </p>
          </div>
        )}
      </section>
    </div>
  );
}
