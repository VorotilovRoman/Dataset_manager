import type { Geometry } from '../../shared/types/annotations'
export interface Point { x: number; y: number }
export const clamp = (v: number, low: number, high: number) => Math.min(high, Math.max(low, v))
export function boundPoint(p: Point, w: number, h: number): Point {
  return { x: clamp(p.x, 0, w), y: clamp(p.y, 0, h) }
}
export function rectangle(a: Point, b: Point, w: number, h: number): Geometry {
  a = boundPoint(a, w, h); b = boundPoint(b, w, h)
  return { x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), width: Math.abs(a.x - b.x), height: Math.abs(a.y - b.y) }
}
export function validGeometry(g: Geometry, w: number, h: number): boolean {
  return Object.values(g).every(Number.isFinite) && g.x >= 0 && g.y >= 0 &&
    g.width > 0 && g.height > 0 && g.x + g.width <= w && g.y + g.height <= h
}
export function moveBox(g: Geometry, dx: number, dy: number, w: number, h: number): Geometry {
  return { ...g, x: clamp(g.x + dx, 0, w - g.width), y: clamp(g.y + dy, 0, h - g.height) }
}
