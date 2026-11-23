// A number that counts up from 0 when it appears.
import { animate, useInView } from "motion/react";
import { useEffect, useRef } from "react";

import { useCalm } from "./motionPrefs.js";

export default function CountUp({ value, duration = 1.1 }) {
  const ref = useRef(null);
  const seen = useInView(ref, { once: true });
  const calm = useCalm();
  const number = typeof value === "number";
  useEffect(() => {
    if (!number || !seen || calm || !ref.current) return undefined;
    const run = animate(0, value, { duration, ease: "easeOut", onUpdate: (v) => ref.current && (ref.current.textContent = Math.round(v).toLocaleString()) });
    return () => run.stop();
  }, [value, seen, calm, number, duration]);
  return <span ref={ref}>{number ? value.toLocaleString() : value}</span>;
}
