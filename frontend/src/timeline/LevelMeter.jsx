// Two bars (left / right) showing how loud the video is right now.
import { useEffect, useRef, useState } from "react";

const MARKS = [0, -6, -12, -24, -36, -48];

export default function LevelMeter({ mixer, playing, height }) {
  const [levels, setLevels] = useState([-60, -60]);
  const peaks = useRef([-60, -60]);

  useEffect(() => {
    if (!playing) {
      setLevels([-60, -60]);
      return undefined;
    }
    let frame;
    const tick = () => {
      const now = mixer.levels();
      // bars fall back slowly, like a real meter
      peaks.current = now.map((v, i) => Math.max(v, peaks.current[i] - 1.2));
      setLevels([...peaks.current]);
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, mixer]);

  const fill = (db) => `${((db + 60) / 60) * 100}%`;
  return (
    <div className="flex shrink-0 flex-col items-center border-l border-slate-800 bg-slate-900/80 px-1.5 pb-2 pt-1" style={{ height }} title="Loudness of the whole video">
      <span className="text-[9px] text-slate-500">dB</span>
      <div className="relative mt-1 flex flex-1 gap-[3px]">
        {levels.map((db, i) => (
          <div key={i} className="relative w-2 overflow-hidden rounded-sm bg-gradient-to-t from-emerald-500 via-yellow-400 to-red-500">
            {/* a dark cover hides the part of the bar above the current level */}
            <div className="absolute inset-x-0 top-0 bg-slate-800 transition-[height] duration-75" style={{ height: `calc(100% - ${fill(db)})` }} />
          </div>
        ))}
        <div className="pointer-events-none absolute -right-4 inset-y-0">
          {MARKS.map((m) => (
            <span key={m} className="absolute text-[8px] leading-none text-slate-600" style={{ bottom: fill(m) }}>
              {m}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
