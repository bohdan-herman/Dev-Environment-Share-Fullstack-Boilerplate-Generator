import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { useEffect, useMemo, useRef, type ReactNode } from 'react'
import * as THREE from 'three'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'

/**
 * 3D scéna „vývojové prostředí“: skleněný kontejner se zářícím jádrem uprostřed,
 * kolem něj na drahách obíhají moduly projektu (soubory, služby) a v pozadí plují částice.
 * Scéna se mírně natáčí za kurzorem. Vše je složené z geometrie three.js – žádné modely
 * ani textury se nestahují.
 *
 * Soubor se načítá líně (React.lazy), aby knihovna three.js nezdržovala první načtení stránky.
 */

export interface DevEnvSceneProps {
  dark: boolean
  /** Bez animace – vykreslí se jediný snímek (uživatel má vypnuté animace). */
  still: boolean
  /** Scéna je mimo obrazovku – vykreslování se pozastaví. */
  paused: boolean
  /** Menší varianta (stránky přihlášení) – méně částic a bližší kamera. */
  compact?: boolean
  /** Zavolá se po vykreslení prvního snímku (scéna je připravená k zobrazení). */
  onReady?: () => void
}

interface Palette {
  primary: string
  accent: string
  core: string
  slate: string
  ring: string
  particles: string
}

const PALETTES: Record<'light' | 'dark', Palette> = {
  dark: {
    primary: '#3b82f6',
    accent: '#22d3ee',
    core: '#60a5fa',
    slate: '#334155',
    ring: '#475569',
    particles: '#7cb3ff',
  },
  light: {
    primary: '#2563eb',
    accent: '#0891b2',
    core: '#3b82f6',
    slate: '#cbd5e1',
    ring: '#94a3b8',
    particles: '#2563eb',
  },
}

/** Odlesky na skle a kovu: místo stahované HDR mapy se použije vygenerovaná „místnost“. */
function StudioEnvironment() {
  const gl = useThree((state) => state.gl)
  const texture = useMemo(() => {
    const pmrem = new THREE.PMREMGenerator(gl)
    const result = pmrem.fromScene(new RoomEnvironment(), 0.04).texture
    pmrem.dispose()
    return result
  }, [gl])

  useEffect(() => () => texture.dispose(), [texture])

  // Textura se připojí jako scene.environment.
  return <primitive object={texture} attach="environment" />
}

/** Skleněný kontejner se zářícím jádrem – symbol izolovaného vývojového prostředí. */
function Core({ palette, dark }: { palette: Palette; dark: boolean }) {
  const group = useRef<THREE.Group>(null)
  const inner = useRef<THREE.Mesh>(null)
  const wire = useRef<THREE.Mesh>(null)
  const glass = useMemo(() => new RoundedBoxGeometry(1.7, 1.7, 1.7, 6, 0.22), [])

  useEffect(() => () => glass.dispose(), [glass])

  useFrame(({ clock }, delta) => {
    const t = clock.getElapsedTime()
    if (group.current) {
      group.current.rotation.y += delta * 0.18
      group.current.rotation.x = Math.sin(t * 0.35) * 0.18
      group.current.position.y = Math.sin(t * 0.8) * 0.08
    }
    if (inner.current) {
      inner.current.rotation.x -= delta * 0.5
      inner.current.rotation.y -= delta * 0.35
      const pulse = 1 + Math.sin(t * 2) * 0.04
      inner.current.scale.setScalar(pulse)
    }
    if (wire.current) {
      wire.current.rotation.y += delta * 0.25
      wire.current.rotation.z += delta * 0.15
    }
  })

  return (
    <group ref={group} rotation={[0.35, 0.6, 0]}>
      <mesh geometry={glass}>
        <meshPhysicalMaterial
          color={dark ? '#dbe6ff' : '#ffffff'}
          transmission={1}
          thickness={0.9}
          roughness={0.06}
          ior={1.45}
          clearcoat={1}
          clearcoatRoughness={0.1}
          attenuationColor={palette.primary}
          attenuationDistance={2.4}
          // V tmavém režimu slabší odlesky, aby sklo nepůsobilo mléčně.
          envMapIntensity={dark ? 0.75 : 1.2}
        />
      </mesh>
      <mesh ref={inner}>
        <icosahedronGeometry args={[0.42, 0]} />
        <meshStandardMaterial
          color={palette.core}
          emissive={palette.primary}
          emissiveIntensity={1.6}
          metalness={0.2}
          roughness={0.25}
          flatShading
        />
      </mesh>
      <mesh ref={wire}>
        <icosahedronGeometry args={[0.62, 1]} />
        <meshBasicMaterial color={palette.accent} wireframe transparent opacity={0.45} />
      </mesh>
      <pointLight color={palette.primary} intensity={6} distance={4} />
    </group>
  )
}

interface OrbitProps {
  radius: number
  tilt: [number, number, number]
  speed: number
  modules: Array<{ color: string; size: number; metal?: boolean }>
  ringColor: string
}

/** Dráha s obíhajícími moduly projektu. */
function Orbit({ radius, tilt, speed, modules, ringColor }: OrbitProps) {
  const spinner = useRef<THREE.Group>(null)
  const items = useRef<Array<THREE.Mesh | null>>([])
  const geometries = useMemo(
    () => modules.map((m) => new RoundedBoxGeometry(m.size, m.size, m.size, 4, m.size * 0.18)),
    [modules],
  )

  useEffect(() => () => geometries.forEach((g) => g.dispose()), [geometries])

  useFrame((_, delta) => {
    if (spinner.current) spinner.current.rotation.y += delta * speed
    for (const mesh of items.current) {
      if (!mesh) continue
      mesh.rotation.x += delta * 0.6
      mesh.rotation.y += delta * 0.4
    }
  })

  return (
    <group rotation={tilt}>
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[radius, 0.006, 8, 160]} />
        <meshBasicMaterial color={ringColor} transparent opacity={0.55} />
      </mesh>
      <group ref={spinner}>
        {modules.map((module, index) => {
          const angle = (index / modules.length) * Math.PI * 2
          return (
            <mesh
              key={index}
              ref={(mesh) => {
                items.current[index] = mesh
              }}
              geometry={geometries[index]}
              position={[Math.cos(angle) * radius, 0, Math.sin(angle) * radius]}
            >
              <meshPhysicalMaterial
                color={module.color}
                metalness={module.metal ? 0.9 : 0.1}
                roughness={module.metal ? 0.22 : 0.35}
                clearcoat={1}
                clearcoatRoughness={0.2}
                emissive={module.color}
                emissiveIntensity={module.metal ? 0.05 : 0.25}
              />
            </mesh>
          )
        })}
      </group>
    </group>
  )
}

/** Deterministický generátor náhodných čísel – částice jsou při každém vykreslení stejně. */
function seededRandom(seed: number) {
  let state = seed
  return () => {
    state = (state + 0x6d2b79f5) | 0
    let t = Math.imul(state ^ (state >>> 15), 1 | state)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** Pomalu rotující oblak částic v pozadí. */
function Particles({ count, color }: { count: number; color: string }) {
  const points = useRef<THREE.Points>(null)
  const geometry = useMemo(() => {
    const random = seededRandom(42)
    const positions = new Float32Array(count * 3)
    for (let i = 0; i < count; i++) {
      // Body rovnoměrně na kulové slupce o poloměru 3–7.
      const r = 3 + random() * 4
      const theta = random() * Math.PI * 2
      const phi = Math.acos(2 * random() - 1)
      positions[i * 3] = r * Math.sin(phi) * Math.cos(theta)
      positions[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta) * 0.6
      positions[i * 3 + 2] = r * Math.cos(phi)
    }
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    return g
  }, [count])

  useEffect(() => () => geometry.dispose(), [geometry])

  useFrame((_, delta) => {
    if (points.current) points.current.rotation.y -= delta * 0.02
  })

  return (
    <points ref={points} geometry={geometry}>
      <pointsMaterial color={color} size={0.03} sizeAttenuation transparent opacity={0.7} />
    </points>
  )
}

/** Po prvním vykresleném snímku dá vědět, že scénu lze plynule zobrazit. */
function ReadySignal({ onReady }: { onReady?: () => void }) {
  const done = useRef(false)
  useFrame(() => {
    if (done.current) return
    done.current = true
    // Až po dokončení snímku – shadery jsou zkompilované a obraz je na plátně.
    requestAnimationFrame(() => onReady?.())
  })
  return null
}

/** Na úzkém plátně (mobil) kamera ustoupí, aby se dráhy vešly celé. */
function ResponsiveCamera({ distance }: { distance: number }) {
  useFrame(({ camera, size }) => {
    const aspect = size.width / size.height
    camera.position.z = aspect < 1.3 ? (distance * 1.3) / Math.max(aspect, 0.6) : distance
  })
  return null
}

/** Celá scéna se plynule natáčí směrem ke kurzoru. */
function PointerRig({ children }: { children: ReactNode }) {
  const group = useRef<THREE.Group>(null)

  useFrame(({ pointer }, delta) => {
    if (!group.current) return
    const ease = 1 - Math.exp(-delta * 3)
    group.current.rotation.y += (pointer.x * 0.35 - group.current.rotation.y) * ease
    group.current.rotation.x += (-pointer.y * 0.2 - group.current.rotation.x) * ease
  })

  return <group ref={group}>{children}</group>
}

export default function DevEnvScene({
  dark,
  still,
  paused,
  compact = false,
  onReady,
}: DevEnvSceneProps) {
  const palette = PALETTES[dark ? 'dark' : 'light']

  const inner = useMemo(
    () => [
      { color: palette.primary, size: 0.28 },
      { color: palette.slate, size: 0.22, metal: true },
      { color: palette.accent, size: 0.24 },
      { color: palette.slate, size: 0.2, metal: true },
    ],
    [palette],
  )
  const outer = useMemo(
    () => [
      { color: palette.accent, size: 0.2 },
      { color: palette.primary, size: 0.32, metal: true },
      { color: palette.slate, size: 0.18 },
      { color: palette.primary, size: 0.22 },
      { color: palette.accent, size: 0.26, metal: true },
    ],
    [palette],
  )

  return (
    <Canvas
      dpr={[1, 2]}
      frameloop={paused || still ? 'demand' : 'always'}
      camera={{ position: [0, 0.4, compact ? 6.2 : 6.8], fov: 42 }}
      gl={{ antialias: true, alpha: true, powerPreference: 'high-performance' }}
      style={{ background: 'transparent' }}
      // Kurzor se sleduje na celé stránce, ne jen nad plátnem.
      eventSource={document.body}
      eventPrefix="client"
    >
      <StudioEnvironment />
      <ReadySignal onReady={onReady} />
      <ResponsiveCamera distance={compact ? 6.2 : 6.8} />
      <ambientLight intensity={dark ? 0.35 : 0.8} />
      <directionalLight position={[4, 5, 3]} intensity={dark ? 1.4 : 2} />
      <directionalLight position={[-5, -2, -3]} intensity={0.6} color={palette.accent} />
      <PointerRig>
        <Core palette={palette} dark={dark} />
        <Orbit
          radius={1.9}
          tilt={[0.45, 0, 0.18]}
          speed={0.35}
          modules={inner}
          ringColor={palette.ring}
        />
        <Orbit
          radius={2.7}
          tilt={[-0.3, 0, -0.35]}
          speed={-0.22}
          modules={outer}
          ringColor={palette.ring}
        />
        <Particles count={compact ? 220 : 420} color={palette.particles} />
      </PointerRig>
    </Canvas>
  )
}
