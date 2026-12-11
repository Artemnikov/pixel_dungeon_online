export function decodeVisited(b64: string, width: number, height: number): Array<[number, number]> {
  const bin = atob(b64);
  const total = Math.min(width * height, bin.length * 8);
  const cells: Array<[number, number]> = [];
  for (let i = 0; i < total; i++) {
    if ((bin.charCodeAt(i >> 3) >> (i & 7)) & 1) cells.push([i % width, Math.floor(i / width)]);
  }
  return cells;
}
