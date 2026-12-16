"use client";

import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "@/lib/api";
import type { Me } from "@/lib/types";

type State = { me: Me | null; error: ApiError | null; loading: boolean };

/** Loads the signed-in user from GET /me. */
export function useMe() {
  const [state, setState] = useState<State>({ me: null, error: null, loading: true });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    api<Me>("/me").then(
      (me) => active && setState({ me, error: null, loading: false }),
      (e) =>
        active &&
        setState({
          me: null,
          error: e instanceof ApiError ? e : new ApiError(0, "error", String(e)),
          loading: false,
        }),
    );
    return () => {
      active = false;
    };
  }, [version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { ...state, reload };
}

/** Where a signed-in user should land, based on their role and progress. */
export function homeFor(me: Me): string {
  if (me.role === "admin") return "/admin";
  if (me.role === "student") return "/student";
  if (me.role === "company") return "/company";
  return "/onboarding";
}
