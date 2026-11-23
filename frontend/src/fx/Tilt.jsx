// Leans toward the mouse in 3D (springy), like the hover cards on modern landing pages.
import { motion, useMotionValue, useSpring } from "motion/react";

import { useCalm } from "./motionPrefs.js";

export default function Tilt({ as = "div", className = "", max = 7, children, ...rest }) {
  const rx = useMotionValue(0);
  const ry = useMotionValue(0);
  const spring = { stiffness: 220, damping: 18, mass: 0.6 };
  const rotateX = useSpring(rx, spring);
  const rotateY = useSpring(ry, spring);
  const calm = useCalm();
  const Tag = motion[as] ?? motion.div;
  const move = (event) => {
    const box = event.currentTarget.getBoundingClientRect();
    ry.set(((event.clientX - box.left) / box.width - 0.5) * 2 * max);
    rx.set(-((event.clientY - box.top) / box.height - 0.5) * 2 * max);
  };
  const leave = () => {
    rx.set(0);
    ry.set(0);
  };
  return (
    <Tag onMouseMove={calm ? undefined : move} onMouseLeave={leave} style={calm ? undefined : { rotateX, rotateY, transformPerspective: 900 }} className={className} {...rest}>
      {children}
    </Tag>
  );
}
