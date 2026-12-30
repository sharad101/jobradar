import { useState } from "react";
import { Link } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAnswerApply, useApplyProgress, useOpenForm } from "@/hooks/use-apply";

export function ApplyByLinkDialog() {
  const [open, setOpen] = useState(false);
  const openForm = useOpenForm();
  const { isSuccess: available } = useApplyProgress();
  if (!available) return null;
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="lg" variant="outline" className="px-3.5"><Link /> Apply by link</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Apply by link</DialogTitle>
          <DialogDescription>Paste the employer’s Greenhouse or Ashby link. JobRadar fills in the form, and you submit it.</DialogDescription>
        </DialogHeader>
        <form
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            const url = String(new FormData(event.currentTarget).get("url"));
            openForm.mutate({ url }, { onSuccess: () => setOpen(false) });
          }}
        >
          <div className="grid gap-1.5">
            <Label htmlFor="apply-url">Link to the job</Label>
            <Input id="apply-url" name="url" type="url" required placeholder="https://job-boards.greenhouse.io/…" />
          </div>
          <Button type="submit" size="lg" disabled={openForm.isPending}>Fill in the form</Button>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function ApplyStatus() {
  const { data: progress } = useApplyProgress();
  const answer = useAnswerApply();
  if (!progress) return null;
  const { step, title, company, missing, message } = progress;
  const job = title && `${title}, ${company}`;
  return (
    <section role="status" aria-label="Application in progress" className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3 rounded-xl border bg-card px-5 py-4">
      <div className="min-w-0 flex-1 basis-72">
        <p className="font-semibold">
          {step === "opening" && "Opening the form in Chrome…"}
          {step === "ready" && "Check the form in Chrome, then click Submit there"}
          {step === "applied" && "Application sent"}
          {step === "closed" && "The form was closed. Did you submit it?"}
          {step === "failed" && message}
        </p>
        {job && <p className="text-sm text-muted-foreground">{job}</p>}
        {step === "ready" && (missing.length === 0 ? (
          <p className="mt-2 text-sm">Every required question is filled in.</p>
        ) : (
          <>
            <p className="mt-2 text-sm font-medium">{missing.length === 1 ? "1 question needs" : `${missing.length} questions need`} you:</p>
            <ul className="mt-1 list-disc pl-5 text-sm">{missing.map((question, i) => <li key={i}>{question}</li>)}</ul>
          </>
        ))}
      </div>
      {step === "closed" && (
        <div className="flex gap-2">
          <Button onClick={() => answer.mutate("confirm")} disabled={answer.isPending}>Yes, mark as applied</Button>
          <Button variant="outline" onClick={() => answer.mutate("dismiss")} disabled={answer.isPending}>No</Button>
        </div>
      )}
      {(step === "applied" || step === "failed") && <Button variant="outline" onClick={() => answer.mutate("dismiss")}>Dismiss</Button>}
    </section>
  );
}
