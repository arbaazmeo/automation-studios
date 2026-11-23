// The living background behind every page: slow drifting colour clouds, a faint grid, and
// a soft light that follows the mouse. Pure decoration (never catches clicks).
import { motion, useMotionValue, useSpring } from "motion/react";
import { useEffect } from "react";

import { useCalm } from "./motionPrefs.js";

export default function AuroraBackground({ still = false }) {
  const calm = useCalm() || still;
  const x = useSpring(useMotionValue(-400), { stiffness: 60, damping: 20, mass: 1 });
  const y = useSpring(useMotionValue(-400), { stiffness: 60, damping: 20, mass: 1 });
  useEffect(() => {
    if (calm) return undefined;
    const move = (e) => {
      x.set(e.clientX - 300);
      y.set(e.clientY - 300);
    };
    window.addEventListener("pointermove", move, { passive: true });
    return () => window.removeEventListener("pointermove", move);
  }, [calm, x, y]);
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
      <div className={`aurora-blob left-[-10%] top-[-15%] h-[46rem] w-[46rem] bg-blue-600/[0.14] ${calm ? "" : "aurora-a"}`} />
      <div className={`aurora-blob right-[-12%] top-[10%] h-[40rem] w-[40rem] bg-teal-500/[0.09] ${calm ? "" : "aurora-b"}`} />
      <div className={`aurora-blob bottom-[-20%] left-[25%] h-[44rem] w-[44rem] bg-sky-500/[0.11] ${calm ? "" : "aurora-c"}`} />
      <div className="absolute inset-0 bg-grid [mask-image:radial-gradient(ellipse_at_50%_0%,#000_20%,transparent_75%)]" />
      {!calm && <motion.div className="absolute h-[600px] w-[600px] rounded-full bg-[radial-gradient(circle,rgba(125,211,252,0.07),transparent_65%)]" style={{ x, y }} />}
    </div>
  );
}
