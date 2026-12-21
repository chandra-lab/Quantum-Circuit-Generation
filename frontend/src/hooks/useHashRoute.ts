import { useEffect, useState } from "react";

export type Route = "home" | "research";

export const ROUTE_HASHES: Record<Route, string> = {
  home: "#/",
  research: "#/research",
};

export function routeFromHash(hash: string): Route {
  return hash.replace(/^#\/?/, "").split(/[?/]/)[0] === "research" ? "research" : "home";
}

/** Hash routing needs no server rewrites, so nginx and Vite serve it unchanged. */
export function useHashRoute(): Route {
  const [route, setRoute] = useState<Route>(() => routeFromHash(window.location.hash));
  useEffect(() => {
    const onChange = () => setRoute(routeFromHash(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}
