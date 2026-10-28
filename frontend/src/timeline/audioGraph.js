// Routes the editor's sounds (voice, music, effects) through one mixer, so the
// level meter can show how loud the whole video is while it plays.
// Each sound keeps its own volume knob (a "gain").

export function createMixer() {
  let ctx = null;
  let analysers = null;
  const gains = new WeakMap();

  function start() {
    if (ctx) return ctx;
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return null;
    ctx = new AudioCtx();
    const master = ctx.createGain();
    const split = ctx.createChannelSplitter(2);
    analysers = [ctx.createAnalyser(), ctx.createAnalyser()];
    for (const a of analysers) a.fftSize = 1024;
    master.connect(ctx.destination);
    master.connect(split);
    split.connect(analysers[0], 0);
    split.connect(analysers[1], 1);
    ctx.master = master;
    return ctx;
  }

  return {
    // Call from a click (browsers only allow sound after one)
    resume() {
      start()?.resume?.();
    },
    // Put an <audio> element through the mixer; returns its volume knob
    connect(el) {
      if (!el || !start()) return null;
      if (gains.has(el)) return gains.get(el);
      try {
        const source = ctx.createMediaElementSource(el);
        const gain = ctx.createGain();
        source.connect(gain).connect(ctx.master);
        gains.set(el, gain);
        return gain;
      } catch {
        return null; // already connected elsewhere: it still plays, just isn't metered
      }
    },
    // Loudness of the left and right channels, in decibels (-60 = silent, 0 = max)
    levels() {
      if (!analysers) return [-60, -60];
      return analysers.map((a) => {
        const data = new Float32Array(a.fftSize);
        a.getFloatTimeDomainData(data);
        let peak = 0;
        for (const v of data) peak = Math.max(peak, Math.abs(v));
        return Math.max(-60, 20 * Math.log10(peak || 1e-6));
      });
    },
    close() {
      ctx?.close?.();
    },
  };
}

// Volume for an element: through its gain if it's in the mixer, else directly
export function setVolume(mixer, el, value) {
  if (!el) return;
  const gain = mixer?.connect(el);
  const v = Math.max(0, Math.min(2, value));
  if (gain) {
    gain.gain.value = v;
    el.volume = 1;
  } else {
    el.volume = Math.min(1, v);
  }
}
