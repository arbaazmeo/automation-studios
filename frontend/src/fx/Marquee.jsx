// A slow endless ribbon of items (pauses when the mouse is over it).
export default function Marquee({ items, className = "" }) {
  const track = (hidden) => (
    <ul aria-hidden={hidden || undefined} className="marquee-track flex min-w-full shrink-0 items-center justify-around gap-3 pr-3">
      {items.map((item) => (
        <li key={item} className="whitespace-nowrap rounded-full border border-white/10 bg-white/[0.03] px-4 py-1.5 text-sm text-slate-300">
          {item}
        </li>
      ))}
    </ul>
  );
  return (
    <div className={`marquee flex overflow-hidden [mask-image:linear-gradient(90deg,transparent,#000_10%,#000_90%,transparent)] ${className}`}>
      {track(false)}
      {track(true)}
    </div>
  );
}
