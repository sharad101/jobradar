import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "./app";
import type { Application, ApplyProgress, Match } from "./lib/api";
import { blipPosition, companyName, filterMatches } from "./lib/jobs";

const match = (key: string, title: string, profile: string): Match => ({
  key, title, source: "lever", company: "acme-labs", location: "Remote, US", workplace: "remote", salary: "",
  url: "https://example.com/job", posted_at: new Date().toISOString(), score: 80,
  reasons: [{ text: "Entry-level title", points: 10 }], profiles: [profile],
  form_url: key === "lever/1" ? "https://jobs.ashbyhq.com/acme/1/application" : null,
});
const matches = [match("lever/1", "Help Desk Technician", "it"), match("lever/2", "Support Agent", "service")];

let saved: Application[];
let failWrites: boolean;
let progress: ApplyProgress | null;
let refused: number;
let asked: { resume?: string };

beforeEach(() => {
  saved = [];
  failWrites = false;
  progress = null;
  refused = 0;
  history.replaceState(null, "", "/");
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    if (url.startsWith("/api/matches")) {
      return Response.json({ last_fetched: null, profiles: { it: "IT support", service: "Customer service" }, matches });
    }
    if (url === "/api/resumes") return Response.json(["Office", "Outdoors"]);
    if (url === "/api/apply") {
      if (init.method === "POST") {
        asked = JSON.parse(init.body as string);
        progress = { step: "ready", title: "Help Desk Technician", company: "Acme", resume: asked.resume ?? "Office", missing: ["Which shift?"], message: "" };
      }
      return Response.json(progress);
    }
    if (init.method === "GET") return Response.json(saved);
    if (failWrites) {
      refused++;
      return new Response(null, { status: 500 });
    }
    const body = JSON.parse(init.body as string);
    const event = { status: body.status ?? "saved", at: new Date().toISOString() };
    const old = saved.find((a) => url.endsWith(`/${a.id}`));
    const next = old
      ? { ...old, ...body }
      : { id: 1, job_key: body.job_key, title: "Help Desk Technician", company: "acme-labs", location: "", url: "https://example.com/job", notes: "", ...body, events: [event] };
    saved = [next];
    return Response.json(next);
  });
});

function open() {
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><App /></QueryClientProvider>);
  return userEvent.setup();
}

test("saving a match puts it on the applications board", async () => {
  const user = open();
  await user.click(await screen.findByRole("button", { name: "Save Help Desk Technician" }));
  await waitFor(() => expect(saved).toMatchObject([{ job_key: "lever/1", status: "saved" }]));
  await user.click(screen.getByRole("tab", { name: /Applications/ }));
  expect(await screen.findByRole("button", { name: "Drag Help Desk Technician" })).toBeInTheDocument();
});

test("a change the server refuses is put back", async () => {
  const user = open();
  failWrites = true;
  await user.click(await screen.findByRole("button", { name: "Hide Support Agent" }));
  expect(await screen.findByText(/That change was not saved/)).toBeInTheDocument();
  expect(await screen.findByRole("button", { name: "Hide Support Agent" })).toBeInTheDocument();
});

test("a note is saved even when the panel closes straight away", async () => {
  const user = open();
  await user.click(await screen.findByRole("button", { name: "Save Help Desk Technician" }));
  await waitFor(() => expect(saved).toHaveLength(1));
  await user.click(screen.getByRole("button", { name: "Help Desk Technician" }));
  await user.type(await screen.findByLabelText("Notes"), "Call Monday");
  await user.keyboard("{Escape}");
  await waitFor(() => expect(saved[0].notes).toBe("Call Monday"));
});

test("applying opens the form and lists what is left to answer", async () => {
  const user = open();
  await user.click(await screen.findByRole("button", { name: "Help Desk Technician" }));
  await user.click(await screen.findByRole("button", { name: "Apply" }));
  expect(await screen.findByText("Which shift?")).toBeInTheDocument();
  expect(screen.getByText(/click Submit there/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Support Agent" }));
  expect(await screen.findByRole("link", { name: /View job/ })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Apply" })).not.toBeInTheDocument();
});

test("the resume picked for a job is the one sent", async () => {
  const user = open();
  await user.click(await screen.findByRole("button", { name: "Help Desk Technician" }));
  (await screen.findByRole("combobox", { name: "Resume" })).focus();
  await user.keyboard("{Enter}");
  await user.click(await screen.findByRole("option", { name: "Outdoors" }));
  await user.click(screen.getByRole("button", { name: "Apply" }));
  expect(await screen.findByText("Resume: Outdoors")).toBeInTheDocument();
  expect(asked.resume).toBe("Outdoors");
});

test("a note the server refused is sent again when the panel closes", async () => {
  const user = open();
  await user.click(await screen.findByRole("button", { name: "Save Help Desk Technician" }));
  await waitFor(() => expect(saved).toHaveLength(1));
  await user.click(screen.getByRole("button", { name: "Help Desk Technician" }));
  failWrites = true;
  await user.type(await screen.findByLabelText("Notes"), "Call Monday");
  await waitFor(() => expect(refused).toBe(1), { timeout: 3000 });
  failWrites = false;
  await user.keyboard("{Escape}");
  await waitFor(() => expect(saved[0].notes).toBe("Call Monday"));
});

test("only a job listed in Matches can be hidden", async () => {
  const event = { status: "saved" as const, at: new Date().toISOString() };
  saved = [{ id: 1, job_key: null, title: "Added by hand", company: "Acme", location: "", url: "https://example.com", status: "saved", notes: "", events: [event], form_url: null }];
  const user = open();
  const statuses = async (job: string) => {
    await user.click(await screen.findByRole("button", { name: job }));
    (await screen.findByRole("combobox", { name: "Status" })).focus();
    await user.keyboard("{Enter}");
    const names = (await screen.findAllByRole("option")).map((o) => o.textContent);
    await user.keyboard("{Escape}{Escape}");
    return names;
  };
  expect(await statuses("Help Desk Technician")).toContain("Hidden");
  await user.click(await screen.findByRole("tab", { name: /Applications/ }));
  expect(await statuses("Added by hand")).not.toContain("Hidden");
});

test("the role filter is kept in the address", async () => {
  const user = open();
  await user.click(await screen.findByRole("button", { name: /IT support/ }));
  expect(location.search).toBe("?role=it");
  await waitFor(() => expect(screen.queryByRole("button", { name: "Support Agent" })).not.toBeInTheDocument());
});

test("better scores sit closer to the centre, inside their own slice", () => {
  const distance = (score: number) => { const { x, y } = blipPosition(score, 3, 1, 2); return Math.hypot(x, y); };
  expect(distance(95)).toBeLessThan(distance(60));
  expect(distance(0)).toBeLessThan(100);
  for (let i = 0; i < 50; i++) expect(blipPosition(50, i, 1, 2).x).toBeLessThan(0);
});

test("search looks at every word and at the readable company name", () => {
  expect(companyName("acme-labs")).toBe("Acme Labs");
  expect(companyName("ACME, Inc.")).toBe("ACME, Inc.");
  expect(filterMatches(matches, "all", "acme labs desk").map((m) => m.key)).toEqual(["lever/1"]);
});
