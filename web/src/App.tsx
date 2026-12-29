import { useEffect, useState } from "react";

type Match = {
  id: string;
  title: string;
  company: string;
  location: string;
  workplace: string;
  url: string;
  posted_at: string;
  score: number;
  reasons: string[];
  profiles: string[];
};

type Results = {
  last_fetched: string | null;
  profiles: Record<string, string>;
  matches: Match[];
};

const date = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });
const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export default function App() {
  const [results, setResults] = useState<Results | null>(null);
  const [failed, setFailed] = useState(false);
  const [days, setDays] = useState(30);
  const [profile, setProfile] = useState("");
  const [search, setSearch] = useState("");
  const [remoteOnly, setRemoteOnly] = useState(false);

  useEffect(() => {
    // Cancel the old request if the user picks another date range before it finishes.
    const request = new AbortController();
    fetch(`/api/matches?days=${days}`, { signal: request.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json();
      })
      .then((data: Results) => {
        setResults(data);
        setFailed(false);
      })
      .catch(() => {
        if (!request.signal.aborted) setFailed(true);
      });
    return () => request.abort();
  }, [days]);

  const words = search.toLowerCase().split(/\s+/);
  const shown = (results?.matches ?? []).filter((match) => {
    const text = `${match.title} ${match.company} ${match.location}`.toLowerCase();
    return (
      (!profile || match.profiles.includes(profile)) &&
      (!remoteOnly || match.workplace === "remote") &&
      words.every((word) => text.includes(word))
    );
  });

  function clearFilters() {
    setProfile("");
    setSearch("");
    setRemoteOnly(false);
  }

  return (
    <>
      <header>
        <h1>JobRadar</h1>
        {results?.last_fetched && (
          <p>Jobs last downloaded {dateTime.format(new Date(results.last_fetched))}</p>
        )}
      </header>

      <main>
        <form className="filters" onSubmit={(event) => event.preventDefault()}>
          <label className="search">
            Search
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Title, company or place"
            />
          </label>
          <label>
            Role
            <select value={profile} onChange={(event) => setProfile(event.target.value)}>
              <option value="">All roles</option>
              {Object.entries(results?.profiles ?? {}).map(([name, label]) => (
                <option key={name} value={name}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Posted
            <select value={days} onChange={(event) => setDays(Number(event.target.value))}>
              <option value={3}>Last 3 days</option>
              <option value={7}>Last 7 days</option>
              <option value={14}>Last 14 days</option>
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
            </select>
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={remoteOnly}
              onChange={(event) => setRemoteOnly(event.target.checked)}
            />
            Remote only
          </label>
        </form>

        {failed ? (
          <p className="notice" role="alert">
            Could not load jobs. Check that <code>uv run jobradar serve</code> is still running, then
            reload this page.
          </p>
        ) : !results ? (
          <p className="notice">Loading jobs…</p>
        ) : !results.last_fetched ? (
          <p className="notice">
            No jobs saved yet. Run <code>uv run jobradar fetch</code> in a terminal, then reload this
            page.
          </p>
        ) : (
          <>
            <p className="count" role="status">
              {shown.length} {shown.length === 1 ? "match" : "matches"}
            </p>
            {shown.length === 0 && (
              <p className="notice">
                Nothing fits these filters. Try a longer date range
                {(profile || search || remoteOnly) && (
                  <>
                    {" "}
                    or{" "}
                    <button type="button" onClick={clearFilters}>
                      clear the other filters
                    </button>
                  </>
                )}
                .
              </p>
            )}
            <ul>
              {shown.map((match) => (
                <li key={match.id}>
                  <div className="score">
                    <strong>{match.score}</strong> score
                  </div>
                  <div>
                    <h2>
                      <a href={match.url} target="_blank" rel="noreferrer">
                        {match.title}
                      </a>
                    </h2>
                    <p>
                      <span className="company">{match.company}</span>,{" "}
                      {match.location || "location not stated"}
                    </p>
                    <p className="reasons">{match.reasons.join("; ")}</p>
                  </div>
                  <time dateTime={match.posted_at}>{date.format(new Date(match.posted_at))}</time>
                </li>
              ))}
            </ul>
          </>
        )}
      </main>
    </>
  );
}
