import { useState } from "react";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useAddApplication } from "@/hooks/use-applications";
import type { NewApplication } from "@/lib/api";
import { BOARD_STATUSES, STATUS_LABEL } from "@/lib/jobs";

const FIELDS = [
  { name: "title", label: "Job title", required: true },
  { name: "company", label: "Company", required: true },
  { name: "url", label: "Link to the job", type: "url", placeholder: "https://", required: true },
  { name: "location", label: "Location (optional)" },
];

export function AddJobDialog() {
  const [open, setOpen] = useState(false);
  const add = useAddApplication();

  // The browser checks required fields and the link before this runs.
  const submit = (form: FormData) =>
    add.mutate(Object.fromEntries(form) as unknown as NewApplication, { onSuccess: () => setOpen(false) });

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="lg" className="px-3.5"><Plus /> Add job</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add a job</DialogTitle>
          <DialogDescription>Track one you found on LinkedIn, Indeed or anywhere else.</DialogDescription>
        </DialogHeader>
        <form
          className="grid gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            submit(new FormData(event.currentTarget));
          }}
        >
          {FIELDS.map(({ name, label, ...input }) => (
            <div key={name} className="grid gap-1.5">
              <Label htmlFor={`add-${name}`}>{label}</Label>
              <Input id={`add-${name}`} name={name} maxLength={name === "url" ? undefined : 200} {...input} />
            </div>
          ))}
          <div className="grid gap-1.5">
            <Label htmlFor="add-status">Status</Label>
            <Select name="status" defaultValue="saved">
              <SelectTrigger id="add-status" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>
                {BOARD_STATUSES.map((status) => <SelectItem key={status} value={status}>{STATUS_LABEL[status]}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          <Button type="submit" size="lg" disabled={add.isPending}>Add job</Button>
        </form>
      </DialogContent>
    </Dialog>
  );
}
