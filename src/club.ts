import type { Department } from "./password";

export type Page = "dashboard" | "reception" | "members" | "plans" | "finance" | "visits" | "reports" | "settings";
export type Tab = "club" | "guests" | "security" | "backup";
export type Plan = { id: number; name: string; days: number; price: number };
export type Member = { id: number; name: string; phone: string; plan: number; active: boolean };
export type Visit = { member: number | null; name: string; enter: number; exit: number | null };
export type Entry = { label: string; amount: number; time: number };
export type Branch = {
  allowGuests: boolean;
  fee: number;
  members: Member[];
  plans: Plan[];
  visits: Visit[];
  entries: Entry[];
};
export type Club = {
  manager: string;
  name: string;
  phone: string;
  address: string;
  men: Branch;
  women: Branch;
};

export interface Workspace {
  club: Club;
  branch: Branch;
  department: Department;
  updateClub: (patch: Partial<Club>, message?: string) => void;
  updateBranch: (patch: Partial<Branch>, message?: string) => void;
  navigate: (page: Page, tab?: Tab) => void;
  notify: (message: string) => void;
}

export const fa = (amount: number) => amount.toLocaleString("fa-IR");
export const localDate = (timestamp: number) => new Date(timestamp).toLocaleDateString("fa-IR");
export const localTime = (timestamp: number) =>
  new Date(timestamp).toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit", hour12: false });
export const isToday = (time: number) => localDate(time) === localDate(Date.now());
export const digits = (value: string) => value.replace(/[۰-۹٠-٩]/g, (n) => String(n.charCodeAt(0) & 15));
export const clubKey = "padra-demo:club:v1";

function demoBranch(names: string[]): Branch {
  const now = Date.now();
  const hour = 3600_000;
  return {
    allowGuests: true,
    fee: 180000,
    plans: [
      { id: 1, name: "ماهانه", days: 30, price: 1500000 },
      { id: 2, name: "سه ماهه", days: 90, price: 3900000 },
      { id: 3, name: "شش ماهه", days: 180, price: 7200000 },
    ],
    members: names.map((name, i) => ({
      id: i + 1,
      name,
      phone: `0912000000${i + 1}`,
      plan: (i % 3) + 1,
      active: true,
    })),
    visits: [
      { member: 1, name: names[0], enter: now - hour / 2, exit: null },
      { member: 2, name: names[1], enter: now - 2 * hour, exit: now - hour },
      { member: 3, name: names[2], enter: now - 24 * hour, exit: now - 23 * hour },
    ],
    entries: [
      { label: `شهریه ماهانه ${names[0]}`, amount: 1500000, time: now - hour / 2 },
      { label: "خرید لوازم باشگاه", amount: -500000, time: now - 24 * hour },
      { label: `شهریه سه ماهه ${names[1]}`, amount: 3900000, time: now - 26 * hour },
    ],
  };
}

export function readBackup(content: string): Club {
  const data: Club = JSON.parse(content);
  const validNumber = (n: number) => Number.isSafeInteger(n) && n >= 0;
  const text = (s: string) => typeof s === "string" && s.length <= 500;
  const validBranch = (b: Branch) =>
    b &&
    typeof b.allowGuests === "boolean" &&
    validNumber(b.fee) &&
    Array.isArray(b.plans) &&
    b.plans.length &&
    b.plans.every((p) => validNumber(p.id) && text(p.name) && validNumber(p.days) && validNumber(p.price)) &&
    Array.isArray(b.members) &&
    b.members.every(
      (m) =>
        validNumber(m.id) &&
        text(m.name) &&
        text(m.phone) &&
        typeof m.active === "boolean" &&
        b.plans.some((p) => p.id === m.plan),
    ) &&
    Array.isArray(b.visits) &&
    b.visits.every(
      (v) =>
        (v.member === null || validNumber(v.member)) &&
        text(v.name) &&
        validNumber(v.enter) &&
        (v.exit === null || validNumber(v.exit)),
    ) &&
    Array.isArray(b.entries) &&
    b.entries.every((e) => text(e.label) && Number.isSafeInteger(e.amount) && validNumber(e.time));
  if (
    ![data.manager, data.name, data.phone, data.address].every(text) ||
    !validBranch(data.men) ||
    !validBranch(data.women)
  ) {
    throw Error("Invalid club file");
  }
  return data;
}

export function loadClub(): Club {
  try {
    const stored = localStorage.getItem(clubKey);
    if (stored) return readBackup(stored);
  } catch {
    /* The sample data is also usable without persistent storage. */
  }
  return {
    name: "باشگاه پادرا",
    manager: "امیر رضایی",
    phone: "02100000000",
    address: "تهران، سعادت‌آباد",
    men: demoBranch(["مهدی شریفی", "علی محمدی", "فرهاد حیدری", "سامان کریمی", "آرش نوری"]),
    women: demoBranch(["الهام احمدی", "سارا حقیقی", "نیکا حیدری", "مینا نوری", "مهسا یوسفی"]),
  };
}

export function downloadFile(name: string, contents: string, type: string) {
  const url = URL.createObjectURL(new Blob([contents], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
