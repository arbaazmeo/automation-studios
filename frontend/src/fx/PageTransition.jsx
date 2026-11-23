// Each page eases in when you open it. Only opacity and a small slide are used (nothing
// that would break pop-up windows inside the page).
import { motion } from "motion/react";

import { useCalm } from "./motionPrefs.js";

export default function PageTransition({ pageKey, still = false, children }) {
  const calm = useCalm() || still;
  if (calm) return <div>{children}</div>;
  return (
    <motion.div
      key={pageKey}
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0, transitionEnd: { transform: "none" } }}
      transition={{ duration: 0.38, ease: [0.22, 1, 0.36, 1] }}
    >
      {children}
    </motion.div>
  );
}
