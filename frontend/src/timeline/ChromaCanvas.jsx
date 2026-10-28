// Draws a picture or clip with one colour made transparent (chroma key), using the
// graphics card (WebGL), like studio/visuals.chroma_filters does in the render.
import { useEffect, useRef } from "react";

const VERTEX = `
attribute vec2 p;
varying vec2 uv;
void main() { uv = vec2((p.x + 1.0) / 2.0, (1.0 - p.y) / 2.0); gl_Position = vec4(p, 0.0, 1.0); }`;

// Same maths as FFmpeg's chromakey: distance between colours in the U/V (colour) plane
const FRAGMENT = `
precision mediump float;
varying vec2 uv;
uniform sampler2D tex;
uniform vec3 key;
uniform float similarity;
uniform float blend;
uniform float spill;
uniform float blueKey;
vec2 chroma(vec3 c) {
  return vec2(-0.169 * c.r - 0.331 * c.g + 0.5 * c.b, 0.5 * c.r - 0.419 * c.g - 0.081 * c.b);
}
void main() {
  vec4 c = texture2D(tex, uv);
  vec2 d = chroma(c.rgb) - chroma(key);
  float diff = sqrt(dot(d, d) / 2.0);
  float a = diff > similarity ? (blend > 0.0001 ? clamp((diff - similarity) / blend, 0.0, 1.0) : 1.0) : 0.0;
  vec3 rgb = c.rgb;
  if (spill > 0.0) {
    if (blueKey > 0.5) { float m = max(rgb.r, rgb.g); rgb.b = mix(rgb.b, min(rgb.b, m), spill); }
    else { float m = max(rgb.r, rgb.b); rgb.g = mix(rgb.g, min(rgb.g, m), spill); }
  }
  gl_FragColor = vec4(rgb * a, a * c.a);
}`;

function compile(gl, type, source) {
  const shader = gl.createShader(type);
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  return shader;
}

function hexToRgb(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
}

export default function ChromaCanvas({ source, chroma, className, style }) {
  const canvas = useRef(null);
  const settings = useRef(chroma);
  settings.current = chroma;

  useEffect(() => {
    const el = canvas.current;
    const gl = el?.getContext("webgl", { premultipliedAlpha: true, preserveDrawingBuffer: true });
    if (!gl || !source) return undefined;
    const program = gl.createProgram();
    gl.attachShader(program, compile(gl, gl.VERTEX_SHADER, VERTEX));
    gl.attachShader(program, compile(gl, gl.FRAGMENT_SHADER, FRAGMENT));
    gl.linkProgram(program);
    gl.useProgram(program);
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const p = gl.getAttribLocation(program, "p");
    gl.enableVertexAttribArray(p);
    gl.vertexAttribPointer(p, 2, gl.FLOAT, false, 0, 0);
    const texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    for (const [k, v] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    const u = (name) => gl.getUniformLocation(program, name);

    let frame;
    const draw = () => {
      const w = source.videoWidth || source.naturalWidth;
      const h = source.videoHeight || source.naturalHeight;
      if (w && h) {
        const scale = Math.min(1, 1280 / Math.max(w, h));
        if (el.width !== Math.round(w * scale)) el.width = Math.round(w * scale);
        if (el.height !== Math.round(h * scale)) el.height = Math.round(h * scale);
        gl.viewport(0, 0, el.width, el.height);
        try {
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
          const c = settings.current;
          gl.uniform3fv(u("key"), hexToRgb(c.color));
          gl.uniform1f(u("similarity"), 0.01 + (c.intensity / 100) * 0.4);
          gl.uniform1f(u("blend"), (c.feather / 100) * 0.3);
          gl.uniform1f(u("spill"), (c.cleanup / 100) * 0.8);
          const [r, g, b] = hexToRgb(c.color);
          gl.uniform1f(u("blueKey"), b > g ? 1 : 0);
          gl.clearColor(0, 0, 0, 0);
          gl.clear(gl.COLOR_BUFFER_BIT);
          gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        } catch {
          // the frame isn't ready yet
        }
      }
      frame = requestAnimationFrame(draw);
    };
    draw();
    return () => cancelAnimationFrame(frame);
  }, [source]);

  return <canvas ref={canvas} className={className} style={style} />;
}
