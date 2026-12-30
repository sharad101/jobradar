import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, applicationsQuery, type Application, type NewApplication, type Status } from "@/lib/api";
import { STATUS_LABEL, type JobView } from "@/lib/jobs";

const KEY = applicationsQuery.queryKey;

/**
 * Shows a change at once, then sends it. If the server refuses, the old list
 * comes back. The shared scope sends changes one at a time, in order.
 */
function useApplicationMutation<Data, Variables>(options: {
  send: (variables: Variables) => Promise<Data>;
  preview: (list: Application[], variables: Variables) => Application[];
  onSuccess?: (data: Data, variables: Variables) => void;
}) {
  const client = useQueryClient();
  return useMutation({
    mutationKey: KEY,
    scope: { id: "applications" },
    mutationFn: options.send,
    onMutate: async (variables: Variables) => {
      await client.cancelQueries({ queryKey: KEY });
      const before = client.getQueryData(KEY);
      client.setQueryData(KEY, (list) => list && options.preview(list, variables));
      return { before };
    },
    onSuccess: options.onSuccess,
    onError: (_error, _variables, result) => {
      client.setQueryData(KEY, result?.before);
      toast.error("That change was not saved. Check that JobRadar is still running, then try again.");
    },
    onSettled: () => {
      // Only the last change in a row reloads the list, so earlier ones cannot flicker.
      if (client.isMutating({ mutationKey: KEY }) === 1) return client.invalidateQueries({ queryKey: KEY });
    },
  });
}

export function useRemoveApplication() {
  return useApplicationMutation({
    send: (id: number) => api.removeApplication(id),
    preview: (list, id) => list.filter((a) => a.id !== id),
  }).mutate;
}

export function useSaveNotes() {
  return useApplicationMutation({
    send: ({ id, notes }: { id: number; notes: string }) => api.changeApplication(id, { notes }),
    preview: (list, { id, notes }) => list.map((a) => (a.id === id ? { ...a, notes } : a)),
  }).mutateAsync;
}

export function useAddApplication() {
  return useApplicationMutation({
    send: (job: NewApplication) => api.addApplication(job),
    preview: (list) => list,
    onSuccess: (_data, job) => toast.success(`${job.title} added to ${STATUS_LABEL[job.status]}`),
  });
}

type StatusChange = JobView & { status: Status; quiet?: boolean };

export function useSetStatus() {
  const remove = useRemoveApplication();
  const { mutate } = useApplicationMutation({
    send: ({ match, application, status }: StatusChange) =>
      // A preview row has no real id yet, so it is still sent by job key.
      application && application.id > 0
        ? api.changeApplication(application.id, { status })
        : api.trackMatch(match!.key, status),
    preview: (list, { match, application, status }) => {
      const event = { status, at: new Date().toISOString() };
      const existing = application ?? list.find((a) => a.job_key === match?.key);
      if (existing) {
        return list.map((a) => (a.id === existing.id ? { ...a, status, events: [...a.events, event] } : a));
      }
      const { key, title, company, location, url, form_url } = match!;
      return [{ id: -Date.now(), job_key: key, title, company, location, url, form_url, status, notes: "", events: [event] }, ...list];
    },
    onSuccess: (saved, { application, status, quiet }) => {
      if (quiet) return;
      toast(status === "hidden" ? "Job hidden" : `Moved to ${STATUS_LABEL[status]}`, {
        description: saved.title,
        action: {
          label: "Undo",
          onClick: () =>
            application ? mutate({ application: saved, status: application.status, quiet: true }) : remove(saved.id),
        },
      });
    },
  });
  return mutate;
}
