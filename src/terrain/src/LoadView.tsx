import { useId, useMemo, useRef, useState, type PointerEvent } from "react";
import { RotateCcw } from "lucide-react";
import type { Placement, Vehicle } from "./api";

type Point3 = readonly [number, number, number];
type Point2 = readonly [number, number];

interface Props {
  vehicle: Vehicle;
  placements: Placement[];
  loaded: string[];
  selected?: string;
  onSelect: (id: string) => void;
  returnBay?: { x: number; y: number; z: number; length: number; width: number; height: number };
}

// Orthographic projection uses every physical coordinate, including elevation.
// SVG keeps this usable on mobile without WebGL, external assets or a GPU.
export function LoadView({ vehicle, placements, loaded, selected, onSelect, returnBay }: Props) {
  const [azimuth, setAzimuth] = useState(35);
  const [elevation, setElevation] = useState(28);
  const [layer, setLayer] = useState("all");
  const [dragging, setDragging] = useState(false);
  const drag = useRef<{ id: number; x: number; y: number; yaw: number; pitch: number; moved: boolean; parcel?: string } | undefined>(undefined);
  const suppressClick = useRef(false);
  const uid = useId();
  const levels = [...new Set(placements.map(p => p.z))].sort((a, b) => a - b);
  const length = vehicle.length_cm, width = vehicle.width_cm, height = vehicle.height_cm;
  const yaw = azimuth * Math.PI / 180;
  const pitch = elevation * Math.PI / 180;

  function project([x, y, z]: Point3): Point2 {
    const horizontal = x * Math.cos(yaw) - y * Math.sin(yaw);
    const depth = x * Math.sin(yaw) + y * Math.cos(yaw);
    return [horizontal, depth * Math.sin(pitch) - z * Math.cos(pitch)];
  }

  const corners: Point3[] = [
    [0, 0, 0], [length, 0, 0], [length, width, 0], [0, width, 0],
    [0, 0, height], [length, 0, height], [length, width, height], [0, width, height],
  ];
  const projected = corners.map(project);
  const minX = Math.min(...projected.map(p => p[0])) - 24;
  const minY = Math.min(...projected.map(p => p[1])) - 25;
  const viewWidth = Math.max(...projected.map(p => p[0])) - minX + 24;
  const viewHeight = Math.max(...projected.map(p => p[1])) - minY + 27;
  const poly = (points: readonly Point3[]) => points.map(p => project(p).join(",")).join(" ");
  const loadedIds = useMemo(() => new Set(loaded), [loaded]);
  const outline = [[0, 1], [1, 2], [2, 3], [3, 0], [0, 4], [1, 5],
    [2, 6], [3, 7], [4, 5], [5, 6], [6, 7], [7, 4]];
  const faces: { key: string; box: Placement; points: Point3[]; shade: number }[] = [];
  const silhouettes: { box: Placement; points: string }[] = [];

  for (const box of placements) {
    if (layer !== "all" && box.z !== Number(layer)) continue;
    const x = box.x, y = box.y, z = box.z;
    const X = x + box.length, Y = y + box.width, Z = z + box.height;
    silhouettes.push({ box, points: poly([
      [X, y, z], [X, Y, z], [x, Y, z], [x, Y, Z], [x, y, Z], [X, y, Z],
    ]) });
    const sides: Point3[][] = [
      [[x, Y, z], [X, Y, z], [X, Y, Z], [x, Y, Z]],
      [[X, y, z], [X, Y, z], [X, Y, Z], [X, y, Z]],
      [[x, y, Z], [X, y, Z], [X, Y, Z], [x, Y, Z]],
    ];
    sides.forEach((points, index) => {
      faces.push({ key: `${box.id}-${index}`, box, points, shade: index });
    });
  }
  const colors = [["#9bafa2", "#718e7e", "#c5d6c9"], ["#c4ac7d", "#a58b5e", "#e7d4ae"],
    ["#91a7bb", "#6d889f", "#c0d3e2"], ["#baa293", "#9d8272", "#dcc6b7"]];
  const colorIndex = new Map(placements.map((p, i) => [p.id, i % colors.length]));

  function before(a: Placement, b: Placement): boolean {
    return a.x + a.length <= b.x || a.y + a.width <= b.y || a.z + a.height <= b.z;
  }

  function move(event: PointerEvent<SVGSVGElement>) {
    const start = drag.current;
    if (!start || start.id !== event.pointerId) return;
    const dx = event.clientX - start.x, dy = event.clientY - start.y;
    if (!start.moved && Math.hypot(dx, dy) < 5) return;
    start.moved = true;
    suppressClick.current = true;
    setDragging(true);
    // Keep the camera in the octant supported by the face masks.
    setAzimuth(Math.max(10, Math.min(80, start.yaw + dx * .3)));
    setElevation(Math.max(10, Math.min(65, start.pitch - dy * .3)));
  }

  function finish(event: PointerEvent<SVGSVGElement>) {
    const start = drag.current;
    if (!start || start.id !== event.pointerId) return;
    if (event.type === "pointerup" && !start.moved && start.parcel
      && Math.hypot(event.clientX - start.x, event.clientY - start.y) < 5) onSelect(start.parcel);
    suppressClick.current = true;
    drag.current = undefined;
    setDragging(false);
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
  }

  return <div className="volume-view">
    <div className="map-title"><h3>Vue 3D • volume et empilage</h3><span>Dimensions en cm</span></div>
    <div className="view-controls">
      <span id={`${uid}-help`}>Glissez pour tourner · flèches au clavier · Échap pour réinitialiser</span>
      <button className="text-button" onClick={() => { setAzimuth(35); setElevation(28); setLayer("all"); }}><RotateCcw size={14} /> Vue initiale</button>
    </div>
    <svg className={dragging ? "volume-scene dragging" : "volume-scene"} tabIndex={0}
      data-azimuth={azimuth} data-elevation={elevation}
      viewBox={`${minX} ${minY} ${viewWidth} ${viewHeight}`} role="img"
      aria-describedby={`${uid}-help`}
      onPointerDown={event => {
        if (!event.isPrimary || event.button !== 0 || drag.current) return;
        suppressClick.current = false;
        drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY,
          yaw: azimuth, pitch: elevation, moved: false,
          parcel: event.target instanceof Element
            ? event.target.closest(".cargo-face")?.getAttribute("data-parcel") ?? undefined : undefined };
        // Capture mouse as well as touch: release outside the SVG must end the gesture.
        event.currentTarget.setPointerCapture(event.pointerId);
        event.currentTarget.focus({ preventScroll: true });
      }}
      onPointerMove={move} onPointerUp={finish} onPointerCancel={finish}
      onLostPointerCapture={event => { if (drag.current?.id === event.pointerId) { drag.current = undefined; setDragging(false); } }}
      onKeyDown={event => {
        if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Escape"].includes(event.key)) return;
        event.preventDefault();
        if (event.key === "Escape") { setAzimuth(35); setElevation(28); setLayer("all"); }
        else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
          setAzimuth(value => Math.max(10, Math.min(80, value + (event.key === "ArrowRight" ? 5 : -5))));
        } else setElevation(value => Math.max(10, Math.min(65, value + (event.key === "ArrowUp" ? 5 : -5))));
      }}
      onClickCapture={event => {
        if (suppressClick.current) { event.stopPropagation(); suppressClick.current = false; }
      }}
      aria-label={`Chargement 3D : ${placements.length} colis. Chaque colis possède une position en longueur, largeur et hauteur. Les détails sont accessibles dans la séquence.`}>
      <defs>{silhouettes.map(({ box }) => <mask key={box.id} id={`${uid}-mask-${box.id}`}
        maskUnits="userSpaceOnUse" x={minX} y={minY} width={viewWidth} height={viewHeight}>
        <rect x={minX} y={minY} width={viewWidth} height={viewHeight} fill="white" />
        {/* With nonintersecting boxes and a positive-octant camera, a separating
            axis fixes depth order. Masks avoid centroid-sorting artefacts. */}
        {silhouettes.filter(other => other.box.id !== box.id
          && before(box, other.box) && !before(other.box, box)).map(other =>
          <polygon key={other.box.id} points={other.points} fill="black" />)}
      </mask>)}</defs>
      <polygon points={poly(corners.slice(0, 4))} fill="#e5eade" stroke="#a9b79e" strokeWidth="1" />
      {returnBay && <g aria-label="Zone vide réservée aux retours">
        <title>Compartiment retours : vide au départ, à conserver libre pendant les livraisons.</title>
        <polygon points={poly([[returnBay.x, returnBay.y, 0],
          [length, returnBay.y, 0], [length, width, 0], [returnBay.x, width, 0]])}
          fill="#ead4b0" stroke="#9d6d29" strokeWidth="1" strokeDasharray="3 2" />
        <text x={project([length / 2, returnBay.y + returnBay.width / 2, 0])[0]}
          y={project([length / 2, returnBay.y + returnBay.width / 2, 0])[1]}
          textAnchor="middle" fill="#79501d" fontSize="7">RÉSERVE RETOURS</text>
      </g>}
      {outline.map(([a, b]) => <line key={`back-${a}-${b}`}
        x1={projected[a][0]} y1={projected[a][1]} x2={projected[b][0]} y2={projected[b][1]}
        stroke="#9eaf95" strokeWidth=".7" strokeDasharray="3 3" opacity=".8" />)}
      {Array.from({ length: Math.floor(length / 40) }, (_, i) => {
        const x = (i + 1) * 40;
        const a = project([x, 0, 0]), b = project([x, width, 0]);
        return <line key={`grid-${x}`} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke="#cad3c2" strokeWidth=".5" />;
      })}
      {faces.map(face => {
        const palette = loadedIds.has(face.box.id) ? ["#789a7d", "#52795a", "#b2cfae"]
          : colors[colorIndex.get(face.box.id) ?? 0];
        const center: Point3 = [face.box.x + face.box.length / 2,
          face.box.y + face.box.width / 2, face.box.z + face.box.height];
        const label = project(center);
        return <g key={face.key} className="cargo-face" data-parcel={face.box.id} data-z={face.box.z}
          mask={`url(#${uid}-mask-${face.box.id})`}
          onClick={() => onSelect(face.box.id)}>
          <title>{face.box.id} — P{face.box.priority}, z={face.box.z} cm, {face.box.tilted ? "basculé, rien au-dessus" : face.box.fragile ? "fragile, rien au-dessus" : `charge au-dessus ${face.box.supported_load_kg} kg`}</title>
          <polygon points={poly(face.points)} fill={palette[face.shade]}
            stroke={face.box.id === selected ? "#d77627" : "#f7faf1"}
            strokeWidth={face.box.id === selected ? 1.8 : .7} strokeLinejoin="round" />
          {face.shade === 2 && <text x={label[0]} y={label[1]} textAnchor="middle"
            dominantBaseline="middle" fontSize="7" fill="#263d2c" pointerEvents="none">
            {face.box.id.match(/(?:^|-)(\d{3})(?:-[a-f0-9]{8})?$/)?.[1] ?? face.box.id}{loadedIds.has(face.box.id) ? " ✓" : ""}{face.box.fragile ? " ◇" : ""}
          </text>}
        </g>;
      })}
      <text x={projected[3][0]} y={projected[3][1] + 16} textAnchor="start" fill="#6d7f63" fontSize="7">CABINE • x = 0</text>
      <text x={projected[2][0]} y={projected[2][1] + 16} textAnchor="middle" fill="#6d7f63" fontSize="7">PORTES • {length} cm</text>
      <text x={projected[7][0] - 5} y={projected[7][1] - 7} textAnchor="middle" fill="#6d7f63" fontSize="7">HAUTEUR {height} cm</text>
    </svg>
    <div className="level-control"><label htmlFor={`${uid}-level`}>Niveau affiché</label>
      <select id={`${uid}-level`} value={layer} onChange={e => setLayer(e.target.value)}>
        <option value="all">Tous les niveaux</option>
        {levels.map(z => <option key={z} value={z}>{z === 0 ? "Au sol" : `Base à ${z} cm`}</option>)}
      </select>
    </div>
    <p className="field-note">Souris ou doigt sur le camion ; faites défiler la page en dehors de la vue. ◇ Fragile : rien au-dessus.</p>
  </div>;
}
