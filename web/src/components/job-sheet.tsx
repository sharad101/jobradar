import { useId, useState } from "react";
import { ExternalLink } from "lucide-react";
import { ResumePicker } from "@/components/apply";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { useSaveNotes, useSetStatus } from "@/hooks/use-applications";
import { useOpenForm } from "@/hooks/use-apply";
import { useAutosave } from "@/hooks/use-autosave";
import type { Application, Match, Status } from "@/lib/api";
import { BOARD_STATUSES, companyName, STATUS_LABEL, type JobView } from "@/lib/jobs";
import { cn } from "@/lib/utils";

const day = new Intl.DateTimeFormat("en", { dateStyle: "medium" });

function ScoreBreakdown({ match }: { match: Match }) {
  return (
    <section>
      <h3 className="flex items-baseline justify-between font-semibold">
        Why it scored <span className="text-2xl tabular-nums">{match.score}</span>
      </h3>
      <ul className="mt-2 divide-y">
        {match.reasons.map(({ text, points }) => (
          <li key={text} className="flex justify-between gap-4 py-2">
            <span className="text-pretty">{text}</span>
            <span className={cn("shrink-0 font-semibold tabular-nums", points === 0 && "font-normal text-muted-foreground", points < 0 && "text-destructive")}>
              {points > 0 ? `+${points}` : points < 0 ? `−${-points}` : "0"}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Notes({ application }: { application: Application }) {
  const id = useId();
  const saveNotes = useSaveNotes();
  const [text, setText] = useState(application.notes);
  useAutosave(text, (notes) => saveNotes({ id: application.id, notes }));
  return (
    <section>
      <Label htmlFor={id} className="font-semibold">Notes</Label>
      <Textarea id={id} value={text} maxLength={5000} onChange={(e) => setText(e.target.value)} placeholder="Contact names, questions to ask, follow-up dates" className="mt-2 min-h-28" />
      <p className="mt-1 text-xs text-muted-foreground">Saves as you type</p>
    </section>
  );
}

function History({ events }: Pick<Application, "events">) {
  return (
    <section>
      <h3 className="font-semibold">History</h3>
      <ol className="mt-3 ml-1 border-l">
        {events.map(({ status, at }) => (
          <li key={at} className="relative flex justify-between gap-4 pb-3 pl-5 last:pb-0">
            <span className="absolute top-1.5 -left-[4.5px] size-2 rounded-full bg-primary" aria-hidden="true" />
            {STATUS_LABEL[status]}
            <time dateTime={at} className="text-muted-foreground">{day.format(new Date(at))}</time>
          </li>
        ))}
      </ol>
    </section>
  );
}

function JobDetails({ match, application, onClose }: JobView & { onClose: () => void }) {
  const setStatus = useSetStatus();
  const openForm = useOpenForm();
  const [resume, setResume] = useState<string>();
  const notApplied = !application || application.status === "saved" || application.status === "hidden";
  const formUrl = notApplied && (match?.form_url ?? application?.form_url);
  const job = (match ?? application)!;
  const where = [companyName(job.company), job.location].filter(Boolean).join(", ");
  return (
    <>
      <SheetHeader className="gap-1 pr-12 pb-0">
        <SheetTitle className="text-xl leading-tight font-semibold text-balance">{job.title}</SheetTitle>
        <SheetDescription>{where}</SheetDescription>
        {match?.salary && <p className="font-medium">{match.salary}</p>}
      </SheetHeader>
      <div className="flex flex-1 flex-col gap-7 overflow-y-auto px-4 pb-6">
        <div className="flex flex-wrap gap-2">
          {formUrl && (
            <Button size="lg" className="px-4" disabled={openForm.isPending} onClick={() => openForm.mutate({ url: formUrl, jobKey: match?.key ?? application?.job_key, resume }, { onSuccess: onClose })}>
              Apply
            </Button>
          )}
          {formUrl && <ResumePicker value={resume} onChange={setResume} />}
          <Button asChild size="lg" variant={formUrl ? "outline" : "default"} className="px-4">
            <a href={job.url} target="_blank" rel="noopener noreferrer">
              View job{match?.source === "himalayas" && " on Himalayas"} <ExternalLink />
            </a>
          </Button>
          <Select value={application?.status ?? ""} onValueChange={(status) => setStatus({ match, application, status: status as Status })}>
            <SelectTrigger aria-label="Status" className="min-w-36 data-[size=default]:h-9"><SelectValue placeholder="Not tracked" /></SelectTrigger>
            <SelectContent>
              {/* Hidden jobs are listed under Matches, so a job that is not there could not be found again. */}
              {[...BOARD_STATUSES, ...(match ? ["hidden" as const] : [])].map((status) => (
                <SelectItem key={status} value={status}>{STATUS_LABEL[status]}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        {application && application.id > 0 && <Notes key={application.id} application={application} />}
        {match && <ScoreBreakdown match={match} />}
        {application && <History events={application.events} />}
      </div>
    </>
  );
}

export function JobSheet({ job, onClose }: { job: JobView | null; onClose: () => void }) {
  return (
    <Sheet open={job !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="data-[side=right]:w-full data-[side=right]:sm:max-w-md">{job && <JobDetails {...job} onClose={onClose} />}</SheetContent>
    </Sheet>
  );
}
