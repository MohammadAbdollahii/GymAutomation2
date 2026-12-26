import type { Department } from "./password";

export type Page = "dashboard" | "reception" | "members" | "plans" | "finance" | "visits" | "reports" | "settings";
export type Tab = "club" | "guests" | "security" | "backup";
export type VisitKind = "in" | "out" | "denied";

export type Plan = {
  id: number;
  name: string;
  days: number;
  sessions: number;
  price: number;
  active: boolean;
};

export type Member = {
  id: number;
  name: string;
  phone: string;
  cardId: string;
  plan: number;
  active: boolean;
  expires: number;
  sessionsLeft: number;
  debt: number;
  isGuest: boolean;
  photo?: string;
};

/** One row in the visit ledger. Unlike the old preview, this also keeps denied attempts. */
export type Visit = {
  id: number;
  member: number | null;
  name: string;
  kind: VisitKind;
  at: number;
  cardId?: string;
  guest?: boolean;
};

export type Payment = {
  id: number;
  member: number | null;
  plan: string;
  amount: number;
  discount: number;
  time: number;
};

export type Entry = {
  id: number;
  label: string;
  amount: number;
  time: number;
};

export type Adjustment = {
  id: number;
  member: number;
  field: "sessions" | "days" | "debt";
  oldValue: number;
  newValue: number;
  time: number;
};

export type Branch = {
  allowGuests: boolean;
  fee: number;
  guestHours: number;
  resetSeconds: number;
  debtLimit: number;
  autoBackup: boolean;
  lastBackup: number | null;
  lastReset: number | null;
  members: Member[];
  plans: Plan[];
  visits: Visit[];
  entries: Entry[];
  payments: Payment[];
  adjustments: Adjustment[];
};

export type Club = {
  manager: string;
  managerPhoto?: string;
  name: string;
  phone: string;
  address: string;
  logo?: string;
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

export const DAY = 86_400_000;
export const HOUR = 3_600_000;
export const fa = (amount: number | string) =>
  typeof amount === "number"
    ? amount.toLocaleString("fa-IR")
    : amount.replace(/[0-9]/g, (n) => "۰۱۲۳۴۵۶۷۸۹"[Number(n)]);
export const money = (amount: number) => `${fa(amount)} تومان`;
export const startOfDay = (timestamp = Date.now()) => {
  const date = new Date(timestamp);
  date.setHours(0, 0, 0, 0);
  return date.getTime();
};
export const localDate = (timestamp: number) =>
  new Date(timestamp).toLocaleDateString("fa-IR-u-ca-persian", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
export const localTime = (timestamp: number) =>
  new Date(timestamp).toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit", hour12: false });
export const localDateTime = (timestamp: number) => `${localDate(timestamp)} ${localTime(timestamp)}`;
export const isToday = (time: number) => startOfDay(time) === startOfDay();
export const digits = (value: string) =>
  value.replace(/[۰-۹٠-٩]/g, (n) => String(n.charCodeAt(0) & 15));
export const normalizeCardId = (value: string) => digits(value.trim()).toLowerCase();

export const clubKey = "padra-demo:club:v1";

const asRecord = (value: unknown): Record<string, any> => {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw Error("Invalid club file");
  return value as Record<string, any>;
};
const asArray = (value: unknown): any[] => {
  if (!Array.isArray(value)) throw Error("Invalid club file");
  return value;
};
const text = (value: unknown, fallback = "", max = 500): string => {
  if (value === undefined || value === null) return fallback;
  if (typeof value !== "string" || value.length > max) throw Error("Invalid club file");
  return value;
};
const textNumber = (value: unknown, fallback = "", max = 100): string =>
  typeof value === "number" && Number.isSafeInteger(value) ? String(value) : text(value, fallback, max);
const number = (value: unknown, fallback = 0): number => {
  if (value === undefined || value === null || value === "") return fallback;
  const candidate = typeof value === "string" && /^-?\d+$/.test(value) ? Number(value) : value;
  if (typeof candidate !== "number" || !Number.isSafeInteger(candidate) || candidate < 0) throw Error("Invalid club file");
  return candidate;
};
const signedNumber = (value: unknown): number => {
  const candidate = typeof value === "string" && /^-?\d+$/.test(value) ? Number(value) : value;
  if (typeof candidate !== "number" || !Number.isSafeInteger(candidate)) throw Error("Invalid club file");
  return candidate;
};
const boolean = (value: unknown, fallback: boolean): boolean => {
  if (value === undefined || value === null || value === "") return fallback;
  if (typeof value === "boolean") return value;
  if (value === 0 || value === 1) return value === 1;
  if (typeof value === "string") {
    const normalized = value.trim().toLowerCase();
    if (normalized === "1" || normalized === "true") return true;
    if (normalized === "0" || normalized === "false") return false;
  }
  throw Error("Invalid club file");
};
const timestamp = (value: unknown, fallback: number): number => {
  if (value === undefined || value === null || value === "") return fallback;
  if (typeof value === "number" && Number.isSafeInteger(value) && value >= 0) return value;
  if (typeof value === "string") {
    if (/^\d+$/.test(value)) {
      const parsed = Number(value);
      if (Number.isSafeInteger(parsed) && parsed >= 0) return parsed;
    }
    const parsed = Date.parse(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  throw Error("Invalid club file");
};
const nullableTimestamp = (value: unknown, fallback: number): number | null =>
  value === undefined || value === null || value === "" ? null : timestamp(value, fallback);
const nextId = (rows: { id: number }[]) => rows.reduce((max, row) => Math.max(max, row.id), 0) + 1;

function normalizeBranch(value: unknown, now: number): Branch {
  const raw = asRecord(value);
  const rawPlans = asArray(raw.plans);
  if (!rawPlans.length) throw Error("Invalid club file");
  const plans: Plan[] = rawPlans.map((item, index) => {
    const plan = asRecord(item);
    return {
      id: number(plan.id, index + 1),
      name: text(plan.name),
      days: number(plan.days, 30),
      sessions: number(plan.sessions, 16),
      price: number(plan.price, 0),
      active: boolean(plan.active, true),
    };
  });
  const planIds = new Set(plans.map((plan) => plan.id));
  if (planIds.size !== plans.length) throw Error("Invalid club file");
  const members: Member[] = [];
  const cards = new Set<string>();
  const rawMembers = asArray(raw.members);
  const reservedCards = new Set<string>();
  for (const item of rawMembers) {
    const member = asRecord(item);
    const isGuest = boolean(member.isGuest ?? member.is_guest, false);
    const card = textNumber(member.cardId ?? member.card_id, "", 100);
    if (!isGuest && card) reservedCards.add(normalizeCardId(card));
  }
  for (const [index, item] of rawMembers.entries()) {
    const member = asRecord(item);
    const isGuest = boolean(member.isGuest ?? member.is_guest, false);
    const id = number(member.id, index + 1);
    const rawPlan = member.plan;
    const namedPlan = typeof rawPlan === "string" && !/^-?\d+$/.test(rawPlan)
      ? plans.find((row) => row.name === rawPlan)
      : undefined;
    const numericPlan = typeof rawPlan === "string" && /^-?\d+$/.test(rawPlan) ? Number(rawPlan) : rawPlan;
    const plan = isGuest ? 0 : number(namedPlan?.id ?? (typeof numericPlan === "string" ? undefined : numericPlan), plans[0].id);
    if (!isGuest && !planIds.has(plan)) throw Error("Invalid club file");
    let cardId = textNumber(member.cardId ?? member.card_id, "", 100);
    if (!isGuest && !cardId) {
      let candidate = String(1000 + id);
      let offset = 0;
      while (cards.has(normalizeCardId(candidate)) || reservedCards.has(normalizeCardId(candidate))) {
        candidate = String(1000 + id + ++offset);
      }
      cardId = candidate;
    }
    const cardKey = normalizeCardId(cardId);
    if (!isGuest && cards.has(cardKey)) throw Error("Duplicate member card");
    if (!isGuest) cards.add(cardKey);
    const planRow = plans.find((row) => row.id === plan);
    members.push({
      id,
      name: text(member.name),
      phone: textNumber(member.phone, "", 100),
      cardId: isGuest ? "" : cardId,
      plan,
      active: boolean(member.active, true),
      expires: timestamp(member.expires, startOfDay(now) + (planRow?.days ?? 30) * DAY),
      sessionsLeft: number(member.sessionsLeft ?? member.sessions_left, planRow?.sessions ?? 16),
      debt: number(member.debt, 0),
      isGuest,
      ...(member.photo ? { photo: text(member.photo, "", 2_000_000) } : {}),
    });
  }
  if (new Set(members.map((member) => member.id)).size !== members.length) throw Error("Invalid club file");

  const visits: Visit[] = [];
  const ensureGuest = (name: string): Member => {
    const existing = members.find((member) => member.isGuest && member.name === name);
    if (existing) return existing;
    const guest: Member = {
      id: nextId(members),
      name: name || "مهمان",
      phone: "",
      cardId: "",
      plan: 0,
      active: true,
      expires: now,
      sessionsLeft: 0,
      debt: 0,
      isGuest: true,
    };
    members.push(guest);
    return guest;
  };
  const addVisit = (visit: Omit<Visit, "id"> & { id?: number }) => {
    visits.push({ ...visit, id: visit.id ?? nextId(visits) });
  };
  for (const item of asArray(raw.visits ?? [])) {
    const visit = asRecord(item);
    const kind = visit.kind as VisitKind | undefined;
    if (kind && ["in", "out", "denied"].includes(kind)) {
      const rawMember = visit.member !== undefined ? visit.member : visit.member_id ?? null;
      let memberId = rawMember === null ? null : number(rawMember, -1);
      let guest = boolean(visit.guest ?? visit.is_guest, false);
      if (memberId === -1) throw Error("Invalid club file");
      if (memberId === null && kind !== "denied" && !guest) {
        const guestRow = ensureGuest(text(visit.name, "مهمان"));
        memberId = guestRow.id;
        guest = true;
      }
      const member = members.find((row) => row.id === memberId);
      addVisit({
        id: visit.id === undefined ? undefined : number(visit.id),
        member: memberId,
        name: text(visit.name, member?.name ?? "مهمان"),
        kind,
        at: timestamp(visit.at, now),
        cardId: textNumber(visit.cardId ?? visit.card_id, member?.cardId ?? "", 100) || undefined,
        guest: guest || member?.isGuest || false,
      });
      continue;
    }
    // Backwards compatibility with the original preview's enter/exit visits.
    const rawMember = visit.member !== undefined ? visit.member : visit.member_id ?? null;
    const memberId = rawMember === null ? null : number(rawMember);
    const member = members.find((row) => row.id === memberId);
    let actualMemberId = memberId;
    let isGuest = member?.isGuest ?? memberId === null;
    if (memberId === null) {
      actualMemberId = ensureGuest(text(visit.name, "مهمان")).id;
      isGuest = true;
    }
    const enter = timestamp(visit.enter, now);
    addVisit({
      member: actualMemberId,
      name: text(visit.name, member?.name ?? "مهمان"),
      kind: "in",
      at: enter,
      cardId: member?.cardId || undefined,
      guest: isGuest,
    });
    if (visit.exit !== null && visit.exit !== undefined) {
      addVisit({
        member: actualMemberId,
        name: text(visit.name, member?.name ?? "مهمان"),
        kind: "out",
        at: timestamp(visit.exit, enter),
        cardId: member?.cardId || undefined,
        guest: isGuest,
      });
    }
  }
  // Also accept an events array in newer backup files.
  for (const item of asArray(raw.visits?.length ? [] : raw.events ?? [])) {
    const visit = asRecord(item);
    const kind = visit.kind as VisitKind;
    if (!["in", "out", "denied"].includes(kind)) throw Error("Invalid club file");
    const rawMember = visit.member !== undefined ? visit.member : visit.member_id ?? null;
    let memberId = rawMember === null ? null : number(rawMember);
    let guest = boolean(visit.guest ?? visit.is_guest, false);
    if (memberId === null && kind !== "denied" && !guest) {
      const guestRow = ensureGuest(text(visit.name, "مهمان"));
      memberId = guestRow.id;
      guest = true;
    }
    const member = members.find((row) => row.id === memberId);
    addVisit({
      member: memberId,
      name: text(visit.name, member?.name ?? "مهمان"),
      kind,
      at: timestamp(visit.at, now),
      cardId: textNumber(visit.cardId ?? visit.card_id, member?.cardId ?? "", 100) || undefined,
      guest: guest || member?.isGuest || false,
    });
  }
  const entries: Entry[] = asArray(raw.entries ?? []).map((item, index) => {
    const entry = asRecord(item);
    return {
      id: number(entry.id, index + 1),
      label: text(entry.label),
      amount: signedNumber(entry.amount),
      time: timestamp(entry.time, now),
    };
  });
  const payments: Payment[] = asArray(raw.payments ?? []).map((item, index) => {
    const payment = asRecord(item);
    const rawMember = payment.member !== undefined ? payment.member : payment.member_id ?? null;
    return {
      id: number(payment.id, index + 1),
      member: rawMember === null ? null : number(rawMember),
      plan: text(payment.plan, "پرداخت بدهی", 150),
      amount: number(payment.amount, 0),
      discount: number(payment.discount, 0),
      time: timestamp(payment.time ?? payment.at, now),
    };
  });
  const adjustments: Adjustment[] = asArray(raw.adjustments ?? []).map((item, index) => {
    const adjustment = asRecord(item);
    if (!["sessions", "days", "debt"].includes(adjustment.field)) throw Error("Invalid club file");
    return {
      id: number(adjustment.id, index + 1),
      member: number(adjustment.member ?? adjustment.member_id),
      field: adjustment.field,
      oldValue: signedNumber(adjustment.oldValue ?? adjustment.old),
      newValue: signedNumber(adjustment.newValue ?? adjustment.new),
      time: timestamp(adjustment.time ?? adjustment.at, now),
    };
  });
  return {
    allowGuests: boolean(raw.allowGuests ?? raw.allow_guests, true),
    fee: number(raw.fee ?? raw.guest_price, 0),
    guestHours: number(raw.guestHours ?? raw.guest_hours, 2),
    resetSeconds: number(raw.resetSeconds ?? raw.reset_seconds, 5),
    debtLimit: number(raw.debtLimit ?? raw.debt_limit, 2_000_000),
    autoBackup: boolean(raw.autoBackup ?? raw.auto_backup, true),
    lastBackup: nullableTimestamp(raw.lastBackup ?? raw.last_backup, now),
    lastReset: nullableTimestamp(raw.lastReset ?? raw.last_reset, now),
    members,
    plans,
    visits,
    entries,
    payments,
    adjustments,
  };
}

export function readBackup(content: string): Club {
  const data = asRecord(JSON.parse(content));
  const now = Date.now();
  const club: Club = {
    manager: text(data.manager),
    name: text(data.name),
    phone: textNumber(data.phone, "", 100),
    address: text(data.address, "", 500),
    men: normalizeBranch(data.men, now),
    women: normalizeBranch(data.women, now),
  };
  if (data.logo) club.logo = text(data.logo, "", 2_000_000);
  if (data.managerPhoto) club.managerPhoto = text(data.managerPhoto, "", 2_000_000);
  return club;
}

function demoBranch(names: string[], cardPrefix: string): Branch {
  const now = Date.now();
  const today = startOfDay(now);
  const plans: Plan[] = [
    { id: 1, name: "ماهانه ۱۶ جلسه", days: 30, sessions: 16, price: 1_500_000, active: true },
    { id: 2, name: "ماهانه ۲۸ جلسه", days: 30, sessions: 28, price: 2_400_000, active: true },
    { id: 3, name: "سه ماهه", days: 90, sessions: 48, price: 3_900_000, active: true },
  ];
  const members: Member[] = names.map((name, index) => ({
    id: index + 1,
    name,
    phone: `0912000000${index + 1}`,
    cardId: `${cardPrefix}${1000 + index}`,
    plan: (index % 3) + 1,
    active: index !== 4,
    expires: today + (index === 2 ? -2 : 18 + index * 12) * DAY,
    sessionsLeft: index === 3 ? 0 : 16 - index * 2,
    debt: index === 1 ? 350_000 : index === 2 ? 500_000 : 0,
    isGuest: false,
  }));
  const visits: Visit[] = [];
  let visitId = 1;
  const addVisit = (member: number | null, name: string, kind: VisitKind, at: number, guest = false) => {
    visits.push({ id: visitId++, member, name, kind, at, guest, cardId: member ? members.find((m) => m.id === member)?.cardId : undefined });
  };
  names.forEach((name, index) => {
    const member = members[index];
    for (let daysAgo = 24; daysAgo >= 1; daysAgo -= 3) {
      if ((daysAgo + index) % 4 === 0) continue;
      const enter = today - daysAgo * DAY + (8 + index) * HOUR;
      addVisit(member.id, name, "in", enter);
      addVisit(member.id, name, "out", enter + (65 + index * 10) * 60_000);
    }
  });
  addVisit(1, names[0], "in", now - 35 * 60_000);
  addVisit(2, names[1], "in", now - 2 * HOUR);
  addVisit(2, names[1], "out", now - HOUR);
  addVisit(3, names[2], "denied", now - 20 * 60_000);
  const guest: Member = {
    id: nextId(members),
    name: "مهمان آزمایشی",
    phone: "",
    cardId: "",
    plan: 0,
    active: true,
    expires: now,
    sessionsLeft: 0,
    debt: 0,
    isGuest: true,
  };
  members.push(guest);
  addVisit(guest.id, guest.name, "in", now - 15 * 60_000, true);
  const payments: Payment[] = names.slice(0, 3).map((_, index) => ({
    id: index + 1,
    member: index + 1,
    plan: plans[index].name,
    amount: index === 1 ? 1_000_000 : plans[index].price,
    discount: index === 1 ? 500_000 : 0,
    time: now - (index + 1) * 2 * DAY,
  }));
  payments.push({ id: 4, member: guest.id, plan: "ورود مهمان", amount: 180_000, discount: 0, time: now - 15 * 60_000 });
  return {
    allowGuests: true,
    fee: 180_000,
    guestHours: 2,
    resetSeconds: 5,
    debtLimit: 2_000_000,
    autoBackup: true,
    lastBackup: null,
    lastReset: null,
    members,
    plans,
    visits: visits.sort((a, b) => a.at - b.at),
    entries: [
      { id: 1, label: "خرید لوازم باشگاه", amount: -500_000, time: now - DAY },
      { id: 2, label: "فروش لوازم جانبی", amount: 250_000, time: now - 2 * DAY },
    ],
    payments,
    adjustments: [{ id: 1, member: 2, field: "debt", oldValue: 500_000, newValue: 350_000, time: now - HOUR }],
  };
}

export function loadClub(): Club {
  try {
    const stored = localStorage.getItem(clubKey);
    if (stored) {
      const migrated = readBackup(stored);
      // Persist the normalized shape immediately, including the original preview's
      // enter/exit visits and missing card/session/finance fields.
      try {
        if (stored !== JSON.stringify(migrated)) localStorage.setItem(clubKey, JSON.stringify(migrated));
      } catch {
        // The in-memory migration still works when storage is read-only.
      }
      return migrated;
    }
  } catch {
    /* The sample data is also usable without persistent storage. */
  }
  return {
    name: "باشگاه پادرا",
    manager: "امیر رضایی",
    phone: "02100000000",
    address: "تهران، سعادت‌آباد",
    men: demoBranch(["مهدی شریفی", "علی محمدی", "فرهاد حیدری", "سامان کریمی", "آرش نوری"], "1"),
    women: demoBranch(["الهام احمدی", "سارا حقیقی", "نیکا حیدری", "مینا نوری", "مهسا یوسفی"], "2"),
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

export function downloadCsv(name: string, header: string[], rows: (string | number)[][]) {
  const escape = (value: string | number) => {
    const row = String(value).replace(/^[=+@-]/, "'$&").replace(/"/g, '""');
    return `"${row}"`;
  };
  const csv = [header, ...rows].map((row) => row.map(escape).join(",")).join("\n");
  downloadFile(name, "\uFEFF" + csv, "text/csv;charset=utf-8");
}
