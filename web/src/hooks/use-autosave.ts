import { useCallback, useEffect, useRef } from "react";

/**
 * Calls `save` once typing pauses, and right away if the field closes first.
 * A save that fails is sent again at the next change, or when the field closes.
 */
export function useAutosave(value: string, save: (value: string) => Promise<unknown>, delay = 600) {
  const saved = useRef(value); // what the server has confirmed
  const sent = useRef(value);
  const latest = useRef({ value, save });

  useEffect(() => {
    latest.current = { value, save };
  }, [value, save]);

  const flush = useCallback(() => {
    const { value, save } = latest.current;
    if (value === sent.current) return;
    sent.current = value;
    save(value).then(
      () => { saved.current = value; },
      () => { if (sent.current === value) sent.current = saved.current; },
    );
  }, []);

  useEffect(() => {
    const timer = setTimeout(flush, delay);
    return () => clearTimeout(timer);
  }, [value, delay, flush]);

  useEffect(() => flush, [flush]);
}
