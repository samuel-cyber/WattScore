"use client";
import { useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { ContactShadows, Html, RoundedBox } from "@react-three/drei";
import * as THREE from "three";
import type { ControlChart } from "@/lib/types";

const BONE = "#EFE7D6";
const INDIGO = "#2A3368";
const AMBER = "#F2A516";
const COL_W = 0.62;
const GAP = 0.98;

type Col = { week: number; intensity: number; h: number; flagged: boolean; above: boolean; date: string };

function useColumns(chart: ControlChart) {
  return useMemo(() => {
    const { lph, sigma } = chart.baseline;
    const vals = chart.weeks.map((w) => w.intensity ?? lph);
    const lo = Math.min(lph - 3 * sigma, ...vals);
    const hi = Math.max(lph + 3 * sigma, ...vals);
    // Height maps the L/h reading onto 0.5..3.4 world units, so drift is visible but honest in order.
    const toH = (v: number) => 0.5 + ((v - lo) / (hi - lo)) * 2.9;
    const cols: Col[] = chart.weeks.map((w) => {
      const v = w.intensity ?? lph;
      return { week: w.week, intensity: v, h: toH(v), flagged: w.flagged, above: v > lph + 2 * sigma, date: w.start_date };
    });
    return { cols, baseH: toH(lph), lph };
  }, [chart]);
}

function Column({ c, i, n, reduced }: { c: Col; i: number; n: number; reduced: boolean }) {
  const group = useRef<THREE.Group>(null);
  const mat = useRef<THREE.MeshStandardMaterial>(null);
  const [hover, setHover] = useState(false);
  const start = useRef<number | null>(null);
  const x = (i - (n - 1) / 2) * GAP;
  const hot = c.flagged || c.above;

  useFrame((state) => {
    if (!group.current) return;
    if (start.current === null) start.current = state.clock.elapsedTime;
    // Columns rise in sequence, week by week, like the ledger being written.
    const t = reduced ? 1 : Math.min(1, Math.max(0, (state.clock.elapsedTime - start.current - i * 0.12) / 0.7));
    const ease = 1 - Math.pow(1 - t, 3);
    const s = Math.max(0.001, ease);
    group.current.scale.y = THREE.MathUtils.lerp(group.current.scale.y, s, 0.25);
    group.current.position.y = THREE.MathUtils.lerp(group.current.position.y, hover ? 0.12 : 0, 0.2);
    if (mat.current && hot) {
      // Amber columns breathe slightly so the eye finds them.
      mat.current.emissiveIntensity = 0.35 + (reduced ? 0 : Math.sin(state.clock.elapsedTime * 2.2 + i) * 0.12);
    }
  });

  return (
    <group position={[x, 0, 0]}>
      <group ref={group} scale={[1, 0.001, 1]}>
        <RoundedBox
          args={[COL_W, c.h, COL_W]}
          radius={0.04}
          smoothness={3}
          position={[0, c.h / 2, 0]}
          castShadow
          onPointerOver={(e) => {
            e.stopPropagation();
            setHover(true);
          }}
          onPointerOut={() => setHover(false)}
        >
          <meshStandardMaterial
            ref={mat}
            color={hot ? AMBER : hover ? "#F8F3E8" : BONE}
            emissive={hot ? AMBER : "#000000"}
            emissiveIntensity={hot ? 0.35 : 0}
            roughness={0.55}
            metalness={0.05}
          />
        </RoundedBox>
      </group>
      {hover && (
        <Html position={[0, c.h + 0.55, 0]} center zIndexRange={[20, 0]}>
          <div className="pointer-events-none whitespace-nowrap rounded-[3px] border border-[#EFE7D6]/30 bg-[#0E1330]/95 px-2.5 py-1.5 text-[12px] leading-4 text-[#EFE7D6]">
            <div className="font-semibold">Week {c.week}</div>
            <div className="tabular-nums opacity-80">{c.intensity.toFixed(2)} L/h</div>
          </div>
        </Html>
      )}
    </group>
  );
}

function Scene({ chart, reduced }: { chart: ControlChart; reduced: boolean }) {
  const { cols, baseH } = useColumns(chart);
  const rig = useRef<THREE.Group>(null);
  const width = cols.length * GAP + 0.6;

  useFrame((state) => {
    if (!rig.current) return;
    const t = state.clock.elapsedTime;
    const targetY = reduced ? -0.32 : -0.32 + Math.sin(t * 0.25) * 0.1 + state.pointer.x * 0.2;
    const targetX = reduced ? 0 : state.pointer.y * -0.06;
    rig.current.rotation.y = THREE.MathUtils.lerp(rig.current.rotation.y, targetY, 0.05);
    rig.current.rotation.x = THREE.MathUtils.lerp(rig.current.rotation.x, targetX, 0.05);
  });

  return (
    <>
      <ambientLight intensity={0.55} />
      <directionalLight position={[4, 8, 6]} intensity={1.6} castShadow shadow-mapSize={[1024, 1024]} />
      <directionalLight position={[-6, 3, -4]} intensity={0.35} color="#8FA0FF" />
      <group ref={rig} position={[0, -1.9, 0]}>
        {/* Ledger slab the columns stand on */}
        <mesh position={[0, -0.06, 0]} receiveShadow>
          <boxGeometry args={[width, 0.12, 2.1]} />
          <meshStandardMaterial color={INDIGO} roughness={0.8} />
        </mesh>
        {/* Calibrated baseline: a thin translucent plane through the columns */}
        <mesh position={[0, baseH, 0]}>
          <boxGeometry args={[width, 0.012, 2.1]} />
          <meshStandardMaterial color="#DCDEEA" transparent opacity={0.28} roughness={0.2} />
        </mesh>
        <mesh position={[0, baseH, 1.05]}>
          <boxGeometry args={[width, 0.03, 0.03]} />
          <meshStandardMaterial color="#DCDEEA" emissive="#DCDEEA" emissiveIntensity={0.4} />
        </mesh>
        {cols.map((c, i) => (
          <Column key={c.week} c={c} i={i} n={cols.length} reduced={reduced} />
        ))}
        <ContactShadows position={[0, 0.005, 0]} opacity={0.35} scale={width + 2} blur={2.4} far={4} color="#000010" />
      </group>
    </>
  );
}

export default function FuelColumns3D({ chart, reduced }: { chart: ControlChart; reduced: boolean }) {
  return (
    <Canvas
      shadows
      dpr={[1, 2]}
      camera={{ position: [0, 3.1, 13.5], fov: 34 }}
      gl={{ antialias: true, alpha: true }}
      aria-label="3D model of twelve weeks of fuel per running hour. Amber columns rose above the calibrated baseline."
      role="img"
    >
      <Scene chart={chart} reduced={reduced} />
    </Canvas>
  );
}
