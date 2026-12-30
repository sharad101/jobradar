import { useCallback, useSyncExternalStore } from "react";

function subscribe(onChange: () => void) {
  window.addEventListener("popstate", onChange);
  return () => window.removeEventListener("popstate", onChange);
}

/** State kept in the page address, so a refresh, a bookmark and the Back button all keep it. */
export function useUrlParam(name: string, fallback: string) {
  const value = useSyncExternalStore(subscribe, () => new URLSearchParams(location.search).get(name) ?? fallback);

  const setValue = useCallback(
    (next: string) => {
      const url = new URL(location.href);
      if (next === fallback) url.searchParams.delete(name);
      else url.searchParams.set(name, next);
      history.pushState(null, "", url);
      window.dispatchEvent(new PopStateEvent("popstate"));
    },
    [name, fallback],
  );

  return [value, setValue] as const;
}
