import {
  DAY,
  HOUR,
  digits,
  normalizeCardId,
  startOfDay,
  type Adjustment,
  type Branch,
  type Member,
  type Payment,
  type Visit,
  type VisitKind,
} from "./club";
import { JALALI_MONTHS, monthLength, shiftMonth, toJalali } from "./jalali";

export type MemberStatus = "active" | "expired" | "nosessions" | "debt" | "inactive";

export function statusOf(member: Member, now = Date.now()): { key: MemberStatus; label: string; color: string } {
  if (!member.active) return { key: "inactive", label: "غیرفعال", color: "var(--muted)" };
  if (startOfDay(member.expires) < startOfDay(now)) return { key: "expired", label: "منقضی", color: "var(--text)" };
  if (member.sessionsLeft <= 0) return { key: "nosessions", label: "بدون جلسه", color: "var(--accent)" };
  if (member.debt > 0) return { key: "debt", label: "بدهکار", color: "var(--accent-strong)" };
  return { key: "active", label: "فعال", color: "var(--success)" };
}

export function daysLeft(member: Member, now = Date.now()): number {
  return Math.round((startOfDay(member.expires) - startOfDay(now)) / DAY);
}

export function enteredToday(branch: Branch, memberId: number, now = Date.now()): boolean {
  const today = startOfDay(now);
  return branch.visits.some((visit) => visit.member === memberId && visit.kind === "in" && startOfDay(visit.at) === today);
}

export function entryDenialReason(member: Member, branch: Branch, now = Date.now()): string | null {
  if (!member.active) return "کارت غیرفعال شده است";
  if (startOfDay(member.expires) < startOfDay(now)) return "عضویت منقضی شده است";
  if (member.sessionsLeft <= 0) return "جلسه‌های پلن تمام شده است";
  if (member.debt > branch.debtLimit) return "بدهی بیشتر از سقف مجاز است";
  return null;
}

export function insideMembers(branch: Branch, now = Date.now()): { member: Member; visit: Visit }[] {
  const latest = new Map<number, Visit>();
  for (const visit of branch.visits) {
    if (visit.member === null || (visit.kind !== "in" && visit.kind !== "out")) continue;
    const previous = latest.get(visit.member);
    if (!previous || visit.at > previous.at || (visit.at === previous.at && visit.id > previous.id)) latest.set(visit.member, visit);
  }
  const result: { member: Member; visit: Visit }[] = [];
  for (const [memberId, visit] of latest) {
    if (visit.kind !== "in") continue;
    const member = branch.members.find((row) => row.id === memberId);
    if (!member) continue;
    if (member.isGuest) {
      const inWindow = startOfDay(visit.at) === startOfDay(now) && visit.at >= now - branch.guestHours * HOUR;
      if (!inWindow) continue;
    }
    // Regular members stay inside until an explicit checkout, even across midnight.
    result.push({ member, visit });
  }
  return result.sort((a, b) => b.visit.at - a.visit.at);
}

function nextId(rows: { id: number }[]): number {
  return rows.reduce((max, row) => Math.max(max, row.id), 0) + 1;
}

function addVisit(branch: Branch, kind: VisitKind, member: Member | null, at: number, cardId = ""): Visit {
  const visit: Visit = {
    id: nextId(branch.visits),
    member: member?.id ?? null,
    name: member?.name ?? "کارت ناشناس",
    kind,
    at,
    cardId: cardId || member?.cardId || undefined,
    guest: member?.isGuest ?? false,
  };
  return visit;
}

export function createMember(
  branch: Branch,
  member: Member,
  paid: number,
  discount = 0,
  now = Date.now(),
): { branch: Branch; member: Member; payment: Payment | null } {
  if (![paid, discount].every((value) => Number.isSafeInteger(value) && value >= 0)) {
    throw Error("مبلغ و تخفیف باید اعداد صحیح و غیر منفی باشند");
  }
  const plan = branch.plans.find((row) => row.id === member.plan);
  if (!plan) throw Error("پلن معتبر نیست.");
  if (member.isGuest) throw Error("برای مهمان نباید عضویت عادی ثبت شود.");
  const cardId = normalizeCardId(member.cardId);
  if (!cardId) throw Error("کد عضویت یا شماره کارت را وارد کنید.");
  if (branch.members.some((row) => !row.isGuest && normalizeCardId(row.cardId) === cardId)) {
    throw Error("این کد برای عضو دیگری ثبت شده است.");
  }
  const actualDiscount = Math.min(discount, plan.price);
  const created: Member = {
    ...member,
    id: nextId(branch.members),
    cardId,
    isGuest: false,
    expires: startOfDay(now) + plan.days * DAY,
    sessionsLeft: plan.sessions,
    debt: Math.max(0, plan.price - actualDiscount - paid),
  };
  const payment: Payment | null = paid > 0 || actualDiscount > 0
    ? {
        id: nextId(branch.payments),
        member: created.id,
        plan: plan.name,
        amount: paid,
        discount: actualDiscount,
        time: now,
      }
    : null;
  return {
    branch: {
      ...branch,
      members: [created, ...branch.members],
      payments: payment ? [...branch.payments, payment] : branch.payments,
    },
    member: created,
    payment,
  };
}

export type ScanResult = {
  branch: Branch;
  state: "ok" | "out" | "denied";
  message: string;
  member: Member | null;
  visit: Visit;
};

/** Scan a card: an open member is checked out, otherwise entry rules are applied. */
export function scanCard(branch: Branch, code: string, now = Date.now()): ScanResult {
  const normalized = normalizeCardId(code);
  const member = branch.members.find((row) => !row.isGuest && normalizeCardId(row.cardId) === normalized);
  if (!member) {
    const visit = addVisit(branch, "denied", null, now, normalized);
    return { branch: { ...branch, visits: [...branch.visits, visit] }, state: "denied", message: "کارت ثبت نشده است", member: null, visit };
  }
  const inside = insideMembers(branch, now).some((row) => row.member.id === member.id);
  if (inside) {
    const visit = addVisit(branch, "out", member, now);
    return { branch: { ...branch, visits: [...branch.visits, visit] }, state: "out", message: "خروج ثبت شد", member, visit };
  }
  const reason = entryDenialReason(member, branch, now);
  if (reason) {
    const visit = addVisit(branch, "denied", member, now);
    return { branch: { ...branch, visits: [...branch.visits, visit] }, state: "denied", message: reason, member, visit };
  }
  // Each accepted entry consumes one session; checkout never consumes another.
  const updated = { ...member, sessionsLeft: Math.max(0, member.sessionsLeft - 1) };
  const visit = addVisit(branch, "in", updated, now);
  return {
    branch: { ...branch, members: branch.members.map((row) => (row.id === updated.id ? updated : row)), visits: [...branch.visits, visit] },
    state: "ok",
    message: "ورود مجاز است",
    member: updated,
    visit,
  };
}

export function checkOut(branch: Branch, memberId: number, now = Date.now()): Branch {
  const member = branch.members.find((row) => row.id === memberId);
  if (!member || !insideMembers(branch, now).some((row) => row.member.id === memberId)) return branch;
  const visit = addVisit(branch, "out", member, now);
  return { ...branch, visits: [...branch.visits, visit] };
}

export function registerGuest(
  branch: Branch,
  name: string,
  phone: string,
  amount: number,
  now = Date.now(),
): { branch: Branch; guest: Member; visit: Visit } {
  if (!branch.allowGuests) throw Error("پذیرش مهمان غیرفعال است");
  if (!Number.isSafeInteger(amount) || amount < 0) throw Error("مبلغ مهمان باید عدد صحیح و غیر منفی باشد");
  const typedName = name.trim();
  const normalizedPhone = digits(phone.trim());
  let guest = normalizedPhone
    ? branch.members.find((member) => member.isGuest && digits(member.phone) === normalizedPhone)
    : undefined;
  if (guest && typedName) guest = { ...guest, name: typedName };
  if (!guest) {
    guest = {
      id: nextId(branch.members),
      name: typedName || "مهمان",
      phone: normalizedPhone,
      cardId: "",
      plan: 0,
      active: true,
      expires: now,
      sessionsLeft: 0,
      debt: 0,
      isGuest: true,
    };
  }
  const members = branch.members.some((row) => row.id === guest.id)
    ? branch.members.map((row) => (row.id === guest.id ? guest : row))
    : [...branch.members, guest];
  const visit = addVisit({ ...branch, members }, "in", guest, now);
  let payments = branch.payments;
  if (amount > 0) {
    payments = [
      ...payments,
      { id: nextId(payments), member: guest.id, plan: "ورود مهمان", amount, discount: 0, time: now },
    ];
  }
  return { branch: { ...branch, members, visits: [...branch.visits, visit], payments }, guest, visit };
}

export function renewMember(
  branch: Branch,
  memberId: number,
  planId: number | null,
  paid: number,
  discount = 0,
  now = Date.now(),
): { branch: Branch; payment: Payment | null } {
  const member = branch.members.find((row) => row.id === memberId);
  if (!member) throw Error("عضو پیدا نشد");
  if (![paid, discount].every((value) => Number.isSafeInteger(value) && value >= 0)) throw Error("مبلغ و تخفیف باید اعداد صحیح و غیر منفی باشند");
  const plan = planId === null ? null : branch.plans.find((row) => row.id === planId && row.active);
  if (planId !== null && !plan) throw Error("پلن معتبر نیست");
  const price = plan?.price ?? 0;
  const actualDiscount = Math.min(discount, price);
  const debt = Math.max(0, member.debt + price - actualDiscount - paid);
  let updated = { ...member, debt };
  if (plan) {
    const valid = startOfDay(member.expires) >= startOfDay(now);
    const base = valid ? member.expires : startOfDay(now);
    updated = {
      ...updated,
      plan: plan.id,
      expires: base + plan.days * DAY,
      sessionsLeft: plan.sessions + (valid ? member.sessionsLeft : 0),
    };
  }
  const payment: Payment | null = plan || paid > 0
    ? {
        id: nextId(branch.payments),
        member: member.id,
        plan: plan?.name ?? "پرداخت بدهی",
        amount: paid,
        discount: actualDiscount,
        time: now,
      }
    : null;
  return {
    branch: {
      ...branch,
      members: branch.members.map((row) => (row.id === member.id ? updated : row)),
      payments: payment ? [...branch.payments, payment] : branch.payments,
    },
    payment,
  };
}

export function adjustMember(
  branch: Branch,
  memberId: number,
  changes: { sessions?: number; days?: number; debt?: number },
  now = Date.now(),
): { branch: Branch; changes: Adjustment[] } {
  const member = branch.members.find((row) => row.id === memberId);
  if (!member) throw Error("عضو پیدا نشد");
  if (Object.values(changes).some((value) => value !== undefined && (!Number.isSafeInteger(value) || value < 0))) throw Error("مقدار باید عدد صحیح و غیر منفی باشد");
  const updated = { ...member };
  const logged: Adjustment[] = [];
  if (changes.sessions !== undefined && changes.sessions !== member.sessionsLeft) {
    logged.push({ id: 0, member: member.id, field: "sessions", oldValue: member.sessionsLeft, newValue: changes.sessions, time: now });
    updated.sessionsLeft = changes.sessions;
  }
  if (changes.days !== undefined) {
    const oldDays = daysLeft(member, now);
    if (changes.days !== oldDays) {
      logged.push({ id: 0, member: member.id, field: "days", oldValue: oldDays, newValue: changes.days, time: now });
      updated.expires = startOfDay(now) + changes.days * DAY;
    }
  }
  if (changes.debt !== undefined && changes.debt !== member.debt) {
    logged.push({ id: 0, member: member.id, field: "debt", oldValue: member.debt, newValue: changes.debt, time: now });
    updated.debt = changes.debt;
  }
  if (!logged.length) return { branch, changes: [] };
  const adjustments = logged.map((row, index) => ({ ...row, id: nextId(branch.adjustments) + index }));
  return {
    branch: {
      ...branch,
      members: branch.members.map((row) => (row.id === member.id ? updated : row)),
      adjustments: [...branch.adjustments, ...adjustments],
    },
    changes: adjustments,
  };
}

export function visitsBetween(branch: Branch, start: number, end: number): Visit[] {
  return branch.visits.filter((visit) => visit.at >= start && visit.at < end).sort((a, b) => a.at - b.at);
}

export function lastVisits(branch: Branch): Map<number, number> {
  const result = new Map<number, number>();
  for (const visit of branch.visits) {
    if (visit.member !== null && visit.kind === "in") result.set(visit.member, Math.max(result.get(visit.member) ?? 0, visit.at));
  }
  return result;
}

export type VisitStats = {
  total: number;
  unique: number;
  guests: number;
  perDay: number;
  hours: number[];
  weekdays: number[];
  perMember: Map<number, { name: string; count: number; last: number }>;
  stay: { all: [number | null, number]; members: [number | null, number]; guests: [number | null, number] };
  peakHour: number | null;
  peakDay: number | null;
};

export function visitStats(branch: Branch, start: number, end: number, days: number): VisitStats {
  const rows = visitsBetween(branch, start, end);
  const hours = Array(24).fill(0) as number[];
  const weekdays = Array(7).fill(0) as number[];
  const perMember = new Map<number, { name: string; count: number; last: number }>();
  const seen = new Set<string>();
  const firstIn = new Map<string, { at: number; guest: boolean }>();
  const lastOut = new Map<string, number>();
  let guests = 0;
  for (const visit of rows) {
    const day = startOfDay(visit.at);
    const key = `${visit.member ?? `guest-${visit.id}`}:${day}`;
    if (visit.kind === "out") {
      if (firstIn.has(key)) lastOut.set(key, visit.at);
      continue;
    }
    if (visit.kind !== "in" || seen.has(key)) continue;
    seen.add(key);
    firstIn.set(key, { at: visit.at, guest: visit.guest ?? branch.members.find((m) => m.id === visit.member)?.isGuest ?? false });
    hours[new Date(visit.at).getHours()] += 1;
    // Saturday-first weekday, matching the desktop reports.
    weekdays[(new Date(visit.at).getDay() + 1) % 7] += 1;
    const member = branch.members.find((row) => row.id === visit.member);
    if (member?.isGuest || visit.guest) guests += 1;
    else if (member) {
      const old = perMember.get(member.id);
      perMember.set(member.id, { name: member.name, count: (old?.count ?? 0) + 1, last: Math.max(old?.last ?? 0, visit.at) });
    }
  }
  const stays: number[][] = [[], []];
  for (const [key, out] of lastOut) {
    const entry = firstIn.get(key);
    if (!entry) continue;
    const minutes = (out - entry.at) / 60_000;
    if (minutes > 0) stays[entry.guest ? 1 : 0].push(minutes);
  }
  const summary = (values: number[]): [number | null, number] =>
    values.length ? [values.reduce((sum, value) => sum + value, 0) / values.length, values.length] : [null, 0];
  const total = seen.size;
  const peakHour = total ? hours.indexOf(Math.max(...hours)) : null;
  const peakDay = total ? weekdays.indexOf(Math.max(...weekdays)) : null;
  return {
    total,
    unique: perMember.size,
    guests,
    perDay: total / Math.max(days, 1),
    hours,
    weekdays,
    perMember,
    stay: { all: summary([...stays[0], ...stays[1]]), members: summary(stays[0]), guests: summary(stays[1]) },
    peakHour,
    peakDay,
  };
}

export function absentMembers(branch: Branch, now = Date.now(), threshold = 14): Member[] {
  const last = lastVisits(branch);
  return branch.members
    .filter((member) => {
      if (member.isGuest || !["active", "debt"].includes(statusOf(member, now).key)) return false;
      const at = last.get(member.id);
      return at !== undefined && Math.floor((startOfDay(now) - startOfDay(at)) / DAY) > threshold;
    })
    .sort((a, b) => (last.get(a.id) ?? 0) - (last.get(b.id) ?? 0));
}

export type FinancialRecord = {
  id: string;
  label: string;
  amount: number;
  time: number;
  plan: string;
  member: number | null;
  discount: number;
  source: "payment" | "entry";
};

export function financialRecords(branch: Branch): FinancialRecord[] {
  const members = new Map(branch.members.map((member) => [member.id, member.name]));
  return [
    ...branch.payments.map((payment) => ({
      id: `p-${payment.id}`,
      label: members.get(payment.member ?? -1) ? `${members.get(payment.member ?? -1)} — ${payment.plan}` : payment.plan,
      amount: payment.amount,
      time: payment.time,
      plan: payment.plan,
      member: payment.member,
      discount: payment.discount,
      source: "payment" as const,
    })),
    ...branch.entries.map((entry) => ({
      id: `e-${entry.id}`,
      label: entry.label,
      amount: entry.amount,
      time: entry.time,
      plan: entry.label,
      member: null,
      discount: 0,
      source: "entry" as const,
    })),
  ].sort((a, b) => b.time - a.time);
}

export function revenueStats(branch: Branch, now = Date.now()) {
  const [year, month, day] = toJalali(new Date(now));
  const [previousYear, previousMonth] = shiftMonth(year, month, -1);
  // Keep zero-paid renewals: their discounts still belong in the monthly report.
  // Manual expense entries are excluded from revenue, while positive income counts.
  const records = financialRecords(branch).filter((record) => record.source === "payment" || record.amount > 0);
  const byMonth = new Map<string, number>();
  const currentDays = Array(33).fill(0) as number[];
  const previousDays = Array(33).fill(0) as number[];
  const plans = new Map<string, number>();
  let todayTotal = 0;
  let discountsMonth = 0;
  for (const record of records) {
    const date = new Date(record.time);
    const [y, m, d] = toJalali(date);
    const key = `${y}-${m}`;
    byMonth.set(key, (byMonth.get(key) ?? 0) + record.amount);
    if (startOfDay(record.time) === startOfDay(now)) todayTotal += record.amount;
    if (y === year && m === month) {
      currentDays[d] += record.amount;
      plans.set(record.plan, (plans.get(record.plan) ?? 0) + record.amount);
      discountsMonth += record.discount;
    } else if (y === previousYear && m === previousMonth) previousDays[d] += record.amount;
  }
  const cumulative = (values: number[], upto: number) => {
    const output: number[] = [];
    let sum = 0;
    for (let index = 1; index <= upto; index += 1) {
      sum += values[index];
      output.push(sum);
    }
    return output;
  };
  const current = cumulative(currentDays, day);
  const previous = cumulative(previousDays, monthLength(previousYear, previousMonth));
  const monthTotal = current[current.length - 1] ?? 0;
  const base = previous[Math.min(day, previous.length) - 1] ?? 0;
  const months = Array.from({ length: 6 }, (_, index) => {
    const [y, m] = shiftMonth(year, month, index - 5);
    return { label: JALALI_MONTHS[m - 1], value: byMonth.get(`${y}-${m}`) ?? 0 };
  });
  return {
    today: todayTotal,
    month: monthTotal,
    discountsMonth,
    projection: monthTotal / day * monthLength(year, month),
    change: base ? (monthTotal - base) / base * 100 : null,
    months,
    plans: [...plans.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5),
    current,
    previous,
    monthLength: monthLength(year, month),
  };
}
