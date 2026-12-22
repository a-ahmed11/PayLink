// Display-only formatting. Values are never recomputed on the client.
const money = new Intl.NumberFormat("en-EG", {
  style: "currency", currency: "EGP", currencyDisplay: "code",
  minimumFractionDigits: 2, maximumFractionDigits: 2,
});

export function formatMoney(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "–";
  return money.format(Number(value)).replace(/\u00a0/g, " ");
}

export function formatDateTime(iso: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
    timeZone: "Africa/Cairo",
  }).format(new Date(iso));
}

export function formatDay(isoDate: string): string {
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" })
    .format(new Date(isoDate + "T00:00:00Z"));
}

export function formatDate(isoDate: string): string {
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })
    .format(new Date(isoDate + "T00:00:00Z"));
}

export function splitWords(s: string): string {
  return s.replace(/([a-z])([A-Z])/g, "$1 $2");
}
