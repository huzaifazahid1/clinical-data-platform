// The cloud of dots. One buffer, one draw call. It only decorates: the page works without it.

import * as THREE from "three";
import { createFormations } from "./formations.js";

const MOST_DOTS = 6000;
const FIELD_OF_VIEW = 52; // wide, so near dots look clearly bigger than far ones
const COLOURS = { dot: "#14553F", far: "#FAFAF7", danger: "#B3261E" };
const RESTING_TILT = 0.24;

const VERTEX = `
  attribute vec3 target;
  attribute vec3 look;
  attribute vec3 targetLook;
  attribute float seed;
  uniform float mixing;
  uniform float time;
  uniform float dotSize;
  uniform float distance0;
  varying float vOpacity;
  varying float vRed;
  varying float vDepth;
  void main() {
    // Each dot starts a little later than the last, and travels in a curve.
    float own = clamp(mixing * 1.4 - seed * 0.4, 0.0, 1.0);
    own = own * own * (3.0 - 2.0 * own);
    float arc = sin(own * 3.14159);
    vec3 place = mix(position, target, own);
    float turn = arc * (seed - 0.5) * 2.2;
    place.xz = mat2(cos(turn), sin(turn), -sin(turn), cos(turn)) * place.xz;
    place *= 1.0 + arc * 0.22;
    place *= 1.0 + 0.014 * sin(time * 1.4 + seed * 40.0); // the crowd breathes
    vec3 now = mix(look, targetLook, own);
    vec4 view = modelViewMatrix * vec4(place, 1.0);
    vOpacity = now.y;
    vRed = now.z;
    float scale = length(modelMatrix[0].xyz);
    vDepth = clamp((modelMatrix * vec4(place, 0.0)).z / scale * 0.42 + 0.5, 0.0, 1.0);
    gl_PointSize = dotSize * now.x * (0.45 + 1.0 * vDepth) * distance0 / -view.z; // near is bigger
    gl_Position = projectionMatrix * view;
  }`;

const FRAGMENT = `
  uniform vec3 dotColour;
  uniform vec3 farColour;
  uniform vec3 dangerColour;
  varying float vOpacity;
  varying float vRed;
  varying float vDepth;
  void main() {
    float edge = length(gl_PointCoord - 0.5) * 2.0;
    float cover = 1.0 - smoothstep(0.55, 0.72, edge);
    if (cover < 0.01) discard;
    vec3 colour = mix(dotColour, dangerColour, vRed);
    // Dots at the back fade towards the paper, which is what makes the crowd look deep.
    colour = mix(farColour, colour, 0.16 + 0.84 * smoothstep(0.15, 0.95, vDepth));
    gl_FragColor = vec4(colour, vOpacity * cover);
  }`;

const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const smooth = (x) => x * x * (3 - 2 * x);

// Colours are used as plain screen values, so they match the CSS exactly.
const asVector = (hex) => new THREE.Vector3(...[1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255));

class Scene {
  constructor(canvas, patients) {
    this.canvas = canvas;
    this.total = Math.min(patients, MOST_DOTS);
    this.formations = createFormations(this.total);
    this.stage = null;
    this.version = 0; // goes up with every request, so an old animation stops

    this.renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: false });
    this.renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
    this.world = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(FIELD_OF_VIEW, 1, 1, 20000);

    const first = this.formations.cloud();
    const seeds = Float32Array.from({ length: this.total }, (_, i) => (i * 0.618034) % 1);
    this.geometry = new THREE.BufferGeometry();
    this.geometry.setAttribute("position", new THREE.BufferAttribute(first.positions.slice(), 3));
    this.geometry.setAttribute("look", new THREE.BufferAttribute(first.looks.slice(), 3));
    this.geometry.setAttribute("target", new THREE.BufferAttribute(first.positions, 3));
    this.geometry.setAttribute("targetLook", new THREE.BufferAttribute(first.looks, 3));
    this.geometry.setAttribute("seed", new THREE.BufferAttribute(seeds, 1));
    this.uniforms = {
      mixing: { value: 1 },
      time: { value: 0 },
      dotSize: { value: 1 },
      distance0: { value: 1 },
      dotColour: { value: asVector(COLOURS.dot) },
      farColour: { value: asVector(COLOURS.far) },
      dangerColour: { value: asVector(COLOURS.danger) },
    };
    const material = new THREE.ShaderMaterial({
      uniforms: this.uniforms, vertexShader: VERTEX, fragmentShader: FRAGMENT,
      transparent: true, depthTest: false, depthWrite: false,
    });
    this.points = new THREE.Points(this.geometry, material);
    this.points.frustumCulled = false;
    this.world.add(this.points);

    this.spin = 0;
    this.pointer = { x: 0, y: 0 }; // where the mouse is, from -1 to 1
    this.lean = { x: 0, y: 0 }; // follows the pointer slowly
    this.drag = { x: 0, y: 0, last: null };
    this.move = null; // { start, duration } while dots travel
    this.turning = true;
    this.resize = this.resize.bind(this);
    this.frame = this.frame.bind(this);
    window.addEventListener("resize", this.resize);
    window.addEventListener("scroll", () => { this.draw(); this.wake(); }, { passive: true });
    document.addEventListener("visibilitychange", () => this.wake());
    this.listenToPointer();
    this.resize();
  }

  // The reader can lean the scene with the mouse, and turn it by dragging an empty stage.
  listenToPointer() {
    window.addEventListener("pointermove", (event) => {
      this.pointer.x = (event.clientX / window.innerWidth) * 2 - 1;
      this.pointer.y = (event.clientY / window.innerHeight) * 2 - 1;
      if (!this.drag.last) return;
      this.drag.x += (event.clientX - this.drag.last.x) * 0.008;
      this.drag.y = Math.max(-1, Math.min(1, this.drag.y + (event.clientY - this.drag.last.y) * 0.006));
      this.drag.last = { x: event.clientX, y: event.clientY };
      this.wake();
    }, { passive: true });
    window.addEventListener("pointerdown", (event) => {
      if (event.target.closest?.(".stage")) this.drag.last = { x: event.clientX, y: event.clientY };
    });
    for (const name of ["pointerup", "pointercancel"]) {
      window.addEventListener(name, () => { this.drag.last = null; });
    }
  }

  resize() {
    this.width = document.documentElement.clientWidth;
    this.height = window.innerHeight;
    this.pixelRatio = Math.min(window.devicePixelRatio, 2);
    this.renderer.setPixelRatio(this.pixelRatio);
    this.renderer.setSize(this.width, this.height, false);
    // At z = 0 one unit is one CSS pixel, so the cloud can be placed over a page element.
    const distance = this.height / 2 / Math.tan((FIELD_OF_VIEW / 2) * (Math.PI / 180));
    this.camera.aspect = this.width / this.height;
    this.camera.position.z = distance;
    this.camera.updateProjectionMatrix();
    this.uniforms.distance0.value = distance;
    this.draw();
  }

  // Put the cloud over an empty part of the page. Returns false when that part is off screen.
  followStage() {
    if (!this.stage) return false;
    const box = this.stage.getBoundingClientRect();
    const radius = Math.min(box.width * 0.38, box.height * 0.41);
    if (box.bottom < -radius || box.top > this.height + radius) return false;
    this.points.position.set(box.left + box.width / 2 - this.width / 2,
      this.height / 2 - (box.top + box.height / 2), 0);
    this.points.scale.setScalar(radius);
    this.uniforms.dotSize.value = Math.max(4.4, radius * 0.028) * this.pixelRatio;
    return true;
  }

  draw() {
    const visible = this.followStage();
    this.canvas.style.visibility = visible ? "visible" : "hidden";
    if (visible) this.renderer.render(this.world, this.camera);
    return visible;
  }

  frame(time) {
    this.running = false;
    if (document.hidden) return;
    this.uniforms.time.value = time / 1000;
    if (this.move) {
      this.move.start ??= time;
      const part = Math.min(1, (time - this.move.start) / this.move.duration);
      this.uniforms.mixing.value = part;
      if (part === 1) this.move = null;
    }
    // The flat formations face the reader, so the cloud turns only when it is round.
    if (this.turning && !this.drag.last) this.spin += 0.0022;
    if (!this.turning) this.spin *= 0.92;
    this.lean.x += (this.pointer.x - this.lean.x) * 0.04;
    this.lean.y += (this.pointer.y - this.lean.y) * 0.04;
    if (!this.drag.last && !this.turning) { this.drag.x *= 0.94; this.drag.y *= 0.94; }
    const tilt = this.turning ? RESTING_TILT : 0;
    this.points.rotation.set(tilt + this.drag.y + this.lean.y * 0.18,
      this.spin + this.drag.x + this.lean.x * 0.35, 0);
    // Off screen with nothing moving: stop, until a scroll or an answer wakes it.
    if (this.draw() || this.move) this.wake();
  }

  wake() {
    if (this.running || reducedMotion.matches || document.hidden) return;
    this.running = true;
    requestAnimationFrame(this.frame);
  }

  // Freeze the dots where they are now, then send them to the new places.
  go({ positions, looks }, duration, turning) {
    const mixing = this.uniforms.mixing.value;
    const seeds = this.geometry.attributes.seed.array;
    for (const [from, to, next] of [["position", "target", positions], ["look", "targetLook", looks]]) {
      const start = this.geometry.attributes[from];
      const end = this.geometry.attributes[to];
      for (let i = 0; i < start.array.length; i++) {
        const own = smooth(Math.max(0, Math.min(1, mixing * 1.4 - seeds[(i / 3) | 0] * 0.4)));
        start.array[i] += (end.array[i] - start.array[i]) * own;
      }
      end.array.set(next);
      start.needsUpdate = end.needsUpdate = true;
    }
    this.turning = turning;
    this.spin = Math.atan2(Math.sin(this.spin), Math.cos(this.spin)); // never unwind many turns
    if (reducedMotion.matches) {
      this.uniforms.mixing.value = 1;
      this.points.rotation.set(turning ? RESTING_TILT : 0, 0, 0);
      this.draw();
      return;
    }
    this.uniforms.mixing.value = 0;
    this.move = { duration };
    this.wake();
  }

  setStage(element) {
    if (element !== this.stage) this.drag = { x: 0, y: 0, last: null };
    this.stage = element;
    this.draw();
    this.wake();
  }

  showStory(name) {
    this.version++;
    const flat = name === "fifty" || name === "exposed";
    this.go(this.formations[name](), 1600, !flat);
  }

  showCloud() { this.showStory("cloud"); }

  showRefusal() { this.showStory("closed"); }

  // Narrow down step by step, about 2 seconds in all.
  async showAnswer(counts) {
    const version = ++this.version;
    const steps = counts.length > 1 ? counts.slice(1) : counts;
    const each = 2200 / steps.length;
    for (const count of reducedMotion.matches ? steps.slice(-1) : steps) {
      if (version !== this.version) return;
      this.go(this.formations.group(count), Math.max(each, 700), true);
      await wait(each);
    }
  }
}

const NO_SCENE = { setStage() {}, showStory() {}, showCloud() {}, showRefusal() {}, showAnswer() {} };

// Without WebGL: a still drawing of the same cloud on a flat canvas.
function drawStill(canvas, patients) {
  const context = canvas.getContext("2d");
  if (!context) return NO_SCENE;
  const { positions } = createFormations(Math.min(patients, MOST_DOTS)).cloud();
  let stage = null;
  function draw() {
    canvas.width = document.documentElement.clientWidth;
    canvas.height = window.innerHeight;
    if (!stage) return;
    const box = stage.getBoundingClientRect();
    const radius = Math.min(box.width * 0.3, box.height * 0.45);
    context.fillStyle = COLOURS.dot;
    for (let i = 0; i < positions.length; i += 3) {
      context.globalAlpha = Math.max(0.15, Math.min(1, 0.55 + 0.35 * positions[i + 2]));
      context.beginPath();
      context.arc(box.left + box.width / 2 + positions[i] * radius,
        box.top + box.height / 2 - (positions[i + 1] - positions[i + 2] * 0.3) * radius, 1.8, 0, 7);
      context.fill();
    }
  }
  window.addEventListener("scroll", draw, { passive: true });
  window.addEventListener("resize", draw);
  return { ...NO_SCENE, setStage(element) { stage = element; draw(); } };
}

export function createScene(canvas, patients) {
  try {
    return new Scene(canvas, patients);
  } catch {
    // A canvas that failed to give WebGL cannot give 2D either, so use a new one.
    const flat = canvas.cloneNode();
    canvas.replaceWith(flat);
    return drawStill(flat, patients);
  }
}
