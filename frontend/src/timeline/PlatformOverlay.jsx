// "How will it look on the phone?" A simplified copy of each app's screen, drawn
// over the preview, so you can see whether captions sit under the buttons.
// Generic shapes only: no real logos or brand artwork.

export const PLATFORMS = {
  "9:16": [
    { id: "shorts", label: "YouTube Shorts" },
    { id: "reels", label: "Instagram Reels" },
    { id: "tiktok", label: "TikTok" },
  ],
  "16:9": [{ id: "youtube", label: "YouTube" }],
  "1:1": [{ id: "feed", label: "Instagram post" }],
};

// Where the apps' buttons and text usually sit (fractions of the frame).
// Captions inside the dashed box stay visible.
const SAFE = {
  shorts: { top: 0.1, bottom: 0.24, left: 0.04, right: 0.16 },
  reels: { top: 0.1, bottom: 0.25, left: 0.04, right: 0.16 },
  tiktok: { top: 0.11, bottom: 0.27, left: 0.04, right: 0.17 },
  youtube: { top: 0.12, bottom: 0.16, left: 0.03, right: 0.03 },
  feed: { top: 0.04, bottom: 0.1, left: 0.04, right: 0.04 },
};

const icon = {
  heart: "M12 21s-7.5-4.6-9.5-9.2C1 8.2 3.4 5 6.6 5c2 0 3.4 1.1 4.4 2.5C12 6.1 13.4 5 15.4 5 18.6 5 21 8.2 19.5 11.8 17.5 16.4 12 21 12 21z",
  dislike: "M7 3h10v11l-5 7-1.5-1 1-5H5a2 2 0 0 1-2-2l1.5-7A3 3 0 0 1 7 3z",
  comment: "M4 4h16v12H8l-4 4z",
  share: "M14 4l7 7-7 7v-4c-5 0-8 1.5-10 5 1-5 4-9 10-10z",
  remix: "M7 7h10l-3-3M17 17H7l3 3",
  more: "M5 12h.01M12 12h.01M19 12h.01",
  note: "M9 18V5l11-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zm11-2a3 3 0 1 1-6 0 3 3 0 0 1 6 0z",
  home: "M3 11l9-8 9 8v10h-6v-6H9v6H3z",
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zm9 16l-4-4",
  plus: "M12 5v14M5 12h14",
  inbox: "M4 4h16v16H4zM4 14h5l1 2h4l1-2h5",
  user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm-8 9c0-4 4-6 8-6s8 2 8 6",
  play: "M8 5v14l11-7z",
  volume: "M4 9h4l5-4v14l-5-4H4zM16 9a4 4 0 0 1 0 6",
  gear: "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM4 12h2M18 12h2M12 4v2M12 18v2",
  full: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5",
  camera: "M4 7h4l2-3h4l2 3h4v12H4zM12 10a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7z",
};

function Icon({ d, size, fill = false }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill={fill ? "white" : "none"} stroke="white" strokeWidth={fill ? 0 : 2} strokeLinecap="round" strokeLinejoin="round" className="drop-shadow-[0_1px_2px_rgba(0,0,0,0.8)]">
      <path d={d} />
    </svg>
  );
}

function Rail({ s, items }) {
  return (
    <div className="absolute flex flex-col items-center" style={{ right: s * 0.025, bottom: s * 0.09, gap: s * 0.028 }}>
      {items.map(([d, label, fill], i) => (
        <div key={i} className="flex flex-col items-center text-white" style={{ fontSize: s * 0.022 }}>
          <Icon d={d} size={s * 0.06} fill={fill} />
          {label && <span className="mt-0.5 drop-shadow">{label}</span>}
        </div>
      ))}
    </div>
  );
}

function Caption({ s, name, button, line, music }) {
  return (
    <div className="absolute text-white drop-shadow-[0_1px_2px_rgba(0,0,0,0.9)]" style={{ left: s * 0.035, right: s * 0.2, bottom: s * 0.075, fontSize: s * 0.026 }}>
      <div className="flex items-center" style={{ gap: s * 0.015 }}>
        <span className="rounded-full bg-slate-300" style={{ width: s * 0.055, height: s * 0.055 }} />
        <b>{name}</b>
        {button && <span className="rounded-md border border-white/80 px-1.5" style={{ fontSize: s * 0.022 }}>{button}</span>}
      </div>
      <div className="mt-1 truncate opacity-95">{line}</div>
      {music && (
        <div className="mt-1 flex items-center gap-1 opacity-90">
          <Icon d={icon.note} size={s * 0.03} /> <span className="truncate">{music}</span>
        </div>
      )}
    </div>
  );
}

export default function PlatformOverlay({ platform, width, height }) {
  if (!platform || platform === "none") return null;
  const s = Math.min(width, height * 0.5625) * 1.6; // a size unit that follows the frame
  const safe = SAFE[platform];
  const guide = safe && (
    <div
      className="absolute rounded border border-dashed border-emerald-300/70"
      style={{ left: `${safe.left * 100}%`, right: `${safe.right * 100}%`, top: `${safe.top * 100}%`, bottom: `${safe.bottom * 100}%` }}
    >
      <span className="absolute -top-4 left-0 rounded bg-emerald-500/80 px-1 text-[9px] text-white">safe area</span>
    </div>
  );
  const shade = <div className="absolute inset-x-0 bottom-0 h-2/5 bg-gradient-to-t from-black/55 to-transparent" />;

  return (
    <div className="pointer-events-none absolute inset-0 z-20 overflow-hidden">
      {platform === "shorts" && (
        <>
          {shade}
          <div className="absolute inset-x-0 top-0 flex justify-end text-white" style={{ padding: s * 0.03, gap: s * 0.04 }}>
            <Icon d={icon.search} size={s * 0.05} />
            <Icon d={icon.more} size={s * 0.05} />
          </div>
          <Rail s={s} items={[[icon.heart, "12K", true], [icon.dislike, "Dislike", true], [icon.comment, "320", true], [icon.share, "Share", true], [icon.remix, "Remix"]]} />
          <Caption s={s} name="@yourchannel" button="Subscribe" line="Your video title shows here #shorts" />
          <div className="absolute inset-x-0 bottom-0 h-[3px] bg-white/30"><div className="h-full w-1/3 bg-red-500" /></div>
        </>
      )}
      {platform === "reels" && (
        <>
          {shade}
          <div className="absolute inset-x-0 top-0 flex items-center justify-between text-white" style={{ padding: s * 0.03, fontSize: s * 0.04 }}>
            <b>Reels</b>
            <Icon d={icon.camera} size={s * 0.05} />
          </div>
          <Rail s={s} items={[[icon.heart, "12K"], [icon.comment, "320"], [icon.share, ""], [icon.more, ""]]} />
          <Caption s={s} name="yourchannel" button="Follow" line="Your caption text... more" music="Original audio" />
        </>
      )}
      {platform === "tiktok" && (
        <>
          {shade}
          <div className="absolute inset-x-0 top-0 flex justify-center text-white" style={{ padding: s * 0.03, gap: s * 0.04, fontSize: s * 0.03 }}>
            <span className="opacity-70">Following</span>
            <b className="border-b-2 border-white">For You</b>
          </div>
          <Rail s={s} items={[[icon.user, ""], [icon.heart, "12K", true], [icon.comment, "320", true], [icon.share, "Share", true]]} />
          <div style={{ bottom: s * 0.06 }} className="absolute inset-x-0">
            <Caption s={s} name="@yourchannel" line="Your caption #fyp" music="original sound" />
          </div>
          <div className="absolute inset-x-0 bottom-0 flex items-center justify-around bg-black" style={{ height: s * 0.075 }}>
            {[icon.home, icon.search, icon.plus, icon.inbox, icon.user].map((d, i) => (
              <Icon key={i} d={d} size={s * 0.045} />
            ))}
          </div>
        </>
      )}
      {platform === "youtube" && (
        <>
          <div className="absolute inset-x-0 top-0 bg-gradient-to-b from-black/60 to-transparent text-white" style={{ padding: height * 0.04, fontSize: height * 0.045 }}>
            Your video title
          </div>
          <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/70 to-transparent" style={{ padding: `0 ${width * 0.015}px ${height * 0.02}px` }}>
            <div className="mb-1 h-[3px] bg-white/30"><div className="h-full w-1/3 bg-red-600" /></div>
            <div className="flex items-center text-white" style={{ gap: width * 0.02, fontSize: height * 0.035 }}>
              <Icon d={icon.play} size={height * 0.06} fill />
              <Icon d={icon.volume} size={height * 0.06} />
              <span>1:23 / 4:56</span>
              <span className="ml-auto" />
              <Icon d={icon.gear} size={height * 0.06} />
              <Icon d={icon.full} size={height * 0.06} />
            </div>
          </div>
        </>
      )}
      {platform === "feed" && (
        <div className="absolute bottom-[3%] right-[3%] rounded-full bg-black/60 p-1">
          <Icon d={icon.volume} size={width * 0.05} />
        </div>
      )}
      {guide}
    </div>
  );
}
