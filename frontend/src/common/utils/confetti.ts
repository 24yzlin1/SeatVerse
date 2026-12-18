// Lightweight canvas confetti cannons for celebratory moments. Colors come
// from theme tokens so the burst matches light and dark palettes.

interface ConfettiParticle {
  x: number;
  y: number;
  velocityX: number;
  velocityY: number;
  width: number;
  height: number;
  color: string;
  rotation: number;
  rotationSpeed: number;
  flutterPhase: number;
  flutterSpeed: number;
  shape: "circle" | "rectangle";
  age: number;
  lifetime: number;
}

const PARTICLE_COUNT = 120;
const PARTICLE_LIFETIME_MIN = 1700;
const PARTICLE_LIFETIME_MAX = 2700;
const GRAVITY = 920;
const DRAG = 1.7;

let activeCanvas: HTMLCanvasElement | null = null;
let activeFrame: number | null = null;

function readPalette(): string[] {
  const styles = getComputedStyle(document.documentElement);
  const tokens = [
    "--seat-available",
    "--seat-selected",
    "--destructive",
    "--seat-unavailable",
  ];
  const palette: string[] = [];
  for (const token of tokens) {
    const color = styles.getPropertyValue(token).trim();
    if (color.length > 0 && !palette.includes(color)) {
      palette.push(color);
    }
  }
  return palette;
}

function stopActiveBurst(): void {
  if (activeFrame !== null) {
    cancelAnimationFrame(activeFrame);
    activeFrame = null;
  }
  activeCanvas?.remove();
  activeCanvas = null;
}

function createParticles(
  width: number,
  height: number,
  palette: string[],
): ConfettiParticle[] {
  const particles: ConfettiParticle[] = [];
  const cannons = [
    { x: width * 0.08, y: height * 0.94, baseAngle: -Math.PI * 0.36 },
    { x: width * 0.92, y: height * 0.94, baseAngle: -Math.PI * 0.64 },
  ];
  const perCannon = Math.ceil(PARTICLE_COUNT / cannons.length);

  for (const cannon of cannons) {
    for (let particleIndex = 0; particleIndex < perCannon; particleIndex += 1) {
      const angle = cannon.baseAngle + (Math.random() - 0.5) * 0.62;
      const speed = 560 + Math.random() * 640;
      const shape = Math.random() < 0.24 ? "circle" : "rectangle";
      const size = 5 + Math.random() * 5;
      const color = palette[Math.floor(Math.random() * palette.length)];
      if (color === undefined) {
        continue;
      }
      particles.push({
        x: cannon.x + (Math.random() - 0.5) * 18,
        y: cannon.y + (Math.random() - 0.5) * 12,
        velocityX: Math.cos(angle) * speed,
        velocityY: Math.sin(angle) * speed,
        width: shape === "circle" ? size : size * (0.75 + Math.random() * 0.45),
        height:
          shape === "circle" ? size : size * (1.15 + Math.random() * 0.85),
        color,
        rotation: Math.random() * Math.PI * 2,
        rotationSpeed: (Math.random() - 0.5) * 9,
        flutterPhase: Math.random() * Math.PI * 2,
        flutterSpeed: 6 + Math.random() * 6,
        shape,
        age: 0,
        lifetime:
          PARTICLE_LIFETIME_MIN +
          Math.random() * (PARTICLE_LIFETIME_MAX - PARTICLE_LIFETIME_MIN),
      });
    }
  }
  return particles;
}

function updateParticle(
  particle: ConfettiParticle,
  deltaSeconds: number,
): void {
  const damping = Math.exp(-DRAG * deltaSeconds);
  particle.velocityX =
    particle.velocityX * damping +
    Math.sin(particle.flutterPhase + particle.age * particle.flutterSpeed) *
      190 *
      deltaSeconds;
  particle.velocityY = particle.velocityY * damping + GRAVITY * deltaSeconds;
  particle.x += particle.velocityX * deltaSeconds;
  particle.y += particle.velocityY * deltaSeconds;
  particle.rotation += particle.rotationSpeed * deltaSeconds;
}

function drawParticle(
  context: CanvasRenderingContext2D,
  particle: ConfettiParticle,
): void {
  const remaining = particle.lifetime - particle.age;
  const opacity = Math.min(1, remaining / 350);
  context.save();
  context.globalAlpha = Math.max(0, opacity);
  context.translate(particle.x, particle.y);
  context.rotate(particle.rotation);
  context.fillStyle = particle.color;
  if (particle.shape === "circle") {
    context.beginPath();
    context.arc(0, 0, particle.width / 2, 0, Math.PI * 2);
    context.fill();
  } else {
    const flip = Math.cos(particle.age / 140 + particle.flutterPhase);
    context.scale(1, Math.max(0.18, Math.abs(flip)));
    context.fillRect(
      -particle.width / 2,
      -particle.height / 2,
      particle.width,
      particle.height,
    );
  }
  context.restore();
}

export function fireConfettiBurst(): void {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return;
  }
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return;
  }
  const palette = readPalette();
  if (palette.length === 0) {
    return;
  }
  stopActiveBurst();
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d");
  if (context === null) {
    return;
  }
  const pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
  const width = window.innerWidth;
  const height = window.innerHeight;
  canvas.width = Math.round(width * pixelRatio);
  canvas.height = Math.round(height * pixelRatio);
  canvas.style.position = "fixed";
  canvas.style.inset = "0";
  canvas.style.width = "100vw";
  canvas.style.height = "100vh";
  canvas.style.pointerEvents = "none";
  canvas.style.zIndex = "100";
  canvas.setAttribute("aria-hidden", "true");
  document.body.append(canvas);
  context.scale(pixelRatio, pixelRatio);
  const particles = createParticles(width, height, palette);
  activeCanvas = canvas;
  let lastTimestamp = performance.now();

  const render = (timestamp: number): void => {
    const deltaSeconds = Math.min((timestamp - lastTimestamp) / 1000, 0.034);
    lastTimestamp = timestamp;
    context.clearRect(0, 0, width, height);
    let aliveCount = 0;
    for (const particle of particles) {
      particle.age += deltaSeconds * 1000;
      if (particle.age >= particle.lifetime) {
        continue;
      }
      aliveCount += 1;
      updateParticle(particle, deltaSeconds);
      drawParticle(context, particle);
    }
    if (aliveCount > 0) {
      activeFrame = requestAnimationFrame(render);
      return;
    }
    activeFrame = null;
    stopActiveBurst();
  };

  activeFrame = requestAnimationFrame(render);
}
