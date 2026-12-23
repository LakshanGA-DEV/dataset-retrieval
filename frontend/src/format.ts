export const number = (value: number) => new Intl.NumberFormat("en").format(value);
export const figure = (value: unknown) =>
  typeof value === "number" ? new Intl.NumberFormat("en", { maximumSignificantDigits: 5 }).format(value) : "not known";
export const percent = (value: number | null | undefined, digits = 0) =>
  value === null || value === undefined ? "Not known" : `${(value * 100).toFixed(digits)}%`;
export const words = (value: string) => value.replace(/_/g, " ");
export const title = (value: string) => {
  const text = words(value);
  return text.charAt(0).toUpperCase() + text.slice(1);
};
export const plural = (count: number, one: string, many = `${one}s`) => `${number(count)} ${count === 1 ? one : many}`;
export const bytes = (value: number | null) => {
  if (value === null) return "Size not published";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let size = value, unit = 0;
  while (size >= 1000 && unit < units.length - 1) { size /= 1000; unit += 1; }
  return `${size >= 10 || unit === 0 ? Math.round(size) : size.toFixed(1)} ${units[unit]}`;
};
export const date = (value: string | null) =>
  value ? new Intl.DateTimeFormat("en", { day: "numeric", month: "short", year: "numeric" }).format(new Date(value)) : "Not published";
export const dateTime = (value: string) =>
  new Intl.DateTimeFormat("en", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(value));
const OPEN = new Set(["open", "attribution", "share_alike"]);
export const licenseLabel = (license: { name: string | null; category: string }) => {
  if (!license.name) return "Licence not stated";
  if (license.category === "unknown") return `Licence: ${license.name}`;
  if (license.name === "Public domain") return "Public domain";
  if (OPEN.has(license.category)) return `Open (${license.name})`;
  return license.category === "non_commercial" ? `Non-commercial (${license.name})` : `Restricted (${license.name})`;
};
export const isOpen = (category: string) => OPEN.has(category);
