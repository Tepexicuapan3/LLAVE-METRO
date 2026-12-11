import { useId, type CSSProperties } from 'react'
import type { Modalidad } from '../api/biometria'
import { huella, iris, OJO, rostro, YEMA } from '../lib/dibujoBiometrico'

export type EstadoEscaner = 'reposo' | 'leyendo' | 'coincide' | 'no_coincide'

// Se calculan una sola vez: son deterministas
const HUELLA = huella()
const IRIS = iris()
const ROSTRO = rostro()

/** Grafo de minucias: cada una se une con sus dos vecinas más cercanas, como compara un AFIS. */
const GRAFO = (() => {
  const m = HUELLA.minucias
  const aristas = new Set<string>()
  m.forEach((a, i) => {
    m.map((b, j) => ({ j, d: Math.hypot(a.x - b.x, a.y - b.y) }))
      .filter((o) => o.j !== i)
      .sort((x, y) => x.d - y.d)
      .slice(0, 2)
      .forEach(({ j }) => aristas.add(i < j ? `${i}-${j}` : `${j}-${i}`))
  })
  return [...aristas].map((k) => k.split('-').map(Number) as [number, number])
})()

/** Orden en que aparecen los 68 puntos al leer: mandíbula, cejas, nariz, ojos, boca. */
const OJOS = new Set(Array.from({ length: 12 }, (_, k) => 36 + k))

const NOMBRE: Record<Modalidad, string> = { FINGERPRINT: 'Huella', IRIS: 'Iris', FACE: 'Rostro' }
const DETALLE: Record<Modalidad, string> = { FINGERPRINT: '500 ppi', IRIS: 'NIR 850 nm', FACE: 'Solo apoyo' }

type Props = {
  modalidad: Modalidad
  estado: EstadoEscaner
  /** Texto de estado bajo la lectura. Si falta, se usa uno genérico. */
  texto?: string
  className?: string
}

/**
 * Pantalla de un lector biométrico. Cada modalidad tiene su propia animación, basada en cómo lee el lector real:
 * - Huella: el contacto crece desde el núcleo; al coincidir, las minucias se unen en un grafo.
 * - Iris: la pupila oscila en reposo y se contrae con el destello infrarrojo; el IrisCode se calcula bit a bit.
 * - Rostro: la cabeza se mece; los puntos aparecen por rasgo y hay prueba de vida con parpadeo.
 * Ilustrativo: la comparación real la hace el servidor con la plantilla cifrada.
 */
export function EscanerBiometrico({ modalidad, estado, texto, className = '' }: Props) {
  const id = useId().replace(/:/g, '')
  const generico: Record<EstadoEscaner, string> = {
    reposo: 'Listo para leer',
    leyendo: 'Leyendo…',
    coincide: 'Coincide',
    no_coincide: 'No coincide',
  }
  return (
    <figure className={`escaner ${className}`} data-estado={estado} data-modalidad={modalidad}>
      <svg viewBox="0 0 200 200" role="img" aria-label={`Lector de ${NOMBRE[modalidad].toLowerCase()}: ${texto ?? generico[estado]}`}>
        <defs>
          <clipPath id={`rev-${id}`}>
            <rect className="escaner__revelado" x="0" y="0" width="200" height="200" />
          </clipPath>
        </defs>
        {modalidad === 'FINGERPRINT' && <Huella id={id} />}
        {modalidad === 'IRIS' && <Iris id={id} />}
        {modalidad === 'FACE' && <Rostro id={id} />}
        <rect className="escaner__barra" x="0" y="0" width="200" height="2" />
        <Esquinas />
      </svg>
      <figcaption className="escaner__pie">
        <span className="escaner__modalidad">{NOMBRE[modalidad]} · {DETALLE[modalidad]}</span>
        <span className="escaner__texto" role="status">{texto ?? generico[estado]}</span>
      </figcaption>
    </figure>
  )
}

function Esquinas() {
  const l = 16
  return (
    <g className="escaner__esquinas">
      <path d={`M8 ${8 + l}V8H${8 + l}`} />
      <path d={`M${192 - l} 8H192V${8 + l}`} />
      <path d={`M8 ${192 - l}V192H${8 + l}`} />
      <path d={`M${192 - l} 192H192V${192 - l}`} />
    </g>
  )
}

/** Variable --i para escalonar animaciones y transiciones desde CSS. */
const orden = (i: number) => ({ '--i': i }) as CSSProperties

function Huella({ id }: { id: string }) {
  const crestas = HUELLA.crestas.map((d, i) => <path key={i} d={d} />)
  const m = HUELLA.minucias
  return (
    <>
      <defs>
        <clipPath id={`yema-${id}`}>
          <ellipse cx={YEMA.cx} cy={YEMA.cy} rx={YEMA.rx} ry={YEMA.ry} />
        </clipPath>
        {/* Área de contacto: crece desde el núcleo al apoyar el dedo */}
        <clipPath id={`contacto-${id}`}>
          <circle className="escaner__contacto" cx="100" cy="96" r="110" />
        </clipPath>
        <radialGradient id={`vin-${id}`} cx="50%" cy="48%" r="55%">
          <stop offset="55%" stopColor="#fff" />
          <stop offset="100%" stopColor="#fff" stopOpacity="0" />
        </radialGradient>
        <mask id={`mask-${id}`}>
          <ellipse cx={YEMA.cx} cy={YEMA.cy} rx={YEMA.rx} ry={YEMA.ry} fill={`url(#vin-${id})`} />
        </mask>
      </defs>
      <g className="escaner__dedo">
        <g mask={`url(#mask-${id})`} clipPath={`url(#yema-${id})`}>
          <g className="escaner__base escaner__crestas">{crestas}</g>
          <g clipPath={`url(#contacto-${id})`}>
            <g className="escaner__luz escaner__crestas">{crestas}</g>
          </g>
        </g>
        <g className="escaner__grafo">
          {GRAFO.map(([a, b], i) => (
            <path key={i} d={`M${m[a].x} ${m[a].y}L${m[b].x} ${m[b].y}`} pathLength={1} style={orden(i)} />
          ))}
        </g>
        <g className="escaner__marcas">
          {m.map((x, i) => {
            const fin: [number, number] = [x.x + 7 * Math.cos(x.angulo), x.y + 7 * Math.sin(x.angulo)]
            return (
              <g key={i} style={orden(i)}>
                {x.tipo === 'final'
                  ? <circle cx={x.x} cy={x.y} r="3" />
                  : <rect x={x.x - 2.8} y={x.y - 2.8} width="5.6" height="5.6" />}
                <path d={`M${x.x} ${x.y}L${fin[0]} ${fin[1]}`} />
              </g>
            )
          })}
        </g>
      </g>
    </>
  )
}

function Iris({ id }: { id: string }) {
  const { cx, cy, iris: R, pupila } = OJO
  const parpados = 'M14 98Q100 24 186 98Q100 166 14 98Z'
  return (
    <>
      <defs>
        <clipPath id={`ojo-${id}`}><path d={parpados} /></clipPath>
        <radialGradient id={`iris-${id}`}>
          <stop offset="30%" stopColor="#6f6f6f" />
          <stop offset="85%" stopColor="#4a4a4a" />
          <stop offset="100%" stopColor="#262626" />
        </radialGradient>
        <radialGradient id={`esc-${id}`} cx="50%" cy="45%" r="60%">
          <stop offset="0%" stopColor="#bdbdbd" />
          <stop offset="100%" stopColor="#5c5c5c" />
        </radialGradient>
        <linearGradient id={`piel-${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#3b3b3b" />
          <stop offset="92%" stopColor="#5a5a5a" />
          <stop offset="100%" stopColor="#1c1c1c" />
        </linearGradient>
      </defs>
      {/* Imagen en escala de grises, como la entrega una cámara de iris en infrarrojo cercano */}
      <g clipPath={`url(#ojo-${id})`}>
        <g className="escaner__nir">
          <rect x="0" y="0" width="200" height="200" fill={`url(#esc-${id})`} />
          <circle cx={cx} cy={cy} r={R} fill={`url(#iris-${id})`} />
          {IRIS.fibras.map((fb, i) => (
            <path key={i} d={fb.d} fill="none" strokeLinecap="round"
              stroke={`hsl(0 0% ${fb.gris}%)`} strokeWidth={fb.ancho} opacity={fb.opacidad} />
          ))}
          {IRIS.criptas.map((c, i) => (
            <ellipse key={i} cx={c.x} cy={c.y} rx={c.rx} ry={c.ry} fill="#1e1e1e" opacity="0.55"
              transform={`rotate(${c.giro} ${c.x} ${c.y})`} />
          ))}
          <path d={IRIS.collarete} fill="none" stroke="#a3a3a3" strokeWidth="1.3" opacity="0.7" />
          <circle cx={cx} cy={cy} r={R} fill="none" stroke="#1a1a1a" strokeWidth="3" opacity="0.8" />
          <circle className="escaner__pupila" cx={cx + 1.5} cy={cy} r={pupila} fill="#050505" />
          <circle cx={cx - 5} cy={cy - 6} r="2.6" fill="#f5f5f5" />
          <circle cx={cx + 7} cy={cy - 6} r="2.6" fill="#f5f5f5" />
          <path d="M14 98Q100 24 186 98Q100 52 14 98Z" fill="#000" opacity="0.35" />
        </g>
        {/* Párpado: baja y sube de vez en cuando */}
        <rect className="escaner__parpado" x="0" y="22" width="200" height="148" fill={`url(#piel-${id})`} />
      </g>
      <path d={parpados} fill="none" className="escaner__contorno" />
      <g className="escaner__seg">
        <circle className="escaner__seg-pupila" cx={cx + 1.5} cy={cy} r={pupila + 1} pathLength={1} />
        <circle cx={cx} cy={cy} r={R} pathLength={1} />
        <path d="M30 86Q100 40 170 86" pathLength={1} />
        <path d="M34 112Q100 150 166 112" pathLength={1} />
      </g>
      <circle className="escaner__anillo" cx={cx} cy={cy} r={R + 8} />
      <g className="escaner__marcas escaner__codigo">
        {IRIS.codigo.map((b, i) => (
          <rect key={i} x={36 + (i % 32) * 4} y={170 + Math.floor(i / 32) * 4} width="3.4" height="3.4"
            fillOpacity={b ? 1 : 0.2} style={orden(i % 32)} />
        ))}
      </g>
    </>
  )
}

function Rostro({ id }: { id: string }) {
  const { puntos, lineas, referencias, contorno } = ROSTRO
  const malla = lineas.map(([a, b], i) => (
    <line key={i} x1={puntos[a][0]} y1={puntos[a][1]} x2={puntos[b][0]} y2={puntos[b][1]} />
  ))
  const punto = (i: number) => <circle key={i} cx={puntos[i][0]} cy={puntos[i][1]} r="1.5" style={orden(i)} />
  const refs = Array.from({ length: referencias }, (_, i) => i)
  return (
    <>
      <defs>
        <radialGradient id={`piel-${id}`} cx="50%" cy="42%" r="60%">
          <stop offset="0%" stopColor="#fff" stopOpacity="0.16" />
          <stop offset="100%" stopColor="#fff" stopOpacity="0.02" />
        </radialGradient>
      </defs>
      <g className="escaner__cabeza">
        <polygon points={contorno.map((k) => puntos[k].join(',')).join(' ')} fill={`url(#piel-${id})`} />
        <g className="escaner__base escaner__malla">{malla}</g>
        <g clipPath={`url(#rev-${id})`}>
          <g className="escaner__luz escaner__malla">{malla}</g>
        </g>
        <g className="escaner__marcas escaner__puntos">
          {refs.filter((i) => !OJOS.has(i)).map(punto)}
          {/* Ojos aparte: parpadean en la prueba de vida */}
          <g className="escaner__ojo">{refs.filter((i) => i >= 36 && i < 42).map(punto)}</g>
          <g className="escaner__ojo">{refs.filter((i) => i >= 42 && i < 48).map(punto)}</g>
        </g>
      </g>
    </>
  )
}
