/** Brand symbol, provider marks and dataset artwork. All drawn in code or taken from the approved design. */
import {
  AudioLines, BrainCircuit, Building2, Car, CloudSun, Database, Film, GraduationCap, HeartPulse, Image as ImageIcon, Landmark,
  Leaf, LibraryBig, LineChart, Map as MapIcon, MessageSquareText, Network, Table2, Zap, type LucideIcon,
} from "lucide-react";
import type { DatasetSummary } from "../api";

export function Logo({ size = 46 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="logo-a" x1="8" y1="6" x2="40" y2="42" gradientUnits="userSpaceOnUse">
          <stop stopColor="#a5f6ff" /><stop offset=".5" stopColor="#38c9e6" /><stop offset="1" stopColor="#1b7fa8" />
        </linearGradient>
      </defs>
      <circle cx="24" cy="24.5" r="13" stroke="url(#logo-a)" strokeWidth="3.2" />
      <path d="M12.8 31.6C5.900 37 2 41.500 3.500 43c2.300 2.300 14.200-6 24.600-16.400S46.900 6.600 44.600 4.300c-1.400-1.400-6 1.500-11.600 6.300"
        stroke="#e6fbff" strokeWidth="2.200" strokeLinecap="round" />
    </svg>
  );
}

export function HomeIcon({ size = 24 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M12.800 2.300a1.300 1.300 0 0 0-1.600 0L1.700 10.200c-.8.700-.3 1.900.7 1.900h1.300v8.200c0 .8.600 1.400 1.400 1.400h4.200v-6.100c0-.6.400-1 1-1h3.400c.6 0 1 .4 1 1v6.100h4.200c.8 0 1.400-.6 1.400-1.400v-8.200h1.300c1 0 1.500-1.200.7-1.900Z" />
    </svg>
  );
}

export function Sparkle({ size = 18, className }: { size?: number; className?: string }) {
  return (
    <svg className={className} width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M12 0c1.300 7.300 4.700 10.700 12 12-7.300 1.300-10.700 4.700-12 12C10.700 16.700 7.300 13.300 0 12 7.300 10.700 10.700 7.300 12 0Z" />
    </svg>
  );
}

export function Laurel({ flip }: { flip?: boolean }) {
  const leaves = [[17, 4, -30], [11, 9, -8], [7, 16, 8], [5.5, 24, 20], [7, 32, 38], [11, 39, 55]] as const;
  return (
    <svg width="24" height="48" viewBox="0 0 24 48" aria-hidden="true" style={flip ? { transform: "scaleX(-1)" } : undefined}>
      <path d="M19 3C6 12 4 32 19 45" fill="none" stroke="#7e9be8" strokeWidth="1.300" />
      {leaves.map(([x, y, turn]) => (
        <g key={y} transform={`translate(${x} ${y}) rotate(${turn})`} fill="#8fb0ff">
          <ellipse cx="-1.800" cy="1" rx="1.900" ry="4" transform="rotate(-38)" />
          <ellipse cx="4" cy="2" rx="1.700" ry="3.600" transform="rotate(38)" />
        </g>
      ))}
    </svg>
  );
}

/** Recognisable marks for the sources. Text and generic symbols are used where no simple icon exists. */
export function ProviderMark({ id, size = 34 }: { id: string; size?: number }) {
  switch (id) {
    case "kaggle":
      return <span className="mark mark--kaggle" style={{ fontSize: size * 1.12 }} aria-hidden="true">k</span>;
    case "uci":
      return <span className="mark mark--uci" style={{ fontSize: size * 0.56 }} aria-hidden="true">UCI</span>;
    case "openml":
      return <span className="mark mark--openml" style={{ fontSize: size * 0.4 }} aria-hidden="true">Open<br />ML</span>;
    case "zenodo":
      return <span className="mark mark--zenodo" style={{ fontSize: size * 0.4 }} aria-hidden="true">zenodo</span>;
    case "huggingface":
      return <span className="mark mark--hf" style={{ fontSize: size * 0.62 }} aria-hidden="true">HF</span>;
    case "worldbank":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" fill="none" stroke="#5fdcff" strokeWidth="1.600" aria-hidden="true">
          <circle cx="16" cy="16" r="13" fill="#0b4a86" /><ellipse cx="16" cy="16" rx="5.500" ry="13" />
          <path d="M3 16h26M5 9.500h22M5 22.500h22M16 3v26" />
        </svg>
      );
    case "datagov":
      return (
        <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
          <clipPath id="flag"><rect x="1" y="5" width="30" height="22" rx="2" /></clipPath>
          <g clipPath="url(#flag)">
            <path fill="#f4f7ff" d="M0 0h32v32H0z" />
            {[0, 1, 2, 3].map((i) => <path key={i} fill="#e8384f" d={`M0 ${5 + i * 6.300}h32v3.100H0z`} />)}
            <path fill="#2b4bb5" d="M0 4h14v12.500H0z" />
            {[0, 1, 2].flatMap((r) => [0, 1, 2].map((c) => <circle key={`${r}${c}`} cx={3.500 + c * 3.600} cy={8 + r * 3} r=".8" fill="#fff" />))}
          </g>
        </svg>
      );
    case "library":
      return <LibraryBig size={size * 0.86} color="#7ff3dc" strokeWidth={1.700} aria-hidden="true" />;
    default:
      return <Database size={size * 0.8} color="#9fb4dc" strokeWidth={1.700} aria-hidden="true" />;
  }
}

const THEMES: [RegExp, LucideIcon, string][] = [
  [/hous|real estate|property|apartment|rent\b/i, Building2, "housing"],
  [/\bcrops?\b|agri|\bplants?\b|plant (village|leaves)|\bleaf\b|\bleaves\b|\bsoil|\bfarm|wheat|barley|cereal/i, Leaf, "green"],
  [/\bheart|disease|medical|health|patient|cancer|diabet|x-?ray|clinical|covid|malaria/i, HeartPulse, "pink"],
  [/student|school|education|exam|teach/i, GraduationCap, "blue"],
  [/weather|climate|temperature|co2|rain|ocean|air quality|forest|fire/i, CloudSun, "cyan"],
  [/stock|price index|inflation|gdp|econom|credit|bank|financ/i, Landmark, "blue"],
  [/energy|electric|power|solar/i, Zap, "cyan"],
  [/driving|vehicle|\bcars?\b|traffic|flight|airport/i, Car, "blue"],
];
const BY_MODALITY: Record<string, [LucideIcon, string]> = {
  text: [MessageSquareText, "violet"], image: [ImageIcon, "pink"], audio: [AudioLines, "violet"], video: [Film, "violet"],
  time_series: [LineChart, "cyan"], geospatial: [MapIcon, "green"], graph: [Network, "cyan"], multimodal: [BrainCircuit, "pink"],
  tabular: [Table2, "blue"],
};

function seed(text: string) {
  let value = 7;
  for (let i = 0; i < text.length; i += 1) value = (value * 31 + text.charCodeAt(i)) >>> 0;
  return value;
}

/** Decorative artwork chosen from the dataset's topic. It is never presented as a picture of the data. */
export function Artwork({ dataset, index }: { dataset: Pick<DatasetSummary, "id" | "name" | "domain" | "modalities" | "tags">; index?: number }) {
  const text = `${dataset.name} ${dataset.domain ?? ""} ${dataset.tags.slice(0, 4).join(" ")}`;
  const n = seed(dataset.id + dataset.name);
  const theme = THEMES.find(([pattern]) => pattern.test(text));
  if (theme?.[2] === "housing") return <img className="art" src={`/art/housing-${((index ?? n >>> 5) % 3) + 1}.webp`} alt="" loading="lazy" />;
  const [Icon, tone] = theme ? [theme[1], theme[2]] : BY_MODALITY[dataset.modalities[0] ?? ""] ?? [Database, "blue"];
  const peaks = (base: number, spread: number, shift: number) => {
    const points = Array.from({ length: 8 }, (_, i) => `${i * 25 - 6},${base - ((n >> (i * 3 + shift)) & 15) * spread}`);
    return `M-10,110 L${points.join(" L")} L180,110Z`;
  };
  const planet = 24 + (n % 112);
  return (
    <span className={`art art--${tone}`}>
      <svg viewBox="0 0 162 108" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <circle cx={planet} cy="34" r="19" className="art__planet" /><circle cx={planet} cy="34" r="19" className="art__rim" />
        <path d={peaks(82, 1.900, 0)} className="art__far" /><path d={peaks(100, 1.500, 2)} className="art__near" />
      </svg>
      <Icon size={36} strokeWidth={1.500} aria-hidden="true" />
    </span>
  );
}
