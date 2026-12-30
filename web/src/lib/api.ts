import { queryOptions } from "@tanstack/react-query";

export type Status = "saved" | "applied" | "interviewing" | "offer" | "rejected" | "hidden";

export interface Match {
  key: string;
  source: string;
  title: string;
  company: string;
  location: string;
  workplace: string;
  salary: string;
  url: string;
  posted_at: string;
  score: number;
  reasons: { text: string; points: number }[];
  profiles: string[];
  form_url: string | null;
}

export interface Matches {
  last_fetched: string | null;
  profiles: Record<string, string>;
  matches: Match[];
}

export interface Application {
  id: number;
  job_key: string | null;
  title: string;
  company: string;
  location: string;
  url: string;
  status: Status;
  notes: string;
  events: { status: Status; at: string }[];
  form_url: string | null;
}

/** The application form JobRadar has open in Chrome. */
export interface ApplyProgress {
  step: "opening" | "ready" | "applied" | "closed" | "failed";
  title: string;
  company: string;
  resume: string;
  missing: string[];
  message: string;
}

export type NewApplication = Pick<Application, "title" | "company" | "location" | "url" | "status">;

async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(`/api/${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) {
    const { detail } = await response.json().catch(() => ({}));
    throw new Error(typeof detail === "string" ? detail : `The server answered ${response.status}`);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

export const matchesQuery = (days: number) =>
  queryOptions({
    queryKey: ["matches", days],
    queryFn: () => request<Matches>(`matches?days=${days}`),
    placeholderData: (previous) => previous,
  });

export const applicationsQuery = queryOptions({
  queryKey: ["applications"],
  queryFn: () => request<Application[]>("applications"),
});

export const applyQuery = queryOptions({
  queryKey: ["apply"],
  queryFn: () => request<ApplyProgress | null>("apply"),
  retry: false, // a server without application details does not offer this
  refetchInterval: ({ state }) => (state.data && ["opening", "ready"].includes(state.data.step) ? 1500 : false),
  refetchIntervalInBackground: true, // Chrome is in front while the form is open
});

export const resumesQuery = queryOptions({
  queryKey: ["resumes"],
  queryFn: () => request<string[]>("resumes"),
  staleTime: Infinity, // only changes when the server restarts
});

export const api = {
  openForm: (url: string, job_key?: string | null, resume?: string) => request<null>("apply", "POST", { url, job_key, resume }),
  confirmApplied: () => request<void>("apply/confirm", "POST"),
  dismissApply: () => request<void>("apply", "DELETE"),
  trackMatch: (job_key: string, status: Status) =>
    request<Application>("applications", "POST", { job_key, status }),
  addApplication: (job: NewApplication) => request<Application>("applications", "POST", job),
  changeApplication: (id: number, change: { status?: Status; notes?: string }) =>
    request<Application>(`applications/${id}`, "PATCH", change),
  removeApplication: (id: number) => request<void>(`applications/${id}`, "DELETE"),
};
