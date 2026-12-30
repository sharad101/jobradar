import { useMemo } from "react";
import { DragDropProvider, useDraggable, useDroppable } from "@dnd-kit/react";
import { GripVertical, MoreHorizontal, StickyNote } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuRadioGroup,
  DropdownMenuRadioItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useRemoveApplication, useSetStatus } from "@/hooks/use-applications";
import type { Application, Status } from "@/lib/api";
import { ago, BOARD_STATUSES, companyName, STATUS_LABEL } from "@/lib/jobs";
import { cn } from "@/lib/utils";

interface CardActions {
  onOpen: (id: number) => void;
  onStatus: (application: Application, status: Status) => void;
  onRemove: (id: number) => void;
}

function ApplicationCard({ application, onOpen, onStatus, onRemove }: CardActions & { application: Application }) {
  const { ref, handleRef, isDragging } = useDraggable({ id: application.id });
  return (
    <li ref={ref} className={cn("relative rounded-lg border bg-card p-3 pl-8 hover:border-ring/60", isDragging && "z-20 shadow-lg")}>
      <button
        ref={handleRef}
        type="button"
        aria-label={`Drag ${application.title}`}
        className="absolute top-3 left-1.5 z-10 cursor-grab touch-none rounded p-0.5 text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 active:cursor-grabbing"
      >
        <GripVertical className="size-4" />
      </button>
      <h3 className="pr-7 text-sm leading-snug font-semibold text-pretty">
        <button type="button" className="cursor-pointer rounded text-left outline-none after:absolute after:inset-0 focus-visible:ring-3 focus-visible:ring-ring/50" onClick={() => onOpen(application.id)}>
          {application.title}
        </button>
      </h3>
      <p className="mt-1 text-sm text-muted-foreground">{companyName(application.company)}</p>
      <p className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
        {ago(application.events.at(-1)!.at)}
        {application.notes && <StickyNote className="size-3.5" aria-label="Has a note" />}
      </p>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" className="absolute top-1.5 right-1.5 z-10" aria-label={`Options for ${application.title}`}>
            <MoreHorizontal />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-44">
          <DropdownMenuLabel>Move to</DropdownMenuLabel>
          <DropdownMenuRadioGroup value={application.status} onValueChange={(value) => onStatus(application, value as Status)}>
            {BOARD_STATUSES.map((status) => (
              <DropdownMenuRadioItem key={status} value={status}>{STATUS_LABEL[status]}</DropdownMenuRadioItem>
            ))}
          </DropdownMenuRadioGroup>
          <DropdownMenuSeparator />
          <DropdownMenuItem variant="destructive" onSelect={() => onRemove(application.id)}>Stop tracking</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </li>
  );
}

function Column({ status, applications, ...actions }: CardActions & { status: Status; applications: Application[] }) {
  const { ref, isDropTarget } = useDroppable({ id: status });
  return (
    <section
      ref={ref}
      aria-label={STATUS_LABEL[status]}
      className={cn("flex flex-col rounded-xl bg-muted/70 p-2 transition-colors lg:min-h-96", isDropTarget && "bg-secondary ring-2 ring-ring/60")}
    >
      <h2 className="flex items-baseline justify-between px-2 pt-1.5 pb-2.5 text-sm font-semibold">
        {STATUS_LABEL[status]}
        <span className="text-muted-foreground tabular-nums">{applications.length}</span>
      </h2>
      <ul className="grid gap-2">
        {applications.map((application) => <ApplicationCard key={application.id} application={application} {...actions} />)}
      </ul>
    </section>
  );
}

export function ApplicationsView({ applications, onOpen }: { applications: Application[]; onOpen: (id: number) => void }) {
  const setStatus = useSetStatus();
  const remove = useRemoveApplication();
  const columns = useMemo(() => Map.groupBy(applications, (a) => a.status), [applications]);

  const move = (application: Application, status: Status) => {
    if (application.status !== status) setStatus({ application, status });
  };
  // Removing also deletes the notes and history, so check first.
  const confirmRemove = (id: number) => {
    if (window.confirm("Stop tracking this job? Its notes and history will be deleted.")) remove(id);
  };

  if (!BOARD_STATUSES.some((status) => columns.has(status))) {
    return (
      <div className="rounded-xl border border-dashed px-6 py-16 text-center">
        <p className="font-semibold">Nothing tracked yet</p>
        <p className="mt-1 text-sm text-muted-foreground">Save a match, or use “Add job” for one you found on another site.</p>
      </div>
    );
  }
  return (
    <DragDropProvider
      onDragEnd={({ operation, canceled }) => {
        const application = applications.find((a) => a.id === operation.source?.id);
        if (!canceled && application && operation.target) move(application, operation.target.id as Status);
      }}
    >
      <div className="grid gap-3 md:grid-cols-3 lg:grid-cols-5">
        {BOARD_STATUSES.map((status) => (
          <Column key={status} status={status} applications={columns.get(status) ?? []} onOpen={onOpen} onStatus={move} onRemove={confirmRemove} />
        ))}
      </div>
    </DragDropProvider>
  );
}
