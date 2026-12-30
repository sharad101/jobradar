import { useCallback, useEffect, useRef } from "react";

/** Calls `save` once typing pauses, and right away if the field closes first. */
export function useAutosave(value: string, save: (value: string) => void, delay = 600) {
  const saved = useRef(value);
  const latest = useRef({ value, save });

  useEffect(() => {
    latest.current = { value, save };
  }, [value, save]);

  const flush = useCallback(() => {
    if (latest.current.value === saved.current) return;
    saved.current = latest.current.value;
    latest.current.save(latest.current.value);
  }, []);

  useEffect(() => {
    const timer = setTimeout(flush, delay);
    return () => clearTimeout(timer);
  }, [value, delay, flush]);

  useEffect(() => flush, [flush]);
}
