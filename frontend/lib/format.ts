// Formatting only. The engine computes every number; these just print them.
const nf0 = new Intl.NumberFormat("en-NG", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("en-NG", { maximumFractionDigits: 1 });

export const naira = (n: number) =>
  new Intl.NumberFormat("en-NG", {
    style: "currency",
    currency: "NGN",
    maximumFractionDigits: 0,
  }).format(n);

export const nairaCompact = (n: number) => {
  const a = Math.abs(n);
  if (a >= 1_000_000) return `₦${(n / 1_000_000).toFixed(1)}M`;
  if (a >= 1_000) return `₦${Math.round(n / 1_000)}k`;
  return `₦${nf0.format(n)}`;
};

export const litres = (n: number) => `${nf0.format(n)} L`;
export const litres1 = (n: number) => `${nf1.format(n)} L`;
export const lph = (n: number) => `${n.toFixed(2)} L/h`;
export const pct = (n: number) => `${nf0.format(n)}%`;
export const kw = (n: number) => `${nf1.format(n)} kW`;
export const months = (n: number) => `${n.toFixed(1)} mo`;

export const co2 = (kg: number) =>
  kg < 1000 ? `${nf0.format(kg)} kg CO₂` : `${(kg / 1000).toFixed(1)} t CO₂`;

export const shortDate = (iso: string) =>
  new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short" });

export const longDate = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
