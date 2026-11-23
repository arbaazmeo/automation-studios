// Fades and slides its content in when it scrolls into view (once).
import { motion } from "motion/react";

import { useCalm } from "./motionPrefs.js";

export default function Reveal({ children, delay = 0, y = 22, className = "", as = "div", ...rest }) {
  const calm = useCalm();
  const Tag = motion[as] ?? motion.div;
  if (calm) return <Tag className={className} {...rest}>{children}</Tag>;
  return (
    <Tag
      className={className}
      initial={{ opacity: 0, y }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "0px 0px -8% 0px" }}
      transition={{ duration: 0.55, delay, ease: [0.22, 1, 0.36, 1] }}
      {...rest}
    >
      {children}
    </Tag>
  );
}
