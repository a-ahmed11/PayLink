import { useCallback, useEffect, useRef, useState } from "react";
import { errorMessage } from "../lib/api";

export interface ApiState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  reload: () => void;
}

/** Fetches on mount and whenever `deps` change; ignores stale responses. */
export function useApi<T>(fetcher: () => Promise<T>, deps: unknown[]): ApiState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const latest = useRef(0);

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(fetcher, deps);

  useEffect(() => {
    const id = ++latest.current;
    setLoading(true);
    setError(null);
    run()
      .then((d) => { if (id === latest.current) setData(d); })
      .catch((e) => { if (id === latest.current) setError(errorMessage(e)); })
      .finally(() => { if (id === latest.current) setLoading(false); });
  }, [run, tick]);

  return { data, loading, error, reload: () => setTick((t) => t + 1) };
}
