// Colours and names shared by all screens (same palette as the website).
export const C = {
  navy: "#1E3A5F",
  navySoft: "#E8EEF5",
  teal: "#0F766E",
  tealSoft: "#E3F2EF",
  amber: "#B45309",
  amberSoft: "#FDF0DC",
  red: "#B91C1C",
  redSoft: "#FDE8E8",
  green: "#166534",
  greenSoft: "#DCFCE7",
  ink: "#1F2937",
  muted: "#6B7280",
  line: "#E2E8F0",
  bg: "#F5F7FA",
  card: "#FFFFFF",
};

export const NAMES = {
  diabetic_retinopathy: "Diabetic retinopathy",
  amd: "AMD",
  glaucoma: "Glaucoma",
  hypertensive_retinopathy: "Hypertensive retinopathy",
  normal: "Normal",
  other_disease: "Other condition",
  uncertain: "Uncertain",
};

export const CLASS_ORDER = ["diabetic_retinopathy", "amd", "glaucoma", "hypertensive_retinopathy", "normal", "other_disease"];

// risk.level from the backend: low | medium | high
export const RISK = {
  low: { fg: C.green, bg: C.greenSoft },
  medium: { fg: C.amber, bg: C.amberSoft },
  high: { fg: C.red, bg: C.redSoft },
};

export const pct = (v, d = 1) => `${(100 * (Number(v) || 0)).toFixed(d)}%`;

export function when(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) +
    " · " + d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
}
