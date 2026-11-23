// Animations are switched off for people who asked their computer for less motion,
// and in the timeline editor (it needs every bit of speed).
import { useReducedMotion } from "motion/react";

export function useCalm() {
  return useReducedMotion();
}
