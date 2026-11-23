// A card with a soft light that follows the mouse, and a glowing edge near the cursor.
import { motion, useMotionTemplate, useMotionValue } from "motion/react";

import { useCalm } from "./motionPrefs.js";

export default function SpotlightCard({ as: Tag = "div", className = "", color = "rgba(56,189,248,0.13)", edge = "rgba(125,211,252,0.6)", radius = 380, children, ...rest }) {
  const x = useMotionValue(-500);
  const y = useMotionValue(-500);
  const calm = useCalm();
  const glow = useMotionTemplate`radial-gradient(${radius}px circle at ${x}px ${y}px, ${color}, transparent 70%)`;
  const rim = useMotionTemplate`radial-gradient(${radius * 0.6}px circle at ${x}px ${y}px, ${edge}, transparent 70%)`;
  const move = (event) => {
    const box = event.currentTarget.getBoundingClientRect();
    x.set(event.clientX - box.left);
    y.set(event.clientY - box.top);
  };
  return (
    <Tag onMouseMove={calm ? undefined : move} className={`group/spot relative ${className}`} {...rest}>
      {!calm && (
        <>
          <motion.div aria-hidden className="pointer-events-none absolute inset-0 rounded-[inherit] opacity-0 transition-opacity duration-300 group-hover/spot:opacity-100" style={{ background: glow }} />
          <motion.div
            aria-hidden
            className="pointer-events-none absolute inset-0 rounded-[inherit] opacity-0 transition-opacity duration-300 group-hover/spot:opacity-100"
            style={{ background: rim, padding: 1, WebkitMask: "linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0)", WebkitMaskComposite: "xor", maskComposite: "exclude" }}
          />
        </>
      )}
      {children}
    </Tag>
  );
}
