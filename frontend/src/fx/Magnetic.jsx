// Pulls its content a little toward the mouse when it comes near (for big buttons).
import { motion, useMotionValue, useSpring } from "motion/react";

import { useCalm } from "./motionPrefs.js";

export default function Magnetic({ children, strength = 0.25, className = "" }) {
  const x = useSpring(useMotionValue(0), { stiffness: 250, damping: 18 });
  const y = useSpring(useMotionValue(0), { stiffness: 250, damping: 18 });
  const calm = useCalm();
  const move = (event) => {
    const box = event.currentTarget.getBoundingClientRect();
    x.set((event.clientX - (box.left + box.width / 2)) * strength);
    y.set((event.clientY - (box.top + box.height / 2)) * strength);
  };
  const leave = () => {
    x.set(0);
    y.set(0);
  };
  if (calm) return <div className={className}>{children}</div>;
  return (
    <motion.div onMouseMove={move} onMouseLeave={leave} style={{ x, y }} className={className}>
      {children}
    </motion.div>
  );
}
