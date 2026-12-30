import { useCallback, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { AddJobDialog } from "@/components/add-job-dialog";
import { ApplicationsView } from "@/components/applications-view";
import { ApplyByLinkDialog, ApplyStatus } from "@/components/apply";
import { JobSheet } from "@/components/job-sheet";
import { MatchesView } from "@/components/matches-view";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Toaster } from "@/components/ui/sonner";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useUrlParam } from "@/hooks/use-url-param";
import { applicationsQuery, matchesQuery } from "@/lib/api";
import { ago, type JobView } from "@/lib/jobs";

type Selected = { key: string } | { id: number } | null;

export function App() {
  const [view, setView] = useUrlParam("view", "matches");
  const [days, setDays] = useUrlParam("days", "30");
  const [selected, setSelected] = useState<Selected>(null);
  const matches = useQuery(matchesQuery(Number(days)));
  const applications = useQuery(applicationsQuery);
  const openMatch = useCallback((key: string) => setSelected({ key }), []);
  const openApplication = useCallback((id: number) => setSelected({ id }), []);

  const tracked = applications.data?.filter((a) => a.status !== "hidden").length;

  let job: JobView | null = null;
  if (selected && matches.data && applications.data) {
    const application = applications.data.find((a) => ("id" in selected ? a.id === selected.id : a.job_key === selected.key));
    const key = "key" in selected ? selected.key : application?.job_key;
    const match = matches.data.matches.find((m) => m.key === key);
    if (match || application) job = { match, application };
  }

  return (
    <MotionConfig reducedMotion="user">
      <Tabs value={view} onValueChange={setView} className="mx-auto min-h-dvh max-w-7xl gap-8 px-4 py-5 sm:px-8">
        <header className="flex flex-wrap items-center gap-x-6 gap-y-3">
          <div>
            <h1 className="text-2xl leading-none font-bold tracking-tight">JobRadar</h1>
            <p className="mt-1 text-xs text-muted-foreground">
              {matches.data?.last_fetched ? `Updated ${ago(matches.data.last_fetched)}` : "\u00a0"}
            </p>
          </div>
          <TabsList className="order-last w-full sm:order-none sm:w-auto group-data-horizontal/tabs:h-10">
            <TabsTrigger value="matches" className="px-4">Matches</TabsTrigger>
            <TabsTrigger value="applications" className="px-4">
              Applications {tracked ? <span className="tabular-nums opacity-70">{tracked}</span> : null}
            </TabsTrigger>
          </TabsList>
          <div className="ml-auto flex gap-2"><ApplyByLinkDialog /><AddJobDialog /></div>
        </header>
        <ApplyStatus />

        {matches.isError || applications.isError ? (
          <div role="alert" className="rounded-xl border border-dashed px-6 py-16 text-center">
            <p className="font-semibold">Can’t reach JobRadar</p>
            <p className="mt-1 text-sm text-muted-foreground">Start it with “uv run jobradar serve”, then try again.</p>
            <Button className="mt-4" onClick={() => { void matches.refetch(); void applications.refetch(); }}>Try again</Button>
          </div>
        ) : !matches.data || !applications.data ? (
          <div role="status" aria-label="Loading jobs" className="grid gap-10 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
            <Skeleton className="mx-auto aspect-square w-full max-w-md rounded-full" />
            <div className="grid content-start gap-2">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-19 rounded-xl" />)}</div>
          </div>
        ) : (
          <main>
            <TabsContent value="matches">
              <MatchesView data={matches.data} applications={applications.data} days={days} onDays={setDays} onOpen={openMatch} />
            </TabsContent>
            <TabsContent value="applications">
              <ApplicationsView applications={applications.data} onOpen={openApplication} />
            </TabsContent>
          </main>
        )}
      </Tabs>
      <JobSheet job={job} onClose={() => setSelected(null)} />
      <Toaster position="bottom-center" />
    </MotionConfig>
  );
}
