// A tiny router: the page is chosen by the part of the address after "#",
// e.g. "#/voice-lab" or "#/projects/my-video/captions". The browser's Back and
// Forward buttons work, and every page can be bookmarked.
import { useEffect, useState } from "react";

function current() {
  return window.location.hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
}

export function useRoute() {
  const [parts, setParts] = useState(current);
  useEffect(() => {
    const update = () => {
      setParts(current());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return parts;
}

export function go(path) {
  window.location.hash = path.startsWith("/") ? path : `/${path}`;
}

export function href(path) {
  return `#${path.startsWith("/") ? path : `/${path}`}`;
}
