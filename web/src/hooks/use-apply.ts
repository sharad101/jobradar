import { useEffect } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, applicationsQuery, applyQuery } from "@/lib/api";

const showError = (error: Error) => toast.error(error.message);

/** What the form open in Chrome is doing. Reloads the applications once one is sent. */
export function useApplyProgress() {
  const client = useQueryClient();
  const progress = useQuery(applyQuery);
  const step = progress.data?.step;
  useEffect(() => {
    if (step === "applied") void client.invalidateQueries({ queryKey: applicationsQuery.queryKey });
  }, [client, step]);
  return progress;
}

export function useOpenForm() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ url, jobKey, resume }: { url: string; jobKey?: string | null; resume?: string }) => api.openForm(url, jobKey, resume),
    onSuccess: () => client.invalidateQueries({ queryKey: applyQuery.queryKey }),
    onError: showError,
  });
}

export function useAnswerApply() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (answer: "confirm" | "dismiss") => (answer === "confirm" ? api.confirmApplied() : api.dismissApply()),
    onSuccess: () => Promise.all([
      client.invalidateQueries({ queryKey: applyQuery.queryKey }),
      client.invalidateQueries({ queryKey: applicationsQuery.queryKey }),
    ]),
    onError: showError,
  });
}
