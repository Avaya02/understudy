"use client";

import { useEffect, useState } from "react";
import { fetchJson } from "./api";

export type ApiState<T> =
  | { status: "loading" }
  | { status: "empty" }
  | { status: "error"; message: string }
  | { status: "ready"; data: T };

// Load one GET endpoint once. A 404 becomes "empty", so sections can say "nothing yet".
export function useApi<T>(path: string): ApiState<T> {
  const [state, setState] = useState<ApiState<T>>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    fetchJson<T>(path)
      .then((data) => {
        if (!cancelled) setState(data === null ? { status: "empty" } : { status: "ready", data });
      })
      .catch((error: Error) => {
        if (!cancelled) setState({ status: "error", message: apiErrorMessage(error) });
      });
    return () => {
      cancelled = true;
    };
  }, [path]);

  return state;
}

export function apiErrorMessage(error: Error): string {
  if (error instanceof TypeError) {
    return "The live model is offline right now. Clone the repo and run it on your own machine.";
  }
  return error.message;
}
