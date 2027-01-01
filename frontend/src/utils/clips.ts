import type { Clip } from "../types";

export function countClips(items: unknown[]): string {
  return `${items.length} clip${items.length !== 1 ? "s" : ""}`;
}

export function totalSize(clips: Clip[]): string {
  const mb = clips.reduce((sum, c) => sum + c.size, 0) / 1024 / 1024;
  return mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : `${mb.toFixed(0)} MB`;
}
