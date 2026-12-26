import { useEffect, useState, type FormEvent } from "react";
import { DoorOpen, LogIn, LogOut, ScanLine, UserRoundPlus } from "lucide-react";
import { DAY, digits, fa, localTime, money, startOfDay, type Workspace } from "./club";
import { checkOut, insideMembers, registerGuest, scanCard, statusOf, type ScanResult } from "./gym";
import { Actions, Dialog, Heading, TextField } from "./UI";
import { KpiGrid } from "./widgets";

const kindLabels = { in: "ورود", out: "خروج", denied: "رد شد" } as const;
const kindColors = { in: "var(--success)", out: "var(--info)", denied: "var(--muted)" } as const;

export function Reception({ branch, updateBranch, notify }: Workspace) {
  const [code, setCode] = useState("");
  const [result, setResult] = useState<ScanResult | null>(null);
  const [guestOpen, setGuestOpen] = useState(false);
  const [guestName, setGuestName] = useState("");
  const [guestPhone, setGuestPhone] = useState("");
  const [guestAmount, setGuestAmount] = useState(String(branch.fee));
  const [error, setError] = useState("");
  const [now, setNow] = useState(Date.now());
  const inside = insideMembers(branch, now);
  const today = startOfDay(now);
  const entered = new Set(branch.visits.filter((visit) => visit.kind === "in" && startOfDay(visit.at) === today && visit.member !== null).map((visit) => visit.member)).size;
  const denied = branch.visits.filter((visit) => visit.kind === "denied" && startOfDay(visit.at) === today).length;

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  useEffect(() => {
    if (!result) return;
    const timer = window.setTimeout(() => setResult(null), branch.resetSeconds * 1000);
    return () => window.clearTimeout(timer);
  }, [result, branch.resetSeconds]);

  const scan = (event: FormEvent) => {
    event.preventDefault();
    if (!code.trim()) return;
    const scanned = scanCard(branch, code, Date.now());
    updateBranch(scanned.branch, scanned.message);
    setResult(scanned);
    setCode("");
    setError("");
  };
  const openGuest = () => {
    setGuestName("");
    setGuestPhone("");
    setGuestAmount(String(branch.fee));
    setError("");
    setGuestOpen(true);
  };
  const submitGuest = (event: FormEvent) => {
    event.preventDefault();
    try {
      const amount = Number(digits(guestAmount));
      if (!Number.isSafeInteger(amount) || amount < 0) throw Error("مبلغ مهمان باید عدد صحیح و غیر منفی باشد.");
      const registered = registerGuest(branch, guestName, guestPhone, amount);
      updateBranch(registered.branch, "ورود مهمان ثبت شد.");
      setResult({ branch: registered.branch, state: "ok", message: "ورود مهمان ثبت شد", member: registered.guest, visit: registered.visit });
      setGuestOpen(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "ثبت ورود مهمان انجام نشد.");
    }
  };
  const planName = result?.member && !result.member.isGuest
    ? branch.plans.find((plan) => plan.id === result.member?.plan)?.name ?? "—"
    : "مهمان";
  const monthNow = new Date(now);
  const remainingDays = result?.member ? Math.round((result.member.expires - now) / DAY) : 0;
  const monthlyVisits = result?.member
    ? branch.visits.filter((visit) => {
        const date = new Date(visit.at);
        return visit.member === result.member?.id && visit.kind === "in" && date.getFullYear() === monthNow.getFullYear() && date.getMonth() === monthNow.getMonth();
      }).length
    : 0;

  return (
    <section className="reception-page">
      <Heading title="پذیرش" description="کارت را اسکن کنید یا کد عضویت را وارد کنید؛ ورود و خروج با همان کد ثبت می‌شود." icon={DoorOpen} />
      <div className="reception-statusbar">
        <span className="status-pill">حاضر در سالن: {fa(inside.length)} نفر</span>
        <span className="status-pill">{new Date(now).toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false })}</span>
      </div>
      <KpiGrid items={[
        { label: "حاضر در سالن", value: fa(inside.length) },
        { label: "ورود امروز", value: fa(entered) },
        { label: "ردشده امروز", value: fa(denied) },
      ]} />
      <form className="scan-form" onSubmit={scan}>
        <label className="text-field">
          <span className="field-label">کد یا شماره کارت</span>
          <div className="scan-input">
            <ScanLine size={23} />
            <input
              autoFocus
              dir="ltr"
              value={code}
              onChange={(event) => setCode(event.target.value)}
              placeholder="مثلاً 11000"
              aria-label="کد یا شماره کارت"
            />
            <button className="btn primary" type="submit" disabled={!code.trim()}><LogIn size={18} /> ثبت تردد</button>
          </div>
        </label>
      </form>
      <div className={`reception-banner ${result?.state ?? "idle"}`} role="status">
        {result ? result.message : "منتظر اسکن کارت..."}
        {result && <small>{localTime(result.visit.at)}</small>}
      </div>
      <div className="reception-grid">
        <div className="panel member-preview">
          {result?.member ? (
            <>
              <div className="member-preview-head">
                <div className="member-avatar">
                  {result.member.photo ? <img src={result.member.photo} alt="" /> : (result.member.name.trim().charAt(0) || "؟")}
                </div>
                <div><h3>{result.member.name}</h3><p className="muted">کد کارت: <bdi>{result.member.cardId || "—"}</bdi></p></div>
                <span className="status-badge" style={{ color: statusOf(result.member).color, borderColor: statusOf(result.member).color }}>{statusOf(result.member).label}</span>
              </div>
              <div className="member-facts">
                <div><span>پلن</span><strong>{planName}</strong></div>
                <div><span>روز باقی‌مانده</span><strong>{remainingDays >= 0 ? fa(remainingDays) : "منقضی شده"}</strong></div>
                <div><span>جلسه مانده</span><strong>{fa(result.member.sessionsLeft)}</strong></div>
                <div><span>مراجعه این ماه</span><strong>{fa(monthlyVisits)}</strong></div>
                <div><span>بدهی</span><strong>{result.member.debt ? money(result.member.debt) : "ندارد"}</strong></div>
              </div>
            </>
          ) : (
            <div className="empty-member"><ScanLine size={42} /><p>اطلاعات عضو پس از اسکن کارت نمایش داده می‌شود.</p></div>
          )}
        </div>
        <div className="panel reception-log">
          <div className="log-heading"><h3>آخرین تردد</h3><span className="muted">{fa(inside.length)} حاضر</span></div>
          <div className="log-list">
            {[...branch.visits].sort((a, b) => b.at - a.at).slice(0, 12).map((visit) => (
              <div className="log-row" key={visit.id}>
                <i style={{ background: kindColors[visit.kind] }} />
                <span>{visit.name}{visit.guest ? " (مهمان)" : ""}</span>
                <b style={{ color: kindColors[visit.kind] }}>{kindLabels[visit.kind]}</b>
                <small>{localTime(visit.at)}</small>
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="reception-actions">
        <button className="btn secondary" onClick={openGuest} disabled={!branch.allowGuests}><UserRoundPlus size={18} /> ثبت ورود مهمان</button>
        <button className="btn secondary" onClick={() => notify("دروازه به‌صورت دستی باز شد (شبیه‌سازی).")}><DoorOpen size={18} /> باز کردن دستی گیت</button>
      </div>
      {inside.length > 0 && (
        <div className="panel inside-list">
          <h3>حاضرین فعلی</h3>
          {inside.map(({ member, visit }) => (
            <div className="inside-row" key={member.id}>
              <span>{member.name}{member.isGuest ? " (مهمان)" : ""}</span>
              <small>ورود {localTime(visit.at)}</small>
              <button className="row-button" onClick={() => updateBranch(checkOut(branch, member.id), "خروج ثبت شد.")}><LogOut size={16} /> ثبت خروج</button>
            </div>
          ))}
        </div>
      )}
      {guestOpen && (
        <Dialog title="پذیرش مهمان" close={() => setGuestOpen(false)}>
          <form onSubmit={submitGuest} className="space-y-4">
            <TextField label="نام مهمان (اختیاری)" optional value={guestName} onChange={setGuestName} />
            <TextField label="شماره تلفن (اختیاری)" optional numeric maxLength={11} value={guestPhone} onChange={setGuestPhone} />
            <TextField label="مبلغ دریافتی (تومان)" numeric value={guestAmount} onChange={setGuestAmount} />
            <p className="muted text-sm">اگر شماره تلفن بدهید، ورودهای بعدی همان مهمان بازیابی می‌شود.</p>
            {error && <p className="field-error" role="alert">{error}</p>}
            <Actions cancel={() => setGuestOpen(false)} submit="ثبت ورود" />
          </form>
        </Dialog>
      )}
    </section>
  );
}
