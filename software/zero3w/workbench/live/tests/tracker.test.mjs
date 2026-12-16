import test from 'node:test';
import assert from 'node:assert/strict';
import { locateOrange } from '../tracker.mjs';

const orange = [248, 126, 15, 255];
const white = [250, 246, 234, 255];
const floor = [223, 235, 226, 255];

function frame(width = 320, height = 180) {
  const data = new Uint8ClampedArray(width * height * 4);
  for (let i = 0; i < data.length; i += 4) data.set(floor, i);
  return { width, height, data };
}

function paint(image, colorAt) {
  const { width, height, data } = image;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const color = colorAt(x + .5, y + .5);
      if (color) data.set(color, 4 * (y * width + x));
    }
  }
}

function disk(image, cx, cy, radius, color = orange) {
  paint(image, (x, y) => (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2 && color);
}

test('one disk yields normalized top-left and size, including in portrait frames', () => {
  for (const [w, h, x, y, r] of [[320, 180, 71, 56, 15], [180, 320, 150, 250, 22],
                                 [320, 180, 10, 170, 10], [640, 360, 604, 36, 36]]) {
    const image = frame(w, h);
    disk(image, x, y, r);
    const prior = image.data.slice();
    const box = { x: (x - r) / w, y: (y - r) / h, w: 2 * r / w, h: 2 * r / h };
    assert.deepEqual(locateOrange(image), box);
    assert.deepEqual(locateOrange(image), box);
    assert.deepEqual(image.data, prior);
  }
});

test('connects white seams across a shaded disk with quantized color and edge bleed', () => {
  for (const angle of [0, .4, Math.PI / 4, Math.PI / 2, 2.3]) {
    const image = frame();
    paint(image, (x, y) => {
      const dx = x - 170, dy = y - 99, d = Math.hypot(dx, dy);
      if (d > 20) return;
      const seam = dx * Math.cos(angle) + dy * Math.sin(angle);
      if (Math.abs(seam) < 1.6 || Math.abs(seam - 11) < 1) return white;
      const block = 4 * ((Math.floor(x / 2) + Math.floor(y / 2)) % 5 - 2);
      const color = [224 - dy, 110 - 2 * dy, 22 + block, 255];
      if (d <= 19) return color;
      return color.map((value, channel) => .6 * value + .4 * floor[channel]);
    });
    const box = locateOrange(image);
    assert.ok(box, 'missed seam angle ' + angle);
    assert.ok(Math.abs((box.x + box.w / 2) * 320 - 170) < 1);
    assert.ok(Math.abs((box.y + box.h / 2) * 180 - 99) < 1);
    assert.ok(Math.abs(box.w * 320 - 40) <= 3 && Math.abs(box.h * 180 - 40) <= 3);
  }
});

test('empty and malformed frames, transparent pixels and tiny flecks give no candidate', () => {
  for (const image of [null, undefined, {}, frame(), frame(0, 12), frame(1, 1),
                       { width: 320, height: 180, data: new Uint8Array(13) }]) {
    assert.equal(locateOrange(image), null);
  }
  const image = frame();
  disk(image, 80, 50, 18, [255, 140, 0, 0]);
  for (let i = 1; i < 20; i++) disk(image, i * 14, 102, 3);
  assert.equal(locateOrange(image), null);
});

test('rejects tan, wood, red and yellow disks without obscuring a real candidate', () => {
  const image = frame();
  disk(image, 45, 42, 24, [227, 196, 149, 255]);
  disk(image, 110, 42, 23, [185, 132, 91, 255]);
  disk(image, 180, 42, 23, [231, 39, 18, 255]);
  disk(image, 250, 42, 23, [245, 224, 24, 255]);
  assert.equal(locateOrange(image), null);
  disk(image, 255, 120, 12);
  assert.deepEqual(locateOrange(image), { x: 243 / 320, y: 108 / 180, w: 24 / 320, h: 24 / 180 });
});

test('bars, diagonal streaks, squares and hollow rings do not count as balls', () => {
  for (const shape of [
    (x, y) => Math.abs(x) < 80 && Math.abs(y) < 12,
    (x, y) => Math.abs(x - y) < 13 && Math.abs(y) < 42,
    (x, y) => Math.abs(x) < 20 && Math.abs(y) < 20,
    (x, y) => Math.hypot(x, y) < 28 && Math.hypot(x, y) > 16,
  ]) {
    const image = frame();
    paint(image, (x, y) => shape(x - 120, y - 90) && orange);
    assert.equal(locateOrange(image), null);
  }
});

test('two plausible disks are ambiguous even with different sizes', () => {
  for (const [a, b, gap, angle] of [[24, 14, 80, 0], [24, 14, 0, 0],
                                    [32, 7, 2, 0], [24, 14, 3, Math.PI / 4]]) {
    const image = frame();
    const separation = a + b + gap;
    disk(image, 60, 70, a);
    disk(image, 60 + separation * Math.cos(angle), 70 + separation * Math.sin(angle), b);
    assert.equal(locateOrange(image), null);
  }
});
