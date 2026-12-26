const latinDigits = (value: string) =>
  value.replace(/[۰-۹٠-٩]/g, (n) => String(n.charCodeAt(0) & 15));

export const JALALI_MONTHS = [
  "فروردین",
  "اردیبهشت",
  "خرداد",
  "تیر",
  "مرداد",
  "شهریور",
  "مهر",
  "آبان",
  "آذر",
  "دی",
  "بهمن",
  "اسفند",
] as const;

export const WEEKDAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"] as const;

export type JalaliDate = [year: number, month: number, day: number];

const OFFSETS = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];

/** Convert a local Gregorian date to the same Jalali calendar used by the desktop app. */
export function toJalali(date: Date): JalaliDate {
  const gy = date.getFullYear();
  const gm = date.getMonth() + 1;
  const gd = date.getDate();
  const gy2 = gm > 2 ? gy + 1 : gy;
  let days =
    355666 +
    365 * gy +
    Math.floor((gy2 + 3) / 4) -
    Math.floor((gy2 + 99) / 100) +
    Math.floor((gy2 + 399) / 400) +
    gd +
    OFFSETS[gm - 1];
  let jy = -1595 + 33 * Math.floor(days / 12053);
  days %= 12053;
  jy += 4 * Math.floor(days / 1461);
  days %= 1461;
  if (days > 365) {
    jy += Math.floor((days - 1) / 365);
    days = (days - 1) % 365;
  }
  if (days < 186) return [jy, 1 + Math.floor(days / 31), 1 + (days % 31)];
  return [jy, 7 + Math.floor((days - 186) / 30), 1 + ((days - 186) % 30)];
}

export function monthLength(jy: number, jm: number): number {
  if (jm <= 6) return 31;
  if (jm <= 11) return 30;
  return [1, 5, 9, 13, 17, 22, 26, 30].includes(jy % 33) ? 30 : 29;
}

function jalaliDayNumber(jy: number, jm: number, jd: number): number {
  const doy = jm <= 6 ? (jm - 1) * 31 + (jd - 1) : 186 + (jm - 7) * 30 + (jd - 1);
  const q33 = Math.floor((jy + 1595) / 33);
  const rem = (jy + 1595) % 33;
  const q4 = Math.floor(rem / 4);
  const add = rem % 4;
  const within = add === 0 ? doy : 365 * add + 1 + doy;
  return 12053 * q33 + 1461 * q4 + within;
}

/** Convert a Jalali date to a local Gregorian Date at midnight. */
export function jalaliToGregorian(jy: number, jm: number, jd: number): Date {
  const anchor = new Date(2025, 2, 21);
  const delta = jalaliDayNumber(jy, jm, jd) - jalaliDayNumber(1404, 1, 1);
  anchor.setDate(anchor.getDate() + delta);
  return anchor;
}

export function shiftMonth(jy: number, jm: number, amount: number): [number, number] {
  const index = jy * 12 + jm - 1 + amount;
  return [Math.floor(index / 12), (index % 12) + 1];
}

export function formatJalali(date: Date, persianDigits = false): string {
  const [jy, jm, jd] = toJalali(date);
  const value = `${String(jy).padStart(4, "0")}/${String(jm).padStart(2, "0")}/${String(jd).padStart(2, "0")}`;
  return persianDigits ? value.replace(/[0-9]/g, (n) => "۰۱۲۳۴۵۶۷۸۹"[Number(n)]) : value;
}

/** Parse 1405/09/03, including Persian digits and - or . separators. */
export function parseJalaliDate(text: string): Date {
  const cleaned = latinDigits(String(text || "").trim()).replace(/[-.]/g, "/").replace(/\s/g, "");
  const parts = cleaned.split("/").filter(Boolean);
  if (parts.length !== 3) throw Error("تاریخ را کامل وارد کنید؛ مثلاً ۱۴۰۵/۰۹/۰۱");
  if (!parts.every((part) => /^\d+$/.test(part))) throw Error("تاریخ باید فقط عدد باشد؛ مثلاً ۱۴۰۵/۰۹/۰۱");
  const [jy, jm, jd] = parts.map(Number);
  if (jy < 1200 || jy > 1600 || jm < 1 || jm > 12 || jd < 1 || jd > monthLength(jy, jm)) {
    throw Error("تاریخ شمسی معتبر نیست");
  }
  return jalaliToGregorian(jy, jm, jd);
}

export function jalaliFirstWeekday(jy: number, jm: number): number {
  return (jalaliToGregorian(jy, jm, 1).getDay() + 1) % 7;
}

export function startOfJalaliMonth(date: Date): Date {
  const [jy, jm] = toJalali(date);
  return jalaliToGregorian(jy, jm, 1);
}

export function jalaliMonthKey(date: Date): string {
  const [jy, jm] = toJalali(date);
  return `${jy}-${jm}`;
}
