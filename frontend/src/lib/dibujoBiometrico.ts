/**
 * Geometría procedural de las muestras biométricas que dibuja <EscanerBiometrico>. Funciones puras y
 * deterministas (semilla fija): mismo dibujo en cada render y en cada equipo. Todo en un lienzo de 200×200.
 * Es ilustración: no tiene relación con las plantillas reales, que nunca llegan al navegador.
 */

export type Punto = [number, number]

/** Generador pseudoaleatorio (mulberry32) para que el dibujo sea siempre el mismo. */
function azar(semilla: number) {
  let a = semilla >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

const f = (n: number) => n.toFixed(1)

/** Curva suave que pasa por todos los puntos (Catmull-Rom convertida a Bézier cúbicas). */
export function curva(p: Punto[], cerrada = false): string {
  if (p.length < 2) return ''
  const n = p.length
  const en = (i: number) => (cerrada ? p[(i + n) % n] : p[Math.max(0, Math.min(n - 1, i))])
  let d = `M${f(p[0][0])} ${f(p[0][1])}`
  for (let i = 0; i < (cerrada ? n : n - 1); i++) {
    const [p0, p1, p2, p3] = [en(i - 1), en(i), en(i + 1), en(i + 2)]
    d += `C${f(p1[0] + (p2[0] - p0[0]) / 6)} ${f(p1[1] + (p2[1] - p0[1]) / 6)} `
      + `${f(p2[0] - (p3[0] - p1[0]) / 6)} ${f(p2[1] - (p3[1] - p1[1]) / 6)} ${f(p2[0])} ${f(p2[1])}`
  }
  return cerrada ? `${d}Z` : d
}

// ---------------------------------------------------------------- Huella

export type Minucia = { x: number; y: number; tipo: 'final' | 'bifurcacion'; angulo: number }

/** Contorno de la yema (elipse) y prueba de si un punto queda bien adentro. */
export const YEMA = { cx: 100, cy: 102, rx: 62, ry: 80 }
const enYema = (x: number, y: number, margen = 0.82) =>
  ((x - YEMA.cx) / (YEMA.rx * margen)) ** 2 + ((y - YEMA.cy) / (YEMA.ry * margen)) ** 2 < 1

/**
 * Patrón de verticilo: anillos deformados alrededor de un núcleo que deriva hacia abajo, con cortes
 * (terminaciones de cresta) y ramas (bifurcaciones). Devuelve las crestas y las minucias que marcaría un AFIS.
 */
export function huella(semilla = 7) {
  const r = azar(semilla)
  const crestas: string[] = []
  const candidatas: Minucia[] = []
  const N = 28
  const PASOS = 90
  const radio = (i: number) => 2.4 + i * 3.2
  const anillo = (i: number, t: number): Punto => {
    const r0 = radio(i)
    const d = 1 + 0.05 * Math.sin(2 * t + i * 0.15) + 0.035 * Math.sin(5 * t + i * 0.4) * Math.min(1, i / 8)
    return [100 - i * 0.3 + r0 * 0.9 * d * Math.cos(t), 92 + i * 0.6 + r0 * 1.22 * d * Math.sin(t)]
  }
  const tangente = (i: number, t: number) => {
    const [a, b] = [anillo(i, t - 0.02), anillo(i, t + 0.02)]
    return Math.atan2(b[1] - a[1], b[0] - a[0])
  }

  for (let i = 0; i < N; i++) {
    const r0 = radio(i)
    // El núcleo es un lazo abierto por abajo; los demás anillos tienen 0 a 2 cortes
    const cortes: [number, number][] = i < 3
      ? [[Math.PI / 2 - 0.7, Math.PI / 2 + 0.7]]
      : Array.from({ length: Math.floor(r() * 2.4) }, () => {
        const c = r() * 2 * Math.PI
        const w = Math.min(0.9, (3 + r() * 5) / r0)
        return [c - w / 2, c + w / 2] as [number, number]
      })
    const enCorte = (t: number) => cortes.some(([a, b]) => {
      const x = ((t - a) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI)
      return x < b - a
    })
    const inicio = cortes.length ? cortes[0][1] : 0
    let tramo: Punto[] = []
    let tramoT: number[] = []
    const cerrar = () => {
      if (tramo.length > 2) {
        crestas.push(curva(tramo))
        for (const [k, sentido] of [[0, Math.PI], [tramo.length - 1, 0]] as const) {
          const [x, y] = tramo[k]
          candidatas.push({ x, y, tipo: 'final', angulo: tangente(i, tramoT[k]) + sentido })
        }
      }
      tramo = []
      tramoT = []
    }
    for (let k = 0; k <= PASOS; k++) {
      const t = inicio + (k / PASOS) * 2 * Math.PI
      if (enCorte(t) && k > 0 && k < PASOS) cerrar()
      else {
        tramo.push(anillo(i, t))
        tramoT.push(t)
      }
    }
    if (!cortes.length && tramo.length) {
      crestas.push(curva(tramo.slice(0, -1), true))
      tramo = []
    }
    cerrar()

    // Bifurcación: una rama que salta al anillo siguiente
    if (i >= 4 && i < N - 2 && r() < 0.4) {
      const t = r() * 2 * Math.PI
      const d = 5 / r0
      const a = anillo(i, t)
      const [m1, m2] = [anillo(i, t + d), anillo(i + 1, t + d)]
      crestas.push(curva([a, [(m1[0] + m2[0]) / 2, (m1[1] + m2[1]) / 2], anillo(i + 1, t + 2 * d)]))
      candidatas.push({ x: a[0], y: a[1], tipo: 'bifurcacion', angulo: tangente(i, t) })
    }
  }

  // Minucias que se marcan: bien adentro de la yema y no amontonadas
  const minucias: Minucia[] = []
  for (const m of candidatas.filter((c) => enYema(c.x, c.y)).sort(() => r() - 0.5)) {
    if (minucias.every((o) => Math.hypot(o.x - m.x, o.y - m.y) > 16)) minucias.push(m)
    if (minucias.length === 14) break
  }
  return { crestas, minucias }
}

// ---------------------------------------------------------------- Iris

export const OJO = { cx: 100, cy: 98, iris: 44, pupila: 15 }

export type Fibra = { d: string; gris: number; ancho: number; opacidad: number }

/** Iris en infrarrojo cercano: fibras radiales, collarete, criptas y el IrisCode (bits) que resulta. */
export function iris(semilla = 11) {
  const r = azar(semilla)
  const { cx, cy, iris: R, pupila: rp } = OJO
  const polar = (rad: number, a: number): Punto => [cx + rad * Math.cos(a), cy + rad * Math.sin(a)]

  const fibras: Fibra[] = Array.from({ length: 220 }, (_, i) => {
    const a = (i / 220) * 2 * Math.PI + (r() - 0.5) * 0.03
    const r1 = rp + 1 + r() * 3
    const r2 = 22 + r() * (R - 22) * (r() < 0.45 ? 1 : 0.55)
    const giro = (r() - 0.5) * 0.14
    const [p1, pm, p2] = [polar(r1, a), polar((r1 + r2) / 2, a + giro), polar(r2, a + giro * 1.6)]
    return {
      d: `M${f(p1[0])} ${f(p1[1])}Q${f(pm[0])} ${f(pm[1])} ${f(p2[0])} ${f(p2[1])}`,
      gris: Math.round(38 + r() * 46),
      ancho: +(0.45 + r() * 1.1).toFixed(2),
      opacidad: +(0.4 + r() * 0.55).toFixed(2),
    }
  })

  const fase = r() * 6
  const collarete = curva(
    Array.from({ length: 56 }, (_, k) => {
      const a = (k / 56) * 2 * Math.PI
      return polar(24.5 + 2.2 * Math.sin(14 * a + fase) + (r() - 0.5) * 1.2, a)
    }),
    true,
  )

  const criptas = Array.from({ length: 13 }, () => {
    const a = r() * 2 * Math.PI
    const [x, y] = polar(27 + r() * 13, a)
    return { x, y, rx: 1.1 + r() * 1.8, ry: 2.4 + r() * 2.6, giro: (a * 180) / Math.PI }
  })

  /** 4 filas × 32 bits, como la banda de un IrisCode */
  const codigo = Array.from({ length: 128 }, () => r() < 0.5)
  return { fibras, collarete, criptas, codigo }
}

// ---------------------------------------------------------------- Rostro

/** Los 68 puntos de referencia clásicos (mandíbula, cejas, nariz, ojos, boca) en una caja de 100×100. */
function referencias(): Punto[] {
  const mandibula = Array.from({ length: 17 }, (_, k): Punto => {
    const t = ((170 - k * 10) * Math.PI) / 180
    return [50 + 40 * Math.cos(t) * (0.78 + 0.22 * Math.abs(Math.cos(t))), 38 + 56 * Math.sin(t)]
  })
  const ceja = (x0: number, x1: number, sube: boolean) =>
    Array.from({ length: 5 }, (_, k): Punto => {
      const u = k / 4
      return [x0 + (x1 - x0) * u, 31 - 4 * Math.sin(Math.PI * (sube ? u * 0.85 + 0.15 : u * 0.85))]
    })
  const ojo = (c: number): Punto[] => [
    [c - 7, 40], [c - 3, 37.6], [c + 3, 37.6], [c + 7, 40], [c + 3, 42.2], [c - 3, 42.2],
  ]
  return [
    ...mandibula,
    ...ceja(18, 43, true),
    ...ceja(57, 82, false),
    [50, 39], [50, 45], [50, 51], [50, 57],
    [42, 62.5], [46, 64.2], [50, 65.2], [54, 64.2], [58, 62.5],
    ...ojo(33),
    ...ojo(67),
    [37, 76], [41.5, 73], [46, 71.6], [50, 72.6], [54, 71.6], [58.5, 73],
    [63, 76], [58.5, 80], [54, 82], [50, 82.6], [46, 82], [41.5, 80],
    [40, 76], [46, 75], [50, 75.5], [54, 75], [60, 76], [54, 77.6], [50, 78.2], [46, 77.6],
  ]
}

/** Triangulación de Delaunay (Bowyer-Watson). Pocos puntos: la versión directa basta. */
function delaunay(p: Punto[]): [number, number, number][] {
  const n = p.length
  const todos: Punto[] = [...p, [-2000, -2000], [2000, -2000], [0, 2000]]
  let tris: [number, number, number][] = [[n, n + 1, n + 2]]
  const circulo = ([a, b, c]: [number, number, number]) => {
    const [[ax, ay], [bx, by], [cx, cy]] = [todos[a], todos[b], todos[c]]
    const d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    const ux = ((ax ** 2 + ay ** 2) * (by - cy) + (bx ** 2 + by ** 2) * (cy - ay) + (cx ** 2 + cy ** 2) * (ay - by)) / d
    const uy = ((ax ** 2 + ay ** 2) * (cx - bx) + (bx ** 2 + by ** 2) * (ax - cx) + (cx ** 2 + cy ** 2) * (bx - ax)) / d
    return { ux, uy, r2: (ax - ux) ** 2 + (ay - uy) ** 2 }
  }
  for (let i = 0; i < n; i++) {
    const [x, y] = p[i]
    const malos = tris.filter((t) => {
      const c = circulo(t)
      return (x - c.ux) ** 2 + (y - c.uy) ** 2 < c.r2
    })
    const cuenta = new Map<string, [number, number]>()
    const veces = new Map<string, number>()
    for (const [a, b, c] of malos) {
      for (const [u, v] of [[a, b], [b, c], [c, a]] as const) {
        const k = u < v ? `${u}-${v}` : `${v}-${u}`
        cuenta.set(k, [u, v])
        veces.set(k, (veces.get(k) ?? 0) + 1)
      }
    }
    tris = tris.filter((t) => !malos.includes(t))
    for (const [k, [u, v]] of cuenta) if (veces.get(k) === 1) tris.push([u, v, i])
  }
  return tris.filter((t) => t.every((v) => v < n))
}

/** Malla facial: 68 referencias más frente y mejillas, triangulada. Escalada al lienzo de 200×200. */
export function rostro() {
  const ref = referencias()
  const frente = Array.from({ length: 9 }, (_, k): Punto => {
    const t = ((190 + k * 20) * Math.PI) / 180
    return [50 + 40 * Math.cos(t), 40 + 34 * Math.sin(t)]
  })
  const apoyo: Punto[] = [[35, 19], [50, 17], [65, 19], [50, 28], [22, 56], [78, 56], [30, 67], [70, 67], [50, 88],
    [40, 52], [60, 52]]
  const caja = [...ref, ...frente, ...apoyo]
  const lienzo = caja.map(([x, y]): Punto => [100 + (x - 50) * 1.5, 16 + y * 1.55])
  const aristas = new Set<string>()
  for (const [a, b, c] of delaunay(lienzo)) {
    for (const [u, v] of [[a, b], [b, c], [c, a]]) aristas.add(u < v ? `${u}-${v}` : `${v}-${u}`)
  }
  const lineas = [...aristas].map((k) => k.split('-').map(Number) as [number, number])
  // Contorno: frente de izquierda a derecha y mandíbula de derecha a izquierda
  const contorno = [...frente.map((_, k) => ref.length + k), ...Array.from({ length: 17 }, (_, k) => 16 - k)]
  return { puntos: lienzo, lineas, referencias: ref.length, contorno }
}
