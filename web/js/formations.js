// Where each dot goes. Positions are random or geometric: they hold no patient data.
// A formation is { positions, looks }. Positions are x, y, z around a ball of radius 1.
// Looks are size, opacity and redness for each dot.

const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));

function makeFormation(total, place) {
  const positions = new Float32Array(total * 3);
  const looks = new Float32Array(total * 3);
  for (let i = 0; i < total; i++) {
    const [x, y, z, size, opacity, red = 0] = place(i);
    positions.set([x, y, z], i * 3);
    looks.set([size, opacity, red], i * 3);
  }
  return { positions, looks };
}

// The same random numbers every time, so a dot does not jump between formations.
function seededRandom(seed) {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

// Evenly spread over the surface of a ball: the dot at "index" out of "count".
function onShell(index, count, radius) {
  const y = 1 - (2 * (index + 0.5)) / count;
  const ring = Math.sqrt(1 - y * y);
  const angle = index * GOLDEN_ANGLE;
  return [radius * ring * Math.cos(angle), radius * y, radius * ring * Math.sin(angle)];
}

export function createFormations(total) {
  const random = seededRandom(7);

  // A round crowd: most dots near the surface, so its shape is clear, and some inside.
  const surface = Math.round(total * 0.7);
  const cloud = Array.from({ length: total }, (_, i) => {
    const size = 0.75 + 0.55 * random();
    if (i % 10 < 7) {
      return [...onShell((i * 7919) % surface, surface, 1.08 + 0.14 * (random() - 0.5)), size];
    }
    const y = 2 * random() - 1;
    const angle = 2 * Math.PI * random();
    const r = 0.95 * Math.cbrt(random());
    const ring = Math.sqrt(1 - y * y);
    return [r * ring * Math.cos(angle), r * y, r * ring * Math.sin(angle), size];
  });
  const outer = ([x, y, z], push) => [x * push, y * push, z * push];

  // Fifty people in ten columns, facing the reader, on a gentle curve.
  const seat = (i) => {
    const column = (i % 10) - 4.5;
    return [column * 0.2, (2 - Math.floor(i / 10)) * 0.22, 0.45 - column * column * 0.016];
  };

  return {
    cloud: () => makeFormation(total, (i) => [...cloud[i].slice(0, 3), cloud[i][3], 0.9]),

    fifty: () => makeFormation(total, (i) => (i < 50
      ? [...seat(i), 3.4, 1]
      : [...outer(cloud[i], 1.25), 0.7, 0.2])),

    // Seat 49 steps out of the group, towards the reader, and turns red.
    exposed: () => makeFormation(total, (i) => {
      if (i === 49) return [0.5, -0.85, 0.9, 6.5, 1, 1];
      return i < 50 ? [...seat(i), 3.4, 0.9] : [...outer(cloud[i], 1.25), 0.7, 0.1];
    }),

    // Everyone in one sealed shell. No single dot stands out.
    closed: () => makeFormation(total, (i) => [...onShell(i, total, 0.82), 1, 0.9, 1]),

    // "count" people form a bright globe in the middle, everyone else orbits far out.
    group: (count) => {
      const inside = Math.min(total, count);
      const share = inside / total;
      const radius = Math.max(0.42, 0.95 * Math.cbrt(share));
      const size = 1 + 1.7 * (1 - Math.cbrt(share));
      return makeFormation(total, (i) => (i < inside
        ? [...onShell(i, inside, radius), size, 1]
        : [...outer(cloud[i], 1.12), 0.65, 0.2]));
    },
  };
}
