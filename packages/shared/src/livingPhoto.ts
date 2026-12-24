/**
 * Draws a photograph on a canvas and lets the parts that move in life move: river water below the waterline,
 * city lights, rain running down a window. The photograph itself is never replaced.
 */
export interface LivingPhotoOptions {
  /** Height of the waterline in the photo, 0 at the top. Leave out when there is no water. */
  water?: number
  /** How much bright points flicker, 0 to 1. */
  lights?: number
  /** Look at the photo through a wet window. */
  rain?: boolean
  /** Same meaning as CSS object-position, 0 to 1. */
  focus?: [number, number]
}

const VERTEX = `#version 300 es
void main() { gl_Position = vec4(vec2(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1.), 0., 1.); }`

const FRAGMENT = `#version 300 es
precision highp float;
uniform sampler2D photo;
uniform vec2 res, focus;
uniform float t, water, lights, rain;
out vec4 color;

float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}

/* One sheet of drops sliding down. xy bends the view, z is how clear the glass is here. */
vec3 sliding(vec2 p, float size, float seed) {
  vec2 st = p * vec2(size, size * .28);
  float column = floor(st.x), pace = hash(vec2(column, seed));
  st.y -= t * (.05 + .09 * pace) + pace * 9.;
  float row = floor(st.y), pick = hash(vec2(column + seed * 17., row));
  if (pick < .5) return vec3(0);
  vec2 f = fract(st) - .5;
  /* Drops cling, then let go. */
  float phase = t * .5 + pick * 6.283;
  vec2 c = vec2((pick - .75) * 1.1 + sin(p.y * 24. + pick * 9.) * .05, .26 + .13 * sin(phase + sin(phase + .5 * sin(phase))));
  vec2 d = (f - c) * vec2(1., 3.57);
  float head = smoothstep(.2, .1, length(d * vec2(1., d.y < 0. ? .72 : 1.)));
  float above = smoothstep(0., -.03, f.y - c.y) * smoothstep(-.5, .2, f.y);
  float trail = smoothstep(.09, .03, abs(d.x)) * above;
  vec2 bead = vec2(d.x, (fract(p.y * size * 2.2) - .5) * .5);
  float beads = smoothstep(.075, .03, length(bead)) * above * step(.4, hash(vec2(column, floor(p.y * size * 2.2))));
  return vec3(d * head * 1.5 + bead * beads, max(max(head, beads), trail * .75));
}

/* Fine drops that condense and dry in place. */
vec3 resting(vec2 p, float size) {
  vec2 id = floor(p * size), f = fract(p * size) - .5;
  float a = hash(id), b = hash(id + 7.1), life = fract(a + t * .06);
  vec2 d = f - (vec2(a, b) - .5) * .6;
  float drop = smoothstep(.3 * b * b + .02, .0, length(d)) * smoothstep(0., .1, life) * smoothstep(1., .5, life);
  return vec3(d * drop, drop);
}

void main() {
  vec2 p = vec2(gl_FragCoord.x, res.y - gl_FragCoord.y) / res;
  vec2 size = vec2(textureSize(photo, 0));
  float screen = res.x / res.y, ratio = screen / (size.x / size.y);
  vec2 fit = ratio > 1. ? vec2(1., 1. / ratio) : vec2(ratio, 1.);
  fit *= .965 - .025 * cos(t * .06);
  vec2 uv = (p - focus) * fit + focus;

  if (water > 0. && uv.y > water) {
    float depth = (uv.y - water) / (1. - water), z = 1. / (depth + .13);
    vec2 q = vec2((uv.x - .5) * z * 11., z * 13.);
    float swell = noise(q + vec2(t * .2, t * .75)) - .5 + .55 * (noise(q * 2.4 + vec2(-t * .35, t * 1.2)) - .5);
    float edge = smoothstep(0., .1, depth);
    uv.y = max(water, uv.y + swell * .022 * edge * (.35 + depth));
    uv.x += swell * .005 * edge;
  }

  vec3 c;
  if (rain > .5) {
    vec2 g = vec2(p.x * screen, p.y);
    vec3 drops = sliding(g, 9., 1.) + sliding(g * 1.35 + 3.1, 14., 2.) + resting(g, 34.) + resting(g + 9.7, 21.) * .8;
    vec2 seen = uv - drops.xy * .28 * fit;
    vec3 mist = vec3(0);
    for (int i = 0; i < 9; i++) {
      float a = float(i) * 2.4, r = sqrt(float(i) + .5) * .0052;
      mist += textureLod(photo, uv + vec2(cos(a) / screen, sin(a)) * r, 3.6).rgb;
    }
    float clear = clamp(drops.z, 0., 1.);
    c = mix(mist / 9., textureLod(photo, seen, 1.2).rgb * 1.08, clear);
    c += .05 * clear * smoothstep(.02, .1, -drops.y);
  } else {
    c = texture(photo, uv).rgb;
  }

  float glow = smoothstep(.5, .95, max(c.r, max(c.g, c.b)));
  c *= 1. + lights * glow * (noise(vec2(dot(floor(uv * size / 7.), vec2(7.3, 3.1)), t * 1.6)) - .45) * .7;
  color = vec4(c, 1.);
}`

/** Starts drawing and returns a function that stops it. The caller keeps an `<img>` underneath for everyone else. */
export function livingPhoto(canvas: HTMLCanvasElement, src: string, options: LivingPhotoOptions = {}): () => void {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return () => undefined
  const gl = canvas.getContext('webgl2', { antialias: false, powerPreference: 'low-power' })
  if (!gl) return () => undefined

  const program = gl.createProgram()!
  for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]] as const) {
    const shader = gl.createShader(type)!
    gl.shaderSource(shader, source)
    gl.compileShader(shader)
    gl.attachShader(program, shader)
  }
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) { console.warn('livingPhoto', gl.getProgramInfoLog(program)); return () => undefined }
  gl.useProgram(program)
  const at = (name: string) => gl.getUniformLocation(program, name)
  gl.uniform1f(at('water'), options.water ?? 0)
  gl.uniform1f(at('lights'), options.lights ?? 0)
  gl.uniform1f(at('rain'), options.rain ? 1 : 0)
  gl.uniform2f(at('focus'), ...(options.focus ?? [.5, .5]))
  const time = at('t'), res = at('res')

  let frame = 0, seen = false, ready = false, clock = 0, last = 0
  const draw = (now: number) => {
    clock += Math.min(now - last, 60) / 1000
    last = now
    gl.uniform1f(time, clock)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
    canvas.dataset.on = ''
    frame = requestAnimationFrame(draw)
  }
  const sync = () => {
    cancelAnimationFrame(frame)
    if (seen && ready) { last = performance.now(); frame = requestAnimationFrame(draw) }
  }
  const size = new ResizeObserver(() => {
    const scale = Math.min(devicePixelRatio, options.rain ? 1 : 1.5)
    canvas.width = Math.max(1, Math.round(canvas.clientWidth * scale))
    canvas.height = Math.max(1, Math.round(canvas.clientHeight * scale))
    gl.viewport(0, 0, canvas.width, canvas.height)
    gl.uniform2f(res, canvas.width, canvas.height)
  })
  size.observe(canvas)
  const view = new IntersectionObserver(([entry]) => { seen = entry.isIntersecting; sync() })
  view.observe(canvas)

  const image = new Image()
  image.onload = () => {
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture())
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, image)
    gl.generateMipmap(gl.TEXTURE_2D)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.MIRRORED_REPEAT)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.MIRRORED_REPEAT)
    ready = true
    sync()
  }
  image.src = src

  return () => { ready = false; image.onload = null; cancelAnimationFrame(frame); size.disconnect(); view.disconnect() }
}
