// Find one saturated, approximately circular orange patch in upright RGBA pixels.
// A box is visual evidence only. It does not establish object identity or depth.
export function locateOrange(imageData) {
  const { width, height, data } = imageData ?? {};
  if (!Number.isSafeInteger(width) || !Number.isSafeInteger(height) ||
      width < 1 || height < 1 || data?.length !== width * height * 4) return null;

  // The zero border keeps neighbour walks inside their row. A light pixel
  // may bridge a seam, but it never contributes to the area or the bounds.
  const stride = width + 2;
  const mask = new Uint8Array(stride * (height + 2));
  let orange = 0;
  for (let y = 1, i = 0; y <= height; y++) {
    for (let x = 1; x <= width; x++, i += 4) {
      if (data[i + 3] < 192) continue;
      const r = data[i], g = data[i + 1], b = data[i + 2];
      const chroma = r - b;
      // For red > green > blue, hue in degrees is 60 * (g-b) / chroma.
      // Require saturation too, to exclude tan pots and wood surfaces.
      if (r >= 145 && chroma >= .59 * r &&
          g - b >= .18 * chroma && g - b <= .72 * chroma) {
        mask[y * stride + x] = 1;
        orange++;
      } else if (r >= 165 && g >= 130 && b >= 75 && r >= b - 10 && g >= b - 10) {
        mask[y * stride + x] = 2;
      }
    }
  }
  if (orange < 40) return null;

  const steps = [-stride - 1, -stride, -stride + 1, -1, 1, stride - 1, stride, stride + 1];
  const seam = Math.max(2, Math.round(Math.min(width, height) / 45));
  const queue = new Uint32Array(orange);
  let found = null;
  for (let seed = stride + 1; seed < mask.length - stride; seed++) {
    if (mask[seed] !== 1) continue;
    let left = width, right = 0, top = height, bottom = 0;
    let count = 1, sumX = 0, sumY = 0;
    queue[0] = seed;
    mask[seed] = 0;
    for (let i = 0; i < count; i++) {
      const p = queue[i], x = p % stride, y = Math.floor(p / stride);
      sumX += x;
      sumY += y;
      left = Math.min(left, x);
      right = Math.max(right, x);
      top = Math.min(top, y);
      bottom = Math.max(bottom, y);
      for (const step of steps) {
        let next = p + step;
        for (let gap = 0; gap < seam && mask[next] === 2; gap++) next += step;
        if (mask[next] !== 1) continue;
        mask[next] = 0;
        queue[count++] = next;
      }
    }

    const w = right - left + 1, h = bottom - top + 1;
    const fill = count / (w * h);
    if (Math.min(w, h) < 9 || Math.min(w, h) < .78 * Math.max(w, h) ||
        fill < .50 || fill > .90) continue;

    // Reject hollow outlines and shapes filling the corners of their box.
    const cx = sumX / count, cy = sumY / count;
    let center = 0, outside = 0, totalR2 = 0, maxR2 = 0;
    for (let i = 0; i < count; i++) {
      const x = queue[i] % stride, y = Math.floor(queue[i] / stride);
      const dx = (2 * x - left - right) / w;
      const dy = (2 * y - top - bottom) / h;
      const radius2 = dx * dx + dy * dy;
      if (radius2 < .36) center++;
      if (radius2 > 1.16) outside++;
      const r2 = (x - cx) ** 2 + (y - cy) ** 2;
      totalR2 += r2;
      maxR2 = Math.max(maxR2, r2);
    }
    // For a filled disk max squared distance to the centroid is twice its
    // mean. A large outlier can be a second, smaller disk bridged by mistake.
    if (center < .14 * w * h || outside > .03 * count || maxR2 > 2.8 * totalR2 / count) continue;
    if (found) return null;
    found = { x: (left - 1) / width, y: (top - 1) / height, w: w / width, h: h / height };
  }
  return found;
}
