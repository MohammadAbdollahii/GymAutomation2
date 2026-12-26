import { useEffect, useRef, useState, type FormEvent } from "react";
import { Database, Download, Dumbbell, Image, Trash2, Upload, UsersRound } from "lucide-react";
import { Actions, Dialog, Heading, TextField } from "./UI";
import {
  clubKey,
  digits,
  downloadFile,
  fa,
  localDateTime,
  readBackup,
  type Club,
  type Tab,
  type Workspace,
} from "./club";
import { sectionNames, verifyPassword } from "./password";

function imageData(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

function ClubSettings({ club, updateClub }: Workspace) {
  const [name, setName] = useState(club.name);
  const [phone, setPhone] = useState(club.phone);
  const [address, setAddress] = useState(club.address);
  const [logo, setLogo] = useState(club.logo ?? "");
  const [error, setError] = useState("");
  const file = useRef<HTMLInputElement>(null);

  const chooseLogo = async (selected?: File) => {
    if (!selected) return;
    setError("");
    if (!selected.type.startsWith("image/")) return setError("فایل انتخاب‌شده تصویر نیست.");
    if (selected.size > 1_000_000) return setError("حجم لوگو نباید بیشتر از ۱ مگابایت باشد.");
    try {
      setLogo(await imageData(selected));
    } catch {
      setError("خواندن تصویر انجام نشد.");
    }
  };

  return (
    <form
      className="panel prefs page-in"
      onSubmit={(event) => {
        event.preventDefault();
        if (!name.trim()) return setError("نام باشگاه را وارد کنید.");
        updateClub({ name: name.trim(), phone: digits(phone), address: address.trim(), logo: logo || undefined });
        setError("");
      }}
    >
      <Heading title="اطلاعات باشگاه" description="اطلاعات تماس و لوگوی باشگاه برای هر دو بخش یکسان است." icon={Dumbbell} />
      <div className="grid gap-5 sm:grid-cols-2">
        <TextField label="نام باشگاه" value={name} onChange={setName} />
        <TextField label="شماره تماس" value={phone} onChange={setPhone} numeric maxLength={15} />
        <div className="sm:col-span-2">
          <TextField label="نشانی" value={address} onChange={setAddress} maxLength={250} />
        </div>
      </div>
      <div className="logo-settings">
        <div className="logo-preview">
          {logo ? <img src={logo} alt="پیش‌نمایش لوگوی باشگاه" /> : <Dumbbell size={42} />}
        </div>
        <div>
          <h3>لوگوی باشگاه</h3>
          <p className="muted text-sm">PNG، JPG یا WebP؛ برای نمایش بهتر، تصویری با پس‌زمینه شفاف انتخاب کنید.</p>
          <input ref={file} type="file" className="hidden" accept="image/png,image/jpeg,image/webp" onChange={(event) => chooseLogo(event.target.files?.[0])} />
          <div className="settings-button-row">
            <button type="button" className="btn secondary" onClick={() => file.current?.click()}><Image size={18} /> انتخاب لوگو</button>
            <button type="button" className="btn secondary" onClick={() => setLogo("")} disabled={!logo}>لوگوی پیش‌فرض</button>
          </div>
        </div>
      </div>
      {error && <p className="field-error" role="alert">{error}</p>}
      <Actions
        cancel={() => {
          setName(club.name);
          setPhone(club.phone);
          setAddress(club.address);
          setLogo(club.logo ?? "");
          setError("");
        }}
      />
    </form>
  );
}

function GuestSettings({ department, branch, updateBranch }: Workspace) {
  const [enabled, setEnabled] = useState(branch.allowGuests);
  const [fee, setFee] = useState(String(branch.fee));
  const [guestHours, setGuestHours] = useState(String(branch.guestHours));
  const [resetSeconds, setResetSeconds] = useState(String(branch.resetSeconds));
  const [debtLimit, setDebtLimit] = useState(String(branch.debtLimit));
  const [error, setError] = useState("");

  const save = (event: FormEvent) => {
    event.preventDefault();
    const values = [fee, guestHours, resetSeconds, debtLimit].map((value) => Number(digits(value)));
    if (values.some((value) => !Number.isSafeInteger(value) || value < 0)) return setError("مقادیر باید عدد صحیح و غیر منفی باشند.");
    const [guestFee, hours, seconds, limit] = values;
    if (hours < 1 || hours > 12) return setError("مدت حضور مهمان باید بین ۱ تا ۱۲ ساعت باشد.");
    if (seconds < 3 || seconds > 60) return setError("مدت نمایش کارت باید بین ۳ تا ۶۰ ثانیه باشد.");
    updateBranch({ allowGuests: enabled, fee: guestFee, guestHours: hours, resetSeconds: seconds, debtLimit: limit });
    setError("");
  };

  return (
    <form className="panel prefs page-in" onSubmit={save}>
      <Heading title="پذیرش و مهمان" description={`قوانین پذیرش ${sectionNames[department]} را مشخص کنید.`} icon={UsersRound} />
      <label className="switch-line">
        <span>امکان ثبت ورود مهمان بدون عضویت</span>
        <input type="checkbox" role="switch" checked={enabled} onChange={(event) => setEnabled(event.target.checked)} />
      </label>
      <div className="grid gap-5 sm:grid-cols-2">
        <TextField numeric label="هزینه هر جلسه مهمان (تومان)" value={fee} onChange={setFee} maxLength={12} />
        <TextField numeric label="مدت حضور مهمان (ساعت)" value={guestHours} onChange={setGuestHours} maxLength={2} />
        <TextField numeric label="مدت نمایش اطلاعات کارت (ثانیه)" value={resetSeconds} onChange={setResetSeconds} maxLength={2} />
        <TextField numeric label="سقف بدهی مجاز برای ورود (تومان)" value={debtLimit} onChange={setDebtLimit} maxLength={12} />
      </div>
      <p className="muted text-sm">مهمان کارت ندارد و بعد از مدت تعیین‌شده دیگر «حاضر در سالن» حساب نمی‌شود. اگر سقف بدهی صفر باشد، فقط اعضای بدون بدهی می‌توانند وارد شوند.</p>
      {error && <p className="field-error" role="alert">{error}</p>}
      <Actions
        cancel={() => {
          setEnabled(branch.allowGuests);
          setFee(String(branch.fee));
          setGuestHours(String(branch.guestHours));
          setResetSeconds(String(branch.resetSeconds));
          setDebtLimit(String(branch.debtLimit));
          setError("");
        }}
      />
    </form>
  );
}

function backupName() {
  return `Padra-${new Date().toISOString().slice(0, 10)}.json`;
}

function Backup({ club, branch, department, updateClub, updateBranch }: Workspace) {
  const [imported, setImported] = useState<Club | null>(null);
  const [error, setError] = useState("");
  const [resetOpen, setResetOpen] = useState(false);
  const [confirmName, setConfirmName] = useState("");
  const [pin, setPin] = useState("");
  const [resetError, setResetError] = useState("");
  const [resetBusy, setResetBusy] = useState(false);
  const [resetFailures, setResetFailures] = useState(0);
  const [resetLocked, setResetLocked] = useState(false);
  const resetLockTimer = useRef<number | undefined>(undefined);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => () => window.clearTimeout(resetLockTimer.current), []);
  const counts = {
    members: branch.members.filter((member) => !member.isGuest).length,
    guests: branch.members.filter((member) => member.isGuest).length,
    visits: branch.visits.length,
    payments: branch.payments.length,
  };

  const download = (message: string) => {
    downloadFile(backupName(), JSON.stringify(club, null, 2), "application/json");
    updateBranch({ lastBackup: Date.now() }, message);
  };

  useEffect(() => {
    const automatic = () => {
      if (club.men.autoBackup || club.women.autoBackup) {
        downloadFile(backupName(), JSON.stringify(club, null, 2), "application/json");
      }
    };
    window.addEventListener("beforeunload", automatic);
    return () => window.removeEventListener("beforeunload", automatic);
  }, [club]);

  const registerResetFailure = () => {
    const next = resetFailures + 1;
    setResetFailures(next);
    if (next >= 5) {
      setResetLocked(true);
      setResetError("تعداد تلاش‌ها زیاد بود. ۳۰ ثانیه صبر کنید.");
      resetLockTimer.current = window.setTimeout(() => {
        setResetLocked(false);
        setResetFailures(0);
        setResetError("");
      }, 30_000);
    } else {
      setResetError("رمز حساب و کتاب درست نیست.");
    }
  };

  const reset = async (event: FormEvent) => {
    event.preventDefault();
    if (resetLocked || resetBusy) return;
    if (confirmName.trim() !== sectionNames[department]) return setResetError(`نام بخش را دقیقاً «${sectionNames[department]}» بنویسید.`);
    if (!pin) return setResetError("رمز حساب و کتاب را وارد کنید.");
    setResetBusy(true);
    try {
      if (!(await verifyPassword("accounts", pin))) {
        registerResetFailure();
        return;
      }
      // Keep a safety copy before deleting this section's operational data.
      downloadFile(`Padra-before-reset-${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(club, null, 2), "application/json");
      updateBranch({ members: [], visits: [], entries: [], payments: [], adjustments: [], lastReset: Date.now() }, "اطلاعات این بخش پاک شد؛ پلن‌ها و تنظیمات باقی ماندند.");
      setResetOpen(false);
      setConfirmName("");
      setPin("");
      setResetError("");
      setResetFailures(0);
      setResetLocked(false);
    } catch {
      setResetError("بررسی رمز انجام نشد؛ دوباره تلاش کنید.");
    } finally {
      setResetBusy(false);
    }
  };

  return (
    <section className="panel prefs page-in">
      <Heading title="پشتیبان و داده‌ها" description="نسخه پشتیبان شامل اطلاعات هر دو بخش است و رمزهای عبور را در بر نمی‌گیرد." icon={Database} />
      <div className="backup-row">
        <div>
          <h3>تهیه نسخه پشتیبان</h3>
          <p>فایل JSON را در محل امن نگه دارید؛ یک کپی روی فلش یا فضای ابری هم داشته باشید.</p>
        </div>
        <button className="btn primary" onClick={() => download("نسخه پشتیبان آماده شد.")}><Download size={18} /> دریافت فایل</button>
      </div>
      <label className="switch-line backup-setting">
        <span>پشتیبان‌گیری خودکار هنگام بستن برنامه</span>
        <input type="checkbox" role="switch" checked={branch.autoBackup} onChange={(event) => updateBranch({ autoBackup: event.target.checked })} />
      </label>
      <p className="muted text-sm">آخرین پشتیبان: {branch.lastBackup ? localDateTime(branch.lastBackup) : "هنوز پشتیبانی گرفته نشده است"}</p>
      <div className="backup-row">
        <div>
          <h3>بازیابی اطلاعات</h3>
          <p>یک فایل JSON پشتیبان انتخاب کنید. قبل از جایگزینی، نسخه فعلی هم دانلود می‌شود.</p>
        </div>
        <input
          type="file"
          className="hidden"
          ref={input}
          accept=".json,application/json"
          onChange={async (event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (!file) return;
            setError("");
            try {
              if (file.size > 4_000_000) throw Error();
              setImported(readBackup(await file.text()));
            } catch {
              setError("فایل پشتیبان معتبر نیست یا حجم آن بیشتر از ۴ مگابایت است.");
            }
          }}
        />
        <button className="btn secondary" onClick={() => input.current?.click()}><Upload size={18} /> انتخاب فایل</button>
      </div>
      {error && <p className="field-error" role="alert">{error}</p>}
      <div className="data-location">
        <h3>محل ذخیره اطلاعات</h3>
        <p className="muted text-sm">داده‌های این پیش‌نمایش در localStorage مرورگر و با کلید <bdi>{clubKey}</bdi> ذخیره می‌شوند. داده‌های نسخه قبلی React هنگام باز شدن برنامه به‌صورت خودکار تبدیل می‌شوند. رمزها جداگانه و خارج از فایل پشتیبان نگه داشته می‌شوند.</p>
      </div>
      <div className="backup-row reset-row">
        <div>
          <h3>پاک‌سازی اطلاعات این بخش</h3>
          <p className="muted text-sm">{sectionNames[department]}: {fa(counts.members)} عضو، {fa(counts.guests)} مهمان، {fa(counts.visits)} تردد و {fa(counts.payments)} پرداخت. پلن‌ها، تنظیمات، لوگو و رمزها باقی می‌مانند.</p>
          <p className="muted text-sm">آخرین پاک‌سازی: {branch.lastReset ? localDateTime(branch.lastReset) : "هنوز پاک‌سازی نشده است"}</p>
        </div>
        <button className="btn danger" disabled={resetLocked} onClick={() => { setResetOpen(true); setResetError(""); }}><Trash2 size={18} /> {resetLocked ? "۳۰ ثانیه صبر کنید" : "پاک‌سازی اطلاعات"}</button>
      </div>
      {imported && (
        <Dialog title="بازیابی نسخه پشتیبان" close={() => setImported(null)}>
          <p className="muted leading-8">اطلاعات فعلی با اطلاعات «{imported.name}» جایگزین می‌شود. ادامه می‌دهید؟</p>
          <div className="actions">
            <button
              className="btn primary"
              onClick={() => {
                downloadFile(`Padra-before-restore-${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(club, null, 2), "application/json");
                updateClub(imported, "اطلاعات بازیابی شد.");
                setImported(null);
              }}
            >بازیابی اطلاعات</button>
            <button className="btn secondary" onClick={() => setImported(null)}>انصراف</button>
          </div>
        </Dialog>
      )}
      {resetOpen && (
        <Dialog title={`پاک‌سازی ${sectionNames[department]}`} close={() => !resetBusy && setResetOpen(false)}>
          <form onSubmit={reset} className="space-y-4">
            <p className="field-error">این عملیات قابل برگشت نیست؛ اعضا، مهمان‌ها، تردد، پرداخت‌ها و تراکنش‌های این بخش پاک می‌شوند.</p>
            <TextField label={`نام بخش: ${sectionNames[department]}`} value={confirmName} onChange={setConfirmName} />
            <TextField label="رمز حساب و کتاب" password value={pin} onChange={setPin} />
            {resetError && <p className="field-error" role="alert">{resetError}</p>}
            <Actions cancel={() => setResetOpen(false)} submit="پاک‌سازی اطلاعات" />
          </form>
        </Dialog>
      )}
    </section>
  );
}

export function Preferences({ tab, workspace }: { tab: Exclude<Tab, "security">; workspace: Workspace }) {
  const Page = { club: ClubSettings, guests: GuestSettings, backup: Backup }[tab];
  return <Page {...workspace} />;
}
