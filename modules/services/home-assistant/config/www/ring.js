// The Satellite1's light ring: 24 LEDs, number 0 at the top, clockwise. For ring-card.js and light-previews.js, which import
// it with a ?v=, bump it there after a change here.
// frame() is firmware/satellite1/light_signals.h in JavaScript, for the previews. A test compares them (test-satellite-lights)
const LEDS = 24;
const BLACK = [0, 0, 0];
const RED = [255, 0, 0];
const BLUE = [0, 40, 255];
const WHITE = [255, 255, 255];
const COLORS = { red: RED, amber: [255, 110, 0], green: [0, 255, 40], blue: BLUE, purple: [160, 0, 255], white: WHITE };

const scale = (color, by) => color.map((part) => Math.floor(part * by));

function rainbow(step) {
  const part = step % 256;
  if (part < 85) return [255 - part * 3, part * 3, 0];
  if (part < 170) return [0, 255 - (part - 85) * 3, (part - 85) * 3];
  return [(part - 170) * 3, 0, 255 - (part - 170) * 3];
}

// The colours of a signal, ms after it began
function frame(name, ms) {
  const [, tone, style] = name.match(/^([a-z]+)_(blink|pulse|spin)$/) ?? [];
  const color = COLORS[tone];
  const all = (one) => Array(LEDS).fill(one);
  if (style === "blink") return all(Math.floor(ms / 200) % 2 === 0 ? color : BLACK);
  if (style === "pulse") return all(scale(color, 0.05 + 0.95 * (0.5 - 0.5 * Math.cos(((ms % 2000) / 2000) * 6.2832))));
  const leds = all(BLACK);
  if (style === "spin") {
    const head = Math.floor(((ms % 1200) * LEDS) / 1200);
    for (let i = 0; i < 10; i++) leds[(head - i + LEDS) % LEDS] = scale(color, ((10 - i) / 10) ** 2);
  } else if (name === "police") {
    const step = Math.floor(ms / 120) % 8;
    if (step === 0 || step === 2) leds.fill(RED, 0, LEDS / 2);
    if (step === 4 || step === 6) leds.fill(BLUE, LEDS / 2);
  } else if (name === "water_leak") return all(Math.floor(ms / 250) % 2 === 0 ? RED : BLUE);
  else if (name === "fridge_door") return all(Math.floor(ms / 500) % 2 === 0 ? [0, 180, 255] : WHITE);
  else if (name === "sparkle") {
    const step = Math.floor(ms / 100);
    for (let i = 0; i < LEDS; i++) {
      let noise = (Math.imul(step + 1, 2654435761) ^ Math.imul(i + 1, 40503)) >>> 0;
      noise ^= noise >>> 13;
      noise = Math.imul(noise, 1274126177) >>> 0;
      if ((noise >>> 16) % 6 === 0) leds[i] = [255, 220, 160];
    }
  } else if (name === "rainbow") {
    for (let i = 0; i < LEDS; i++) leds[i] = rainbow(Math.floor((i * 256) / LEDS) + Math.floor(ms / 8));
  }
  return leds;
}

// Where an LED is, on a ring with the radius 1
function spot(index) {
  const angle = (index / LEDS) * 2 * Math.PI;
  return { x: Math.sin(angle), y: -Math.cos(angle) };
}

const RADIUS = 40;
const DOT = 4.2;
const DARK = "rgba(127, 127, 127, 0.22)";

// An SVG of the ring, paint() colours its LEDs
function ringSvg() {
  const dots = Array.from({ length: LEDS }, (_, index) => {
    const { x, y } = spot(index);
    return `<circle cx="${(x * RADIUS).toFixed(2)}" cy="${(y * RADIUS).toFixed(2)}" r="${DOT}" fill="${DARK}"></circle>`;
  });
  return `<svg viewBox="-50 -50 100 100" role="img">${dots.join("")}</svg>`;
}

function paint(svg, colors) {
  svg.querySelectorAll("circle").forEach((dot, index) => {
    const color = colors?.[index];
    const lit = Boolean(color?.some((part) => part > 4));
    dot.setAttribute("fill", lit ? `rgb(${color.join(",")})` : DARK);
    dot.style.filter = lit ? `drop-shadow(0 0 2.5px rgb(${color.join(",")}))` : "";
  });
}

export { LEDS, frame, paint, ringSvg, spot };
