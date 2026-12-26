import { useEffect, useRef, useState, type FormEvent } from "react";
import { ChartColumn, Download, Edit3, History, Image as ImageIcon, Search, UsersRound, Wallet } from "lucide-react";
import {
  DAY,
  digits,
  downloadCsv,
  fa,
  localDate,
  localDateTime,
  localTime,
  money,
  normalizeCardId,
  startOfDay,
  type Branch,
  type Entry,
  type Member,
  type Page,
  type Plan,
  type Workspace,
} from "./club";
import {
  adjustMember,
  absentMembers,
  checkOut,
  createMember,
  daysLeft,
  financialRecords,
  insideMembers,
  lastVisits,
  renewMember,
  revenueStats,
  statusOf,
  visitStats,
  visitsBetween,
} from "./gym";
import { formatJalali, parseJalaliDate, startOfJalaliMonth, WEEKDAYS } from "./jalali";
import { sectionNames } from "./password";
import { Reception } from "./Reception";
import { JalaliDateField } from "./JalaliDateField";
import { Actions, Dialog, Heading, TextField } from "./UI";
import { AddButton, BarChart, KpiGrid, LineChart, StatusBadge, Table, type TableRow } from "./widgets";

function nextId(rows: { id: number }[]) {
  return rows.reduce((max, row) => Math.max(max, row.id), 0) + 1;
}

function parseAmount(value: string): number | null {
  const normalized = digits(value).trim();
  if (!/^\d+$/.test(normalized)) return null;
  const parsed = Number(normalized);
  return Number.isSafeInteger(parsed) && parsed >= 0 ? parsed : null;
}

function discountFor(price: number, value: number, unit: "amount" | "percent"): number {
  const amount = unit === "percent" ? Math.round(price * value / 100) : value;
  return Math.max(0, Math.min(price, amount));
}

function blankMember(branch: Branch): Member {
  const plan = branch.plans.find((row) => row.active) ?? branch.plans[0];
  return {
    id: 0,
    name: "",
    phone: "",
    cardId: "",
    plan: plan?.id ?? 0,
    active: true,
    expires: plan ? startOfDay() + plan.days * DAY : startOfDay() - DAY,
    sessionsLeft: plan?.sessions ?? 0,
    debt: 0,
    isGuest: false,
  };
}

/** CSV exports use Latin clock values, as the old Excel reports did. */
function csvTime(timestamp: number): string {
  return new Date(timestamp).toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

type BranchActions = Pick<Workspace, "branch" | "updateBranch">;

function imageData(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

function Summary({ club, department, branch, navigate, updateBranch }: Workspace) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);
  const inside = insideMembers(branch, now);
  const today = startOfDay(now);
  const entered = new Set(branch.visits.filter((visit) => visit.kind === "in" && startOfDay(visit.at) === today && visit.member !== null).map((visit) => visit.member)).size;
  const denied = branch.visits.filter((visit) => visit.kind === "denied" && startOfDay(visit.at) === today).length;
  const regular = branch.members.filter((member) => !member.isGuest);
  const active = regular.filter((member) => ["active", "debt"].includes(statusOf(member, now).key)).length;
  const expiring = regular
    .filter((member) => member.active && daysLeft(member, now) >= 0 && (daysLeft(member, now) <= 7 || member.sessionsLeft <= 3))
    .sort((a, b) => daysLeft(a, now) - daysLeft(b, now));
  const debtors = regular.filter((member) => member.active && member.debt > 0).sort((a, b) => b.debt - a.debt);
  const expiryLabel = (member: Member) => {
    const parts: string[] = [];
    const days = daysLeft(member, now);
    if (days <= 7) parts.push(`${fa(days)} روز`);
    if (member.sessionsLeft <= 3) parts.push(`${fa(member.sessionsLeft)} جلسه`);
    return `${parts.join(" و ")} مانده`;
  };
  return (
    <>
      <Heading title={club.name} icon={ChartColumn} description={`نمای کلی ${sectionNames[department]}`} />
      <KpiGrid items={[
        { label: "حاضر در سالن", value: fa(inside.length), note: "هم‌اکنون" },
        { label: "ورود امروز", value: fa(entered), note: "عضو و مهمان" },
        { label: "ردشده امروز", value: fa(denied), note: "تلاش ناموفق ورود" },
        { label: "اعضای فعال", value: fa(active), note: `منقضی: ${fa(regular.filter((member) => statusOf(member, now).key === "expired").length)}   بدون جلسه: ${fa(regular.filter((member) => statusOf(member, now).key === "nosessions").length)}` },
      ]} />
      <div className="dashboard-grid">
        <div className="panel dashboard-card">
          <h3>حاضرین فعلی</h3>
          {inside.length ? inside.map(({ member, visit }) => (
            <div className="dashboard-row" key={member.id}>
              <button onClick={() => navigate("reception")}>{member.name}{member.isGuest ? " (مهمان)" : ""}</button>
              <small>ورود {localTime(visit.at)}</small>
              <button className="row-button" onClick={() => updateBranch(checkOut(branch, member.id), "خروج ثبت شد.")}>ثبت خروج</button>
            </div>
          )) : <p className="muted">هنوز کسی در سالن نیست.</p>}
        </div>
        <div className="panel dashboard-card">
          <h3>رو به انقضا</h3>
          {expiring.length ? expiring.map((member) => (
            <div className="dashboard-row" key={member.id}>
              <button onClick={() => navigate("members")}>{member.name}</button>
              <small>{expiryLabel(member)}</small>
            </div>
          )) : <p className="muted">موردی رو به انقضا نیست.</p>}
        </div>
        <div className="panel dashboard-card">
          <h3>بدهکارها</h3>
          {debtors.length ? debtors.map((member) => (
            <div className="dashboard-row" key={member.id}>
              <button onClick={() => navigate("members")}>{member.name}</button>
              <small className="accent">{money(member.debt)}</small>
            </div>
          )) : <p className="muted">بدهی معوقی وجود ندارد.</p>}
        </div>
      </div>
    </>
  );
}

function MemberEditor({ branch, updateBranch, member, close }: BranchActions & { member: Member; close: () => void }) {
  const isNew = member.id === 0;
  const initialDays = daysLeft(member);
  const [editing, setEditing] = useState(member);
  const [days, setDays] = useState(String(initialDays));
  const [error, setError] = useState("");
  const [discount, setDiscount] = useState("0");
  const [unit, setUnit] = useState<"amount" | "percent">("amount");
  const initialPlan = branch.plans.find((row) => row.id === member.plan);
  const [paid, setPaid] = useState(() => String(isNew ? initialPlan?.price ?? 0 : member.debt));
  const [paidTouched, setPaidTouched] = useState(false);
  const photoInput = useRef<HTMLInputElement>(null);
  const regular = branch.members.filter((row) => !row.isGuest);
  const selectedPlan = branch.plans.find((row) => row.id === editing.plan) ?? null;
  const price = selectedPlan?.price ?? 0;
  const discountValue = parseAmount(discount) ?? 0;
  const paidValue = parseAmount(paid) ?? 0;
  const discountAmount = discountFor(price, discountValue, unit);
  const effective = Math.max(0, price - discountAmount);
  const projectedDebt = Math.max(0, price - discountAmount - paidValue);

  useEffect(() => {
    if (isNew && !paidTouched) setPaid(String(effective));
  }, [effective, isNew, paidTouched]);

  const save = (event: FormEvent) => {
    event.preventDefault();
    const name = editing.name.trim();
    const cardId = normalizeCardId(editing.cardId.trim());
    const phone = digits(editing.phone.trim());
    if (!name) return setError("نام را وارد کنید.");
    if (!cardId) return setError("شماره کارت را وارد کنید تا پذیرش با کد ممکن باشد.");
    if (phone && !/^09\d{9}$/.test(phone)) return setError("شماره همراه باید ۱۱ رقم و با ۰۹ شروع شود.");
    if (regular.some((row) => row.id !== editing.id && normalizeCardId(row.cardId) === cardId)) return setError("این شماره کارت برای عضو دیگری ثبت شده است.");
    try {
      if (isNew) {
        const paidNumber = parseAmount(paid);
        const discountNumber = parseAmount(discount);
        if (paidNumber === null || discountNumber === null) {
          setError("مبلغ و تخفیف باید اعداد صحیح و غیر منفی باشند.");
          return;
        }
        if (unit === "percent" && discountNumber > 100) {
          setError("تخفیف درصدی نمی‌تواند بیشتر از ۱۰۰ باشد.");
          return;
        }
        const created = createMember(
          branch,
          { ...editing, name, phone, cardId, isGuest: false },
          paidNumber,
          discountFor(price, discountNumber, unit),
        );
        updateBranch(created.branch, created.payment ? "عضو جدید و پرداخت ثبت شد." : "عضو جدید ثبت شد.");
      } else {
        const dayText = digits(days).trim();
        if (!/^-?\d+$/.test(dayText)) {
          setError("روز باقی‌مانده باید عدد صحیح باشد.");
          return;
        }
        const dayValue = Number(dayText);
        if (
          ![editing.sessionsLeft, editing.debt, dayValue].every((value) => Number.isSafeInteger(value))
          || editing.sessionsLeft < 0
          || editing.debt < 0
          || !Number.isSafeInteger(startOfDay() + dayValue * DAY)
          || (dayValue < 0 && dayValue !== initialDays)
        ) {
          setError("مقادیر جلسات، بدهی و مدت اعتبار معتبر نیستند.");
          return;
        }
        const changes: { sessions?: number; days?: number; debt?: number } = {
          sessions: editing.sessionsLeft,
          debt: editing.debt,
        };
        // Keep an already expired member expired unless the receptionist explicitly changes its days.
        if (dayValue !== initialDays) changes.days = dayValue;
        const adjusted = adjustMember(branch, member.id, changes);
        const adjustedMember = adjusted.branch.members.find((row) => row.id === member.id);
        if (!adjustedMember) throw Error("عضو پیدا نشد.");
        const basic = { ...adjustedMember, name, phone, cardId, active: editing.active };
        if (editing.photo) basic.photo = editing.photo;
        else delete basic.photo;
        updateBranch({
          ...adjusted.branch,
          members: adjusted.branch.members.map((row) => row.id === member.id ? basic : row),
        }, adjusted.changes.length ? "ذخیره شد و اصلاح دستی ثبت شد." : "اطلاعات عضو ذخیره شد.");
      }
      close();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "ثبت عضو انجام نشد.");
    }
  };

  const choosePhoto = async (file?: File) => {
    if (!file) return;
    if (!file.type.startsWith("image/")) return setError("فایل انتخاب‌شده تصویر نیست.");
    if (file.size > 1_000_000) return setError("حجم عکس نباید بیشتر از ۱ مگابایت باشد.");
    try {
      setEditing({ ...editing, photo: await imageData(file) });
      setError("");
    } catch {
      setError("خواندن عکس انجام نشد.");
    }
  };
  const numeric = (key: "sessionsLeft" | "debt", value: string) => {
    if (/^\d*$/.test(digits(value))) setEditing({ ...editing, [key]: Number(digits(value)) });
  };

  return (
    <Dialog title={isNew ? "عضو جدید" : "ویرایش عضو"} close={close}>
      <form onSubmit={save} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="نام و نام خانوادگی" value={editing.name} onChange={(name) => setEditing({ ...editing, name })} />
          <TextField label="شماره همراه (اختیاری)" optional numeric maxLength={11} value={editing.phone} onChange={(phone) => setEditing({ ...editing, phone })} />
          <TextField label="شماره کارت / کد عضویت" value={editing.cardId} onChange={(cardId) => setEditing({ ...editing, cardId })} />
          <label className="text-field">
            <span className="field-label">پلن عضویت</span>
            <select
              value={editing.plan}
              disabled={!isNew}
              title={!isNew ? "برای تغییر پلن از تمدید و پرداخت استفاده کنید." : undefined}
              onChange={(event) => {
                const planId = Number(event.target.value);
                const selected = branch.plans.find((row) => row.id === planId);
                setEditing({
                  ...editing,
                  plan: planId,
                  ...(selected ? { expires: startOfDay() + selected.days * DAY, sessionsLeft: selected.sessions } : {}),
                });
                setDays(String(selected?.days ?? 0));
                setDiscount("0");
                setUnit("amount");
                setPaidTouched(false);
                setPaid(String(selected?.price ?? 0));
              }}
            >
              {branch.plans.filter((plan) => plan.active || plan.id === editing.plan).map((plan) => <option key={plan.id} value={plan.id}>{plan.name}</option>)}
            </select>
          </label>
          {!isNew && <p className="muted text-sm sm:col-span-2">برای تغییر پلن عضو موجود، از عملیات «تمدید و پرداخت» استفاده کنید.</p>}
          <TextField
            label="روز باقی‌مانده"
            numeric
            signed={!isNew}
            readOnly={isNew}
            value={days}
            onChange={(value) => {
              const normalized = digits(value).trim();
              if (normalized === "" || normalized === "-" || /^-?\d+$/.test(normalized)) setDays(normalized);
            }}
          />
          <TextField label="جلسه باقی‌مانده" numeric readOnly={isNew} value={String(editing.sessionsLeft)} onChange={(value) => numeric("sessionsLeft", value)} />
          {!isNew && <TextField label="بدهی (تومان)" numeric value={String(editing.debt)} onChange={(value) => numeric("debt", value)} />}
        </div>
        {isNew && (
          <>
            <div className="grid grid-cols-2 gap-3">
              <TextField label="تخفیف" numeric value={discount} onChange={(value) => { setDiscount(value); setPaidTouched(false); }} />
              <label className="text-field">
                <span className="field-label">واحد تخفیف</span>
                <select value={unit} onChange={(event) => { setUnit(event.target.value as "amount" | "percent"); setDiscount("0"); setPaidTouched(false); }}>
                  <option value="amount">تومان</option>
                  <option value="percent">درصد</option>
                </select>
              </label>
            </div>
            <TextField label="مبلغ پرداختی (تومان)" numeric value={paid} onChange={(value) => { setPaid(value); setPaidTouched(true); }} />
            <p className="muted text-sm">
              قیمت پلن: {money(price)} — تخفیف: {money(discountAmount)} — قابل پرداخت: {money(effective)} — بدهی پس از ثبت: {money(projectedDebt)}
            </p>
          </>
        )}
        <div className="member-photo-editor">
          <div className="member-photo-preview">
            {editing.photo ? <img src={editing.photo} alt="عکس عضو" /> : <UsersRound size={32} />}
          </div>
          <div>
            <h3>عکس عضو</h3>
            <p className="muted text-sm">در پذیرش و کارت عضو نمایش داده می‌شود.</p>
            <input ref={photoInput} type="file" className="hidden" accept="image/png,image/jpeg,image/webp" onChange={(event) => choosePhoto(event.target.files?.[0])} />
            <div className="settings-button-row">
              <button type="button" className="btn secondary" onClick={() => photoInput.current?.click()}><ImageIcon size={17} /> انتخاب عکس</button>
              <button type="button" className="btn secondary" disabled={!editing.photo} onClick={() => setEditing({ ...editing, photo: undefined })}>حذف عکس</button>
            </div>
          </div>
        </div>
        <label className="switch-line">
          عضویت فعال
          <input type="checkbox" role="switch" checked={editing.active} onChange={(event) => setEditing({ ...editing, active: event.target.checked })} />
        </label>
        {error && <p className="field-error" role="alert">{error}</p>}
        <Actions cancel={close} />
      </form>
    </Dialog>
  );
}

function RenewDialog({ branch, updateBranch, member, close }: BranchActions & { member: Member; close: () => void }) {
  const initialPlan = branch.plans.find((row) => row.id === member.plan && row.active) ?? null;
  const [planId, setPlanId] = useState<number | null>(initialPlan?.id ?? null);
  const [discount, setDiscount] = useState("0");
  const [unit, setUnit] = useState<"amount" | "percent">("amount");
  const [paid, setPaid] = useState(String(initialPlan?.price ?? member.debt));
  const [paidTouched, setPaidTouched] = useState(false);
  const [error, setError] = useState("");
  const plan = branch.plans.find((row) => row.id === planId) ?? null;
  const price = plan?.price ?? 0;
  const discountAmount = plan ? discountFor(price, parseAmount(discount) ?? 0, unit) : 0;
  const effective = Math.max(0, price - discountAmount);
  useEffect(() => {
    if (!paidTouched) setPaid(String(plan ? effective : member.debt));
  }, [plan, effective, member.debt, paidTouched]);
  const save = (event: FormEvent) => {
    event.preventDefault();
    const discountValue = parseAmount(discount);
    const paidValue = parseAmount(paid);
    if (discountValue === null || paidValue === null) return setError("مبلغ و تخفیف باید اعداد صحیح و غیر منفی باشند.");
    if (unit === "percent" && discountValue > 100) return setError("تخفیف درصدی نمی‌تواند بیشتر از ۱۰۰ باشد.");
    try {
      const renewed = renewMember(branch, member.id, planId, paidValue, plan ? discountFor(price, discountValue, unit) : 0);
      updateBranch(renewed.branch, "تمدید عضویت و پرداخت ثبت شد.");
      close();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "ثبت پرداخت انجام نشد.");
    }
  };
  return (
    <Dialog title="تمدید عضویت و پرداخت" close={close}>
      <form onSubmit={save} className="space-y-4">
        <p className="muted">{member.name} — بدهی فعلی: {money(member.debt)}</p>
        <label className="text-field">
          <span className="field-label">پلن</span>
          <select value={planId ?? "debt"} onChange={(event) => {
            setPlanId(event.target.value === "debt" ? null : Number(event.target.value));
            setDiscount("0");
            setPaidTouched(false);
          }}>
            <option value="debt">فقط پرداخت بدهی</option>
            {branch.plans.filter((row) => row.active).map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
          </select>
        </label>
        <div className="grid grid-cols-2 gap-3">
          <TextField label="تخفیف" numeric value={discount} onChange={(value) => { setDiscount(value); setPaidTouched(false); }} />
          <label className="text-field"><span className="field-label">واحد تخفیف</span><select value={unit} onChange={(event) => { setUnit(event.target.value as "amount" | "percent"); setDiscount("0"); setPaidTouched(false); }}><option value="amount">تومان</option><option value="percent">درصد</option></select></label>
        </div>
        <TextField label="مبلغ پرداختی (تومان)" numeric value={paid} onChange={(value) => { setPaid(value); setPaidTouched(true); }} />
        <p className="muted text-sm">قیمت پلن: {money(price)} — تخفیف: {money(discountAmount)} — قابل پرداخت: {money(effective)}</p>
        {error && <p className="field-error" role="alert">{error}</p>}
        <Actions cancel={close} submit="ثبت پرداخت" />
      </form>
    </Dialog>
  );
}

function MemberHistory({ branch, member, close }: { branch: Branch; member: Member; close: () => void }) {
  const [mode, setMode] = useState<"visits" | "payments" | "adjustments">("visits");
  const visits = branch.visits.filter((visit) => visit.member === member.id).sort((a, b) => b.at - a.at).slice(0, 30);
  const payments = branch.payments.filter((payment) => payment.member === member.id).sort((a, b) => b.time - a.time).slice(0, 30);
  const adjustments = branch.adjustments.filter((adjustment) => adjustment.member === member.id).sort((a, b) => b.time - a.time).slice(0, 30);
  const rows: TableRow[] = mode === "visits"
    ? visits.map((visit) => [visit.kind === "in" ? "ورود" : visit.kind === "out" ? "خروج" : "رد شد", localDateTime(visit.at)])
    : mode === "payments"
      ? payments.map((payment) => [payment.plan, money(payment.amount), payment.discount ? `تخفیف ${money(payment.discount)}` : "—", localDate(payment.time)])
      : adjustments.map((adjustment) => [`${adjustment.field === "sessions" ? "جلسه" : adjustment.field === "days" ? "روز" : "بدهی"}: ${fa(adjustment.oldValue)} ← ${fa(adjustment.newValue)}`, localDateTime(adjustment.time)]);
  return (
    <Dialog title={`تاریخچه ${member.name}`} close={close}>
      <select className="simple-select mb-4" aria-label="نوع تاریخچه" value={mode} onChange={(event) => setMode(event.target.value as typeof mode)}>
        <option value="visits">آخرین مراجعات</option><option value="payments">آخرین پرداخت‌ها</option><option value="adjustments">اصلاحات دستی</option>
      </select>
      <Table columns={mode === "visits" ? ["نوع", "زمان"] : mode === "payments" ? ["پلن", "مبلغ", "تخفیف", "تاریخ"] : ["تغییر", "زمان"]} rows={rows} />
    </Dialog>
  );
}

function Members({ branch, updateBranch }: Workspace) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [editing, setEditing] = useState<Member | null>(null);
  const [renewing, setRenewing] = useState<Member | null>(null);
  const [history, setHistory] = useState<Member | null>(null);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60_000);
    return () => window.clearInterval(timer);
  }, []);
  const regular = branch.members.filter((member) => !member.isGuest);
  const term = digits(search.trim());
  const cardTerm = normalizeCardId(search.trim());
  const filtered = regular.filter((member) => {
    const matches = member.name.includes(search.trim()) || digits(member.phone).includes(term) || normalizeCardId(member.cardId).includes(cardTerm);
    return matches && (status === "all" || statusOf(member, now).key === status);
  });
  const rows: TableRow[] = filtered.map((member) => [
    member.name,
    <bdi>{member.phone || "—"}</bdi>,
    <bdi>{member.cardId || "—"}</bdi>,
    branch.plans.find((plan) => plan.id === member.plan)?.name ?? "—",
    fa(member.sessionsLeft),
    fa(Math.max(0, daysLeft(member, now))),
    <StatusBadge label={statusOf(member, now).label} color={statusOf(member, now).color} />,
    <div className="table-actions">
      <button className="row-button" aria-label={`ویرایش ${member.name}`} onClick={() => setEditing(member)}><Edit3 size={16} /></button>
      <button className="row-button" onClick={() => setRenewing(member)}>تمدید و پرداخت</button>
      <button className="row-button" onClick={() => setHistory(member)}><History size={16} /> تاریخچه</button>
      <button className="row-button" onClick={() => updateBranch({ members: branch.members.map((row) => row.id === member.id ? { ...row, active: !row.active } : row) }, member.active ? "کارت غیرفعال شد." : "کارت فعال شد.")}>{member.active ? "غیرفعال کردن" : "فعال‌سازی"}</button>
    </div>,
  ]);
  return (
    <>
      <div className="table-controls">
        <Heading title="اعضا" icon={UsersRound} description="اطلاعات کارت، پلن، جلسات و بدهی هر عضو را مدیریت کنید." />
        <AddButton label="عضو جدید" open={() => setEditing(blankMember(branch))} />
      </div>
      <div className="table-controls">
        <label className="search"><Search size={19} /><input type="search" aria-label="جستجوی اعضا" placeholder="جستجوی نام، تلفن یا کد کارت" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
        <select className="simple-select" aria-label="وضعیت عضو" value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="all">همه وضعیت‌ها</option><option value="active">فعال</option><option value="expired">منقضی</option><option value="nosessions">بدون جلسه</option><option value="debt">بدهکار</option><option value="inactive">غیرفعال</option>
        </select>
      </div>
      <Table columns={["نام", "تلفن", "کد کارت", "پلن", "جلسه باقی‌مانده", "روز باقی‌مانده", "وضعیت", "عملیات"]} rows={rows} />
      {editing && <MemberEditor key={editing.id} branch={branch} updateBranch={updateBranch} member={editing} close={() => setEditing(null)} />}
      {renewing && <RenewDialog branch={branch} updateBranch={updateBranch} member={renewing} close={() => setRenewing(null)} />}
      {history && <MemberHistory branch={branch} member={history} close={() => setHistory(null)} />}
    </>
  );
}

function Plans({ branch, updateBranch }: Workspace) {
  const [editing, setEditing] = useState<Plan | null>(null);
  const [error, setError] = useState("");
  const save = (event: FormEvent) => {
    event.preventDefault();
    if (!editing) return;
    if (!editing.name.trim()) return setError("نام پلن را وارد کنید.");
    if (![editing.days, editing.sessions, editing.price].every((value) => Number.isSafeInteger(value) && value >= 0)) return setError("مقادیر پلن باید اعداد صحیح و غیر منفی باشند.");
    if (editing.days <= 0 || editing.sessions <= 0) return setError("مدت اعتبار و تعداد جلسه باید مثبت باشند.");
    const savedPlan = { ...editing, name: editing.name.trim() };
    updateBranch({ plans: savedPlan.id ? branch.plans.map((plan) => plan.id === savedPlan.id ? savedPlan : plan) : [...branch.plans, { ...savedPlan, id: nextId(branch.plans) }] }, "پلن ذخیره شد.");
    setEditing(null);
  };
  const numeric = (key: "days" | "sessions" | "price", value: string) => {
    if (!editing || !/^\d*$/.test(digits(value))) return;
    setEditing({ ...editing, [key]: Number(digits(value)) });
  };
  return (
    <>
      <div className="table-controls"><Heading title="پلن‌های عضویت" icon={UsersRound} description="مدت اعتبار، تعداد جلسه و مبلغ هر پلن را مشخص کنید." /><AddButton label="پلن جدید" open={() => { setError(""); setEditing({ id: 0, name: "", days: 30, sessions: 16, price: 0, active: true }); }} /></div>
      <Table columns={["نام پلن", "اعتبار", "جلسه", "مبلغ", "وضعیت", "اعضا", "عملیات"]} rows={branch.plans.map((plan) => [plan.name, `${fa(plan.days)} روز`, fa(plan.sessions), money(plan.price), <StatusBadge label={plan.active ? "فعال" : "غیرفعال"} color={plan.active ? "var(--success)" : "var(--muted)"} />, fa(branch.members.filter((member) => !member.isGuest && member.plan === plan.id).length), <button className="row-button" onClick={() => { setError(""); setEditing(plan); }}><Edit3 size={16} /> ویرایش</button>])} />
      {editing && <Dialog title={editing.id ? "ویرایش پلن" : "پلن جدید"} close={() => setEditing(null)}><form onSubmit={save} className="space-y-4">
        <TextField label="نام پلن" value={editing.name} onChange={(name) => setEditing({ ...editing, name })} />
        <div className="grid grid-cols-2 gap-3"><TextField label="مدت اعتبار (روز)" numeric value={String(editing.days)} onChange={(value) => numeric("days", value)} /><TextField label="تعداد جلسه" numeric value={String(editing.sessions)} onChange={(value) => numeric("sessions", value)} /></div>
        <TextField label="مبلغ (تومان)" numeric value={String(editing.price)} onChange={(value) => numeric("price", value)} />
        <label className="switch-line">پلن فعال<input type="checkbox" role="switch" checked={editing.active} onChange={(event) => setEditing({ ...editing, active: event.target.checked })} /></label>
        {error && <p className="field-error" role="alert">{error}</p>}<Actions cancel={() => setEditing(null)} />
      </form></Dialog>}
    </>
  );
}

function Finance({ branch, updateBranch }: Workspace) {
  const [open, setOpen] = useState(false);
  const [label, setLabel] = useState("");
  const [cost, setCost] = useState("");
  const [income, setIncome] = useState(true);
  const [error, setError] = useState("");
  const records = financialRecords(branch);
  const stats = revenueStats(branch);
  const debt = branch.members.filter((member) => !member.isGuest).reduce((sum, member) => sum + member.debt, 0);
  const balance = records.reduce((sum, record) => sum + record.amount, 0);
  const save = (event: FormEvent) => {
    event.preventDefault();
    const amount = Math.abs(Number(digits(cost)) || 0) * (income ? 1 : -1);
    if (!Number.isSafeInteger(amount)) return setError("مبلغ باید عدد صحیح و در محدوده معتبر باشد.");
    if (!label.trim() || !amount) return setError("شرح و مبلغ معتبر وارد کنید.");
    const entry: Entry = { id: nextId(branch.entries), label: label.trim(), amount, time: Date.now() };
    updateBranch({ entries: [entry, ...branch.entries] }, "تراکنش ثبت شد.");
    setOpen(false); setLabel(""); setCost(""); setError("");
  };
  return (
    <>
      <Heading title="حساب و کتاب" icon={Wallet} description="درآمد، تخفیف، بدهی و تراکنش‌های باشگاه را ببینید." />
      <KpiGrid items={[
        { label: "درآمد امروز", value: money(stats.today) },
        { label: "درآمد این ماه", value: money(stats.month), note: stats.discountsMonth ? `تخفیف: ${money(stats.discountsMonth)}` : undefined },
        { label: "پیش‌بینی پایان ماه", value: money(Math.round(stats.projection)) },
        { label: "بدهی معوق", value: money(debt) },
      ]} />
      <div className="finance-charts">
        <BarChart title="درآمد ۶ ماه اخیر" labels={stats.months.map((month) => month.label)} values={stats.months.map((month) => month.value)} unit={1_000_000} />
        <BarChart title="سهم پلن‌ها از درآمد این ماه" labels={stats.plans.map(([name]) => name)} values={stats.plans.map(([, value]) => value)} unit={1_000_000} />
        <LineChart title="درآمد تجمعی این ماه در برابر ماه قبل" current={stats.current} previous={stats.previous} length={stats.monthLength} />
      </div>
      <div className="table-controls"><h3>مانده: <bdi className="accent">{money(balance)}</bdi></h3><AddButton label="تراکنش جدید" open={() => { setOpen(true); setError(""); }} /></div>
      <Table
        columns={["تاریخ", "نام / شرح", "پلن / نوع", "مبلغ", "تخفیف"]}
        rows={records.slice(0, 50).map((record) => {
          const member = record.member === null ? null : branch.members.find((row) => row.id === record.member);
          return [
            localDate(record.time),
            member?.name ?? record.label,
            record.source === "payment" ? record.plan : record.amount >= 0 ? "درآمد دستی" : "هزینه",
            money(Math.abs(record.amount)),
            record.discount ? money(record.discount) : "—",
          ];
        })}
      />
      {open && <Dialog title="ثبت تراکنش" close={() => setOpen(false)}><form onSubmit={save} className="space-y-4">
        <div className="grid grid-cols-2 gap-3">{[true, false].map((item) => <button key={String(item)} type="button" className={`btn ${income === item ? "primary" : "secondary"}`} onClick={() => setIncome(item)}>{item ? "درآمد" : "هزینه"}</button>)}</div>
        <TextField label="شرح تراکنش" value={label} onChange={setLabel} /><TextField label="مبلغ (تومان)" numeric value={cost} onChange={setCost} />{error && <p className="field-error" role="alert">{error}</p>}<Actions cancel={() => setOpen(false)} submit="ثبت تراکنش" />
      </form></Dialog>}
    </>
  );
}

function TrafficReport({ branch }: Workspace) {
  const [startText, setStartText] = useState(formatJalali(new Date(Date.now() - 29 * DAY), true));
  const [endText, setEndText] = useState(formatJalali(new Date(), true));
  const [error, setError] = useState("");
  const [range, setRange] = useState<[number, number]>(() => {
    const end = startOfDay() + DAY;
    return [end - 30 * DAY, end];
  });
  const apply = (event: FormEvent) => {
    event.preventDefault();
    try {
      const start = parseJalaliDate(startText);
      const end = parseJalaliDate(endText);
      if (start > end) throw Error("تاریخ شروع نمی‌تواند بعد از تاریخ پایان باشد");
      setRange([start.getTime(), startOfDay(end.getTime()) + DAY]);
      setError("");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "تاریخ معتبر نیست."); }
  };
  const rows = visitsBetween(branch, range[0], range[1]);
  const kindLabel = (kind: string) => kind === "in" ? "ورود" : kind === "out" ? "خروج" : "رد شد";
  return (
    <>
      <div className="table-controls"><Heading title="گزارش تردد" icon={History} description="همه ورود، خروج و ردشده‌ها در بازه انتخابی" /><span className="status-pill">تعداد رکورد: {fa(rows.length)}</span></div>
      <form className="date-range" onSubmit={apply}><JalaliDateField label="از تاریخ (شمسی)" value={startText} onChange={setStartText} /><JalaliDateField label="تا تاریخ (شمسی)" value={endText} onChange={setEndText} /><button className="btn primary" type="submit">نمایش</button><button className="btn secondary" type="button" disabled={!rows.length} onClick={() => downloadCsv("gym-traffic.csv", ["تاریخ", "ساعت", "نام", "شماره کارت", "نوع"], rows.map((visit) => [formatJalali(new Date(visit.at)), csvTime(visit.at), visit.name + (visit.guest ? " (مهمان)" : ""), visit.cardId ?? "", kindLabel(visit.kind)]))}><Download size={18} /> خروجی CSV</button></form>
      {error && <p className="field-error" role="alert">{error}</p>}
      <Table columns={["تاریخ", "ساعت", "نام", "شماره کارت", "نوع تردد"]} rows={rows.map((visit) => [localDate(visit.at), localTime(visit.at), visit.name + (visit.guest ? " (مهمان)" : ""), visit.cardId || "—", kindLabel(visit.kind)])} />
    </>
  );
}

function Reports({ branch }: Workspace) {
  const [period, setPeriod] = useState("30");
  const [mode, setMode] = useState("frequent");
  const now = Date.now();
  const today = startOfDay(now);
  const start = period === "today" ? today : period === "month" ? startOfJalaliMonth(new Date(now)).getTime() : today - (Number(period) - 1) * DAY;
  const end = today + DAY;
  const days = Math.max(1, Math.round((today - start) / DAY) + 1);
  const stats = visitStats(branch, start, end, days);
  const last = lastVisits(branch);
  const frequent = [...stats.perMember.entries()].sort((a, b) => b[1].count - a[1].count);
  const absent = absentMembers(branch, now);
  const rows: TableRow[] = mode === "frequent"
    ? frequent.map(([id, item]) => [item.name, fa(item.count), localDateTime(item.last), fa(branch.members.find((member) => member.id === id)?.sessionsLeft ?? 0)])
    : absent.map((member) => [member.name, localDate(last.get(member.id) ?? 0), fa(Math.floor((today - startOfDay(last.get(member.id) ?? 0)) / DAY)), fa(member.sessionsLeft)]);
  const exportMembers = () => downloadCsv("gym-members.csv", ["نام", "تلفن", "شماره کارت", "مراجعه در بازه", "آخرین مراجعه", "جلسه باقی‌مانده", "وضعیت"], branch.members.filter((member) => !member.isGuest).map((member) => [
    member.name,
    member.phone,
    member.cardId,
    stats.perMember.get(member.id)?.count ?? 0,
    last.has(member.id) ? formatJalali(new Date(last.get(member.id)!)) : "",
    member.sessionsLeft,
    statusOf(member).label,
  ]));
  return (
    <>
      <div className="table-controls"><Heading title="گزارش‌ها" icon={ChartColumn} description="آمار مراجعه، شلوغی و اعضای کم‌کار" /><div className="flex gap-3 flex-wrap"><select className="simple-select" aria-label="بازه گزارش" value={period} onChange={(event) => setPeriod(event.target.value)}><option value="today">امروز</option><option value="7">۷ روز اخیر</option><option value="30">۳۰ روز اخیر</option><option value="90">۹۰ روز اخیر</option><option value="month">این ماه</option></select><button className="btn secondary" onClick={() => downloadCsv("gym-visits-report.csv", ["تاریخ", "ساعت", "نام", "شماره کارت", "نوع"], visitsBetween(branch, start, end).map((visit) => [formatJalali(new Date(visit.at)), csvTime(visit.at), visit.name + (visit.guest ? " (مهمان)" : ""), visit.cardId ?? "", visit.kind === "in" ? "ورود" : visit.kind === "out" ? "خروج" : "رد شد"]))}><Download size={18} /> خروجی تردد</button><button className="btn secondary" onClick={exportMembers}><Download size={18} /> خروجی اعضا</button></div></div>
      <KpiGrid items={[
        { label: "مراجعه در این بازه", value: fa(stats.total), note: `${fa(stats.guests)} مهمان` },
        { label: "اعضای متمایز", value: fa(stats.unique), note: `از ${fa(branch.members.filter((member) => !member.isGuest).length)} عضو ثبت‌شده` },
        { label: "میانگین روزانه", value: fa(Math.round(stats.perDay * 10) / 10), note: "هر عضو در هر روز یک بار شمرده می‌شود" },
        { label: "میانگین مدت حضور", value: stats.stay.all[0] === null ? "—" : `${fa(Math.round(stats.stay.all[0]))} دقیقه`, note: stats.stay.all[1] ? `${fa(stats.stay.all[1])} خروج ثبت‌شده` : "هنوز خروجی ثبت نشده" },
        { label: "شلوغ‌ترین ساعت", value: stats.peakHour === null ? "—" : `${fa(stats.peakHour)} تا ${fa(stats.peakHour + 1)}`, note: stats.peakHour === null ? undefined : `${fa(stats.hours[stats.peakHour])} مراجعه` },
      ]} />
      <div className="finance-charts"><BarChart title="ساعات شلوغی (ساعت ورود)" labels={Array.from({ length: 24 }, (_, hour) => fa(hour))} values={stats.hours} highlight={stats.peakHour} /><BarChart title="مراجعه به تفکیک روز هفته" labels={[...WEEKDAYS]} values={stats.weekdays} highlight={stats.peakDay} /></div>
      <div className="table-controls"><select className="simple-select" aria-label="نوع جدول گزارش" value={mode} onChange={(event) => setMode(event.target.value)}><option value="frequent">پرمراجعه‌ترین اعضا</option><option value="absent">غایب‌ها (بیش از ۱۴ روز)</option></select></div>
      <Table columns={mode === "frequent" ? ["نام", "تعداد مراجعه", "آخرین مراجعه", "جلسه مانده"] : ["نام", "آخرین مراجعه", "روز غیبت", "جلسه مانده"]} rows={rows} />
    </>
  );
}

export function Management({ page, workspace }: { page: Exclude<Page, "settings">; workspace: Workspace }) {
  return (
    <section className="panel management page-in">
      {page === "dashboard" && <Summary {...workspace} />}
      {page === "reception" && <Reception {...workspace} />}
      {(page === "members") && <Members {...workspace} />}
      {page === "plans" && <Plans {...workspace} />}
      {page === "finance" && <Finance {...workspace} />}
      {page === "visits" && <TrafficReport {...workspace} />}
      {page === "reports" && <Reports {...workspace} />}
    </section>
  );
}
