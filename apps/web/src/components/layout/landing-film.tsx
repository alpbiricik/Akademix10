"use client";

import { useEffect, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";

const vertexSource = `
attribute vec2 a_vertex;
void main() { gl_Position = vec4(a_vertex, 0.0, 1.0); }
`;

const fragmentSource = `
precision highp float;
uniform vec2 u_size;
uniform vec2 u_pointer;
uniform float u_progress;
uniform float u_time;

mat2 turn(float a) {
  float c = cos(a), s = sin(a);
  return mat2(c, -s, s, c);
}

vec3 environment(vec2 p, float progress) {
  float light = smoothstep(-.65, .7, -p.y + p.x * .12);
  vec3 dark = mix(vec3(.087,.055,.15), vec3(.036,.066,.115), smoothstep(.31,.66,progress));
  vec3 horizon = mix(vec3(.48,.34,.65), vec3(.24,.42,.59), smoothstep(.32,.68,progress));
  float bloom = exp(-2.85 * dot(p + vec2(.07,.34), p + vec2(.07,.34))) * .2;
  return mix(dark,horizon,light * .86) + bloom * vec3(.54,.39,.72);
}

vec3 lens(vec3 scene, vec2 p, vec2 center, vec2 size, float angle, float progress, float strength, float tint) {
  vec2 r = turn(angle) * (p - center) / size;
  float rr = dot(r,r);
  if (rr > 1.012) return scene;
  float edge = sqrt(max(1.0-rr,0.0));
  vec3 n = normalize(vec3(r, edge));
  vec2 shifted = center + (p-center)*(.69 + .31*edge) - r*.145*edge;
  vec3 inside = environment(shifted,progress);
  float sheen = pow(max(dot(n, normalize(vec3(-.42,.8,.19))),0.0),12.0);
  float bounce = pow(max(dot(n, normalize(vec3(.72,-.65,.35))),0.0),9.0);
  float fresnel = pow(1.0-n.z,2.8);
  vec3 color = mix(scene, inside, .68) * (.91 + .13*edge);
  color += vec3(.56,.59,.83) * sheen * (.27 + .27*fresnel);
  color += mix(vec3(.74,.48,.64),vec3(.40,.72,.84),tint) * (bounce*.14+fresnel*.31);
  color += vec3(.66,.70,.84) * (1.0-smoothstep(.0,.032,abs(rr-.984))) * .18;
  color *= 1.0 - .35 * smoothstep(.89,1.0,rr) * smoothstep(.05,.75,-n.y);
  return mix(scene,color,(1.0-smoothstep(.992,1.008,rr))*strength);
}

vec3 conversation(vec3 base, vec2 p, float progress, float portrait) {
  // Two replies travel in opposite directions. Their motion settles as the recap arrives.
  float entry = smoothstep(.42,.65,progress);
  float settle = smoothstep(.76,1.0,progress);
  if (entry < .001) return base;
  vec2 q = vec2(p.x * (1.0 + .82*portrait), p.y - .16);
  vec3 color = base;
  for (int lane = 0; lane < 2; lane++) {
    float side = lane == 0 ? -1.0 : 1.0;
    float travel = side * mix(.72,-.16,entry);
    float x = q.x - travel;
    float coverage = 1.0-smoothstep(.44,.88,abs(x));
    float crest = exp(-2.55*x*x);
    float wave = sin(x*4.7 + side*progress*13.4) + .28*sin(x*10.4 - side*progress*18.);
    float y = side * mix(.27,.08,entry) + crest*wave*mix(.24,.035,settle) + side*.075*settle;
    float d = q.y-y;
    float width = mix(.035,.015,settle) + crest*.046;
    float rim = exp(-170.*abs(abs(d)-width));
    float glow = exp(-14.*abs(d));
    float core = exp(-45.*d*d) * (1.-smoothstep(width*.58,width*1.31,abs(d)));
    vec3 pigment = lane == 0 ? vec3(.77,.59,1.) : vec3(.48,.73,1.);
    color += entry * coverage * (pigment*(.28*rim + .14*glow + .21*core) + vec3(.68,.79,.96)*rim*.20);
    float lead = x - side * mix(.38,-.32,entry);
    float glint = exp(-53.*lead*lead-340.*d*d);
    color += pigment * glint * coverage * entry * (1.-.72*settle);
  }
  return color;
}

void main() {
  vec2 p = (gl_FragCoord.xy - u_size*.5)/u_size.y;
  float t = u_progress;
  float inMotion = smoothstep(.035,.35,t);
  float split = smoothstep(.32,.62,t);
  float outgoing = 1.-smoothstep(.49,.74,t);
  float portrait = 1.-smoothstep(.50,.92,u_size.x/u_size.y);
  float floatY = sin(u_time*.58)*.012;
  vec3 color = environment(p,t);
  vec2 a = mix(vec2(-.14,.51),vec2(-.04,.03),inMotion);
  vec2 b = mix(vec2(.25,-.54),vec2(.08,-.01),inMotion);
  a += split * vec2(-.54,.30);
  b += split * vec2(.45,.02);
  a.x *= 1.-portrait*.52;
  b.x *= 1.-portrait*.52;
  float radius = .60 + .22*inMotion - .30*split - portrait*(.17+.28*inMotion*(1.-split));
  color = lens(color,p,a + u_pointer*.045 + vec2(0.,floatY),vec2(radius*1.22,radius),-.27-.93*inMotion+.51*split,t,outgoing,0.);
  color = lens(color,p,b - u_pointer*.055 - vec2(0.,floatY),vec2(radius*.96,radius*.79),.36+.69*inMotion-.65*split,t,outgoing,1.);
  float fragments = smoothstep(.43,.57,t)*outgoing;
  color = lens(color,p,vec2(-.39,-.31)+vec2(0.,floatY),vec2(.10,.11)*(1.-portrait*.15),.43,t,fragments,.6);
  color = lens(color,p,vec2(.22,.34)-vec2(0.,floatY),vec2(.08,.09),-.5,t,fragments,.3);
  color = conversation(color,p,t,portrait);
  color *= 1.-.25*smoothstep(.20,1.1,length(p*vec2(.62,1.)));
  float grain = fract(sin(dot(gl_FragCoord.xy,vec2(12.9898,78.233)))*43758.5453);
  gl_FragColor = vec4(color+(grain-.5)*.018,1.);
}
`;

function buildProgram(gl: WebGLRenderingContext) {
  function compile(type: number, source: string) {
    const shader = gl.createShader(type);
    if (!shader) return null;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (gl.getShaderParameter(shader, gl.COMPILE_STATUS)) return shader;
    gl.deleteShader(shader);
    return null;
  }
  const vertex = compile(gl.VERTEX_SHADER, vertexSource);
  const fragment = compile(gl.FRAGMENT_SHADER, fragmentSource);
  const program = gl.createProgram();
  if (!vertex || !fragment || !program) return null;
  gl.attachShader(program, vertex);
  gl.attachShader(program, fragment);
  gl.linkProgram(program);
  gl.deleteShader(vertex);
  gl.deleteShader(fragment);
  if (gl.getProgramParameter(program, gl.LINK_STATUS)) return program;
  gl.deleteProgram(program);
  return null;
}

export function LandingFilm() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const pointer = useRef({ x: 0, y: 0 });
  const pausedRef = useRef(false);
  const wake = useRef<(() => void) | null>(null);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    const canvas = canvasRef.current;
    const stage = stageRef.current;
    const sequence = stage?.closest(".film-sequence");
    const gl = canvas?.getContext("webgl", { alpha: true, antialias: false, depth: false, powerPreference: "low-power" });
    if (!canvas || !stage || !sequence || !gl) return;
    const program = buildProgram(gl);
    const buffer = gl.createBuffer();
    if (!program || !buffer) {
      gl.deleteBuffer(buffer);
      gl.deleteProgram(program);
      return;
    }
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const vertex = gl.getAttribLocation(program, "a_vertex");
    gl.enableVertexAttribArray(vertex);
    gl.vertexAttribPointer(vertex, 2, gl.FLOAT, false, 0, 0);
    const sizeUniform = gl.getUniformLocation(program, "u_size");
    const progressUniform = gl.getUniformLocation(program, "u_progress");
    const timeUniform = gl.getUniformLocation(program, "u_time");
    const pointerUniform = gl.getUniformLocation(program, "u_pointer");
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    let frame = 0, previous = 0, age = 0, progress = 0, desired = 0, x = 0, y = 0;
    let visible = false, lost = false;

    function readScroll() {
      if (!stage || !sequence || pausedRef.current || reduced.matches) return;
      const rect = sequence.getBoundingClientRect();
      desired = Math.max(0, Math.min(1, -rect.top / Math.max(1, rect.height - stage.clientHeight)));
    }

    function render(now = 0) {
      if (!gl || !canvas || lost) return;
      const moving = !pausedRef.current && !reduced.matches;
      const seconds = now && previous ? Math.min((now - previous) / 1000, .04) : .016;
      previous = now;
      if (moving) {
        const ease = 1 - Math.exp(-12 * seconds);
        progress += (desired - progress) * ease;
        x += (pointer.current.x - x) * ease;
        y += (pointer.current.y - y) * ease;
        age += seconds;
      }
      gl.uniform1f(progressUniform, reduced.matches ? 0 : progress);
      gl.uniform1f(timeUniform, age);
      gl.uniform2f(pointerUniform, x, y);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }

    function animate(now: number) {
      render(now);
      frame = requestAnimationFrame(animate);
    }

    function sync() {
      cancelAnimationFrame(frame);
      previous = 0;
      readScroll();
      if (visible && !document.hidden && !reduced.matches && !pausedRef.current && !lost) frame = requestAnimationFrame(animate);
      else render();
    }

    const size = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      const ratio = Math.min(1, 1440 / width, 850 / height);
      canvas.width = Math.max(1, Math.round(width * ratio));
      canvas.height = Math.max(1, Math.round(height * ratio));
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.uniform2f(sizeUniform, canvas.width, canvas.height);
      readScroll();
      render();
    });
    const visibility = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    });
    const onContextLost = () => { lost = true; delete stage.dataset.rendered; sync(); };
    window.addEventListener("scroll", readScroll, { passive: true });
    document.addEventListener("visibilitychange", sync);
    reduced.addEventListener("change", sync);
    canvas.addEventListener("webglcontextlost", onContextLost);
    size.observe(stage);
    visibility.observe(stage);
    stage.dataset.rendered = "true";
    wake.current = sync;
    return () => {
      cancelAnimationFrame(frame);
      size.disconnect();
      visibility.disconnect();
      window.removeEventListener("scroll", readScroll);
      document.removeEventListener("visibilitychange", sync);
      reduced.removeEventListener("change", sync);
      canvas.removeEventListener("webglcontextlost", onContextLost);
      gl.deleteBuffer(buffer);
      gl.deleteProgram(program);
      delete stage.dataset.rendered;
      wake.current = null;
    };
  }, []);

  return (
    <div className="film-stage" ref={stageRef}
      onPointerMove={(event) => {
        if (event.pointerType === "touch") return;
        const rect = event.currentTarget.getBoundingClientRect();
        pointer.current = { x: (event.clientX - rect.left) / rect.width * 2 - 1, y: 1 - (event.clientY - rect.top) / rect.height * 2 };
      }}
      onPointerLeave={() => { pointer.current = { x: 0, y: 0 }; }}>
      <div className="film-light" aria-hidden="true" />
      <canvas ref={canvasRef} aria-hidden="true" />
      <button className="film-pause" type="button" aria-label={paused ? "Animasyonu oynat" : "Animasyonu duraklat"} onClick={() => {
        pausedRef.current = !paused;
        setPaused(!paused);
        wake.current?.();
      }}>
        {paused ? <Play size={18} aria-hidden="true" /> : <Pause size={18} aria-hidden="true" />}
      </button>
    </div>
  );
}
