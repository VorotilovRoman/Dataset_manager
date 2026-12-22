import { useEffect, useRef, useState, type PointerEvent } from 'react'
import type { Box, Geometry } from '../../shared/types/annotations'
import { rectangle, moveBox, validGeometry, type Point, clamp } from './geometry'

type View = { x: number; y: number; width: number; height: number }
type Gesture = { mode: 'draw' | 'move' | 'resize' | 'pan'; start: Point; view: View; client: Point; id?: string; corner?: string; original?: Geometry }
interface Props {
  url: string; width: number; height: number; boxes: Box[]; selected: string; colors: Record<string, { name: string; color_hex: string }>
  editable: boolean; canDraw: boolean; showBoxes: boolean; showNames: boolean
  onSelect: (id: string) => void; onCreate: (g: Geometry) => void; onChange: (id: string, g: Geometry) => void
}
export default function AnnotationCanvas(p: Props) {
  const svg = useRef<SVGSVGElement>(null)
  const drag = useRef<Gesture | null>(null)
  const [mode, setMode] = useState<'select' | 'draw' | 'pan'>('select')
  const [view, setView] = useState<View>({ x: 0, y: 0, width: p.width, height: p.height })
  const [ghost, setGhost] = useState<Geometry | null>(null)
  const point = (x: number, y: number): Point => {
    const matrix = svg.current?.getScreenCTM()
    if (!matrix) return { x: 0, y: 0 }
    return new DOMPoint(x, y).matrixTransform(matrix.inverse())
  }
  function start(e: PointerEvent<SVGSVGElement>) {
    if (drag.current || (e.button !== 0 && e.button !== 1)) return
    const at = point(e.clientX, e.clientY)
    const target = (e.target as Element).closest('[data-box]')
    const box = p.boxes.find(b => b.id === target?.getAttribute('data-box'))
    if (e.button === 1) {
      e.preventDefault()
      setView({ x: 0, y: 0, width: p.width, height: p.height })
      return
    }
    const pan = mode === 'pan'
    const gesture: Gesture = { mode: 'pan', start: at, view, client: { x: e.clientX, y: e.clientY } }
    if (!pan) {
      if (mode === 'draw' && p.editable && p.canDraw && (!box || e.shiftKey)) gesture.mode = 'draw'
      else if (box) {
        p.onSelect(box.id)
        if (!p.editable) return
        gesture.mode = (e.target as Element).hasAttribute('data-resize') ? 'resize' : 'move'
        gesture.corner = (e.target as Element).getAttribute('data-resize') || ''
        gesture.id = box.id; gesture.original = box.geometry
      } else p.onSelect('')
    }
    e.preventDefault()
    drag.current = gesture; e.currentTarget.setPointerCapture(e.pointerId)
  }
  function geometry(g: Gesture, at: Point): Geometry | null {
    if (g.mode === 'draw') return rectangle(g.start, at, p.width, p.height)
    if (!g.original) return null
    if (g.mode === 'move') return moveBox(g.original, at.x - g.start.x, at.y - g.start.y, p.width, p.height)
    const { x, y, width, height } = g.original
    const left = g.corner?.includes('w'), top = g.corner?.includes('n')
    return rectangle({ x: left ? x+width : x, y: top ? y+height : y },
      { x: (left ? x : x+width) + at.x-g.start.x, y: (top ? y : y+height) + at.y-g.start.y }, p.width, p.height)
  }
  function move(e: PointerEvent<SVGSVGElement>) {
    const g = drag.current
    if (!g) return
    if (g.mode === 'pan') {
      const scale = svg.current?.getScreenCTM()?.a || 1
      setView({ ...g.view, x: g.view.x - (e.clientX - g.client.x) / scale,
        y: g.view.y - (e.clientY - g.client.y) / scale })
    } else setGhost(geometry(g, point(e.clientX, e.clientY)))
  }
  function end(e: PointerEvent<SVGSVGElement>) {
    const g = drag.current
    drag.current = null; setGhost(null)
    if (!g || g.mode === 'pan' || !p.editable) return
    const next = geometry(g, point(e.clientX, e.clientY))
    if (!next || !validGeometry(next, p.width, p.height)) return
    if (g.mode === 'draw' && p.canDraw && Math.hypot(e.clientX - g.client.x, e.clientY - g.client.y) >= 3) p.onCreate(next)
    else if (g.id && Math.hypot(e.clientX-g.client.x, e.clientY-g.client.y) >= 3) p.onChange(g.id, next)
  }
  function zoom(factor: number, at: Point) {
    const width = clamp(view.width * factor, p.width / 8, p.width * 5)
    const ratio = width / view.width
    setView({ x: at.x - (at.x - view.x) * ratio, y: at.y - (at.y - view.y) * ratio, width, height: view.height * ratio })
  }
  useEffect(() => {
    const el = svg.current
    function wheel(e: WheelEvent) {
      e.preventDefault()
      if (!drag.current && e.deltaY) zoom(e.deltaY > 0 ? 1.25 : .8, point(e.clientX, e.clientY))
    }
    el?.addEventListener('wheel', wheel, { passive: false })
    return () => el?.removeEventListener('wheel', wheel)
  })
  const center = { x: view.x + view.width / 2, y: view.y + view.height / 2 }
  const [viewport, setViewport] = useState({width: 1, height: 1})
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setViewport(entry.contentRect))
    if (svg.current) observer.observe(svg.current)
    return () => observer.disconnect()
  }, [])
  const handle = view.width / 100
  return <div className="annotation-canvas">
    <div className="annotation-toolbar">
      <button className="button subtle" aria-pressed={mode === 'select'} onClick={() => setMode('select')}>Выбор</button>
      <button className="button subtle" aria-pressed={mode === 'draw'} disabled={!p.editable || !p.canDraw} onClick={() => setMode('draw')}>BBox</button>
      <button className="button subtle" aria-pressed={mode === 'pan'} onClick={() => setMode('pan')}>Рука</button>
      <button className="button subtle" onClick={() => zoom(1.25, center)}>−</button>
      <button className="button subtle" onClick={() => zoom(.8, center)}>+</button>
      <button className="button subtle" onClick={() => setView({ x: 0, y: 0, width: p.width, height: p.height })}>Fit</button>
    </div>
    <small>Колесо — зум к курсору, средняя кнопка — сброс. Тяните рамку или её угол. Рука — панорама. Shift + BBox — рисовать поверх.</small>
    <svg style={{cursor: mode === 'pan' ? 'grab' : mode === 'draw' ? 'crosshair' : 'default'}} ref={svg} aria-label="Полноразмерное изображение разметки" data-testid="annotation-canvas"
      viewBox={`${view.x} ${view.y} ${view.width} ${view.height}`}
      onPointerDown={start} onPointerMove={move} onPointerUp={end}
      onPointerCancel={() => { drag.current = null; setGhost(null) }}
      onAuxClick={e => e.preventDefault()}
      tabIndex={0} onKeyDown={e => { if (e.key === 'Escape') { drag.current = null; setGhost(null) } }}>
      <image href={p.url} width={p.width} height={p.height} />
      {p.showBoxes && p.boxes.filter(b => validGeometry(b.geometry, p.width, p.height)).map(b => {
        const g = b.geometry, color = p.colors[b.class_id]?.color_hex || '#ffcc00'
        return <g key={b.id} data-box={b.id}>
          <rect {...g} fill="transparent" stroke={color} strokeWidth={b.id === p.selected ? 3 : 1.5} vectorEffect="non-scaling-stroke"/>
          {p.showNames && <text x={g.x} y={g.y + handle * 1.5} fill={color} fontSize={handle * 1.5}>{p.colors[b.class_id]?.name || b.class_id}</text>}
        </g>
      })}
      {p.showBoxes && p.editable && mode !== 'pan' && p.boxes.filter(b => b.id === p.selected).map(b => {
        const g = b.geometry
        const size = 11 / Math.max(0.00001, Math.min(viewport.width / view.width, viewport.height / view.height))
        return <g key={b.id} data-box={b.id}>{['nw','ne','sw','se'].map(c =>
          <rect key={c} data-resize={c} x={g.x+(c.includes('e') ? g.width : 0)-size/2}
            y={g.y+(c.includes('s') ? g.height : 0)-size/2} width={size} height={size}
            stroke="#1656b8" fill="white" vectorEffect="non-scaling-stroke"
            style={{cursor: c === 'nw' || c === 'se' ? 'nwse-resize' : 'nesw-resize'}}/>)}</g>
      })}
      {ghost && <rect {...ghost} fill="none" stroke="#fff" strokeDasharray="4 3" vectorEffect="non-scaling-stroke" pointerEvents="none"/>}
    </svg>
  </div>
}
