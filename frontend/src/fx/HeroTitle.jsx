// A headline whose words rise out of a blur one after another (Anime.js splitText).
import { animate, splitText, stagger } from "animejs";
import { useEffect, useRef } from "react";

import { useCalm } from "./motionPrefs.js";

export default function HeroTitle({ children, className = "" }) {
  const ref = useRef(null);
  const calm = useCalm();
  useEffect(() => {
    if (calm || !ref.current) return undefined;
    const split = splitText(ref.current, { words: true });
    const run = animate(split.words, {
      opacity: [0, 1],
      y: ["0.9em", "0em"],
      filter: ["blur(10px)", "blur(0px)"],
      delay: stagger(70),
      duration: 900,
      ease: "outExpo",
    });
    return () => {
      run.cancel();
      split.revert();
    };
  }, [calm, children]);
  return <span ref={ref} className={className}>{children}</span>;
}
