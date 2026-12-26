import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import {
  Check,
  ChevronDown,
  CircleCheck,
  Copy,
  Eye,
  EyeOff,
  KeyRound,
  LockKeyhole,
  Mars,
  Save,
  Venus,
  Wallet,
  WandSparkles,
} from "lucide-react";
import shield from "../desktop/padra/assets/security.webp";
import {
  changePassword,
  createRecoveryCode,
  hasRecovery,
  requirements,
  sectionNames,
  suggestPassword,
  verifyPassword,
  type Department,
  type Section,
} from "./password";
import { Dialog } from "./UI";

const sections = [
  { id: "men", icon: Mars },
  { id: "women", icon: Venus },
  { id: "accounts", icon: Wallet },
] as const;

type PasswordFieldProps = {
  label: string;
  value: string;
  placeholder?: string;
  error?: string;
  current?: boolean;
  visible: boolean;
  generated?: boolean;
  onChange: (value: string) => void;
  onReveal: () => void;
  onSuggest?: () => void;
};

export function PasswordField({
  label,
  value,
  placeholder,
  error,
  current,
  visible,
  generated,
  onChange,
  onReveal,
  onSuggest,
}: PasswordFieldProps) {
  const id = useId();
  const field = useRef<HTMLInputElement>(null);
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    setCopied(false);
  }, [value]);
  const copyPassword = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      field.current?.select();
    }
  };
  return (
    <div className="password-field">
      <div className="flex items-center justify-between gap-2">
        <label className="field-label" htmlFor={id}>
          {label}
        </label>
        {onSuggest && (
          <button type="button" className="suggest-button" onClick={onSuggest}>
            <WandSparkles size={16} /> ساخت رمز قوی
          </button>
        )}
      </div>
      <div className={`password-input ${error ? "invalid" : ""}`}>
        <LockKeyhole size={19} className="input-lock" />
        <input
          ref={field}
          type={visible ? "text" : "password"}
          dir={value ? "ltr" : "rtl"}
          id={id}
          value={value}
          placeholder={placeholder ?? `${label} را وارد کنید`}
          autoComplete={current ? "current-password" : "new-password"}
          autoCapitalize="off"
          spellCheck={false}
          maxLength={128}
          aria-invalid={!!error}
          aria-describedby={error ? `${id}-error` : undefined}
          onChange={(event) => onChange(event.target.value)}
        />
        {generated && (
          <button
            type="button"
            className="input-action"
            aria-label="کپی رمز پیشنهادی"
            title="کپی رمز پیشنهادی"
            onClick={copyPassword}
          >
            {copied ? <Check className="accent" size={19} /> : <Copy size={18} />}
          </button>
        )}
        <button
          type="button"
          className="input-action"
          aria-label={`${visible ? "پنهان کردن" : "نمایش"} ${label}`}
          onClick={onReveal}
          aria-pressed={visible}
        >
          {visible ? <EyeOff size={20} /> : <Eye size={20} />}
        </button>
      </div>
      {error && (
        <p className="field-error" role="alert" id={`${id}-error`}>
          {error}
        </p>
      )}
    </div>
  );
}

const levels = ["وارد نشده", "ضعیف", "متوسط", "خوب", "قوی"];

function PasswordGuide({ password, invalid }: { password: string; invalid: boolean }) {
  const [expanded, setExpanded] = useState(false);
  useEffect(() => {
    if (invalid) setExpanded(true);
  }, [invalid]);
  const checks = requirements.map(({ test }) => test(password));
  const strength = password ? Math.max(1, checks.filter(Boolean).length) : 0;
  return (
    <aside className="password-guide panel" aria-label="راهنمای انتخاب رمز عبور">
      <div className="shield-art">
        <img src={shield} alt="" />
      </div>
      <div className="guide-body">
        <h3>شرایط رمز عبور</h3>
        <ul className="requirements" id="requirements" data-expanded={expanded}>
          {requirements.map(({ label }, i) => (
            <li key={label} className={checks[i] ? "valid" : ""}>
              <CircleCheck size={19} />
              <span>{label}</span>
              <span className="sr-only">{checks[i] ? "رعایت شده" : "رعایت نشده"}</span>
            </li>
          ))}
        </ul>
        <div className="strength" data-level={strength}>
          <div className="flex items-center gap-2" aria-live="polite">
            <strong>قدرت رمز عبور</strong>
            <span className="mr-auto">{levels[strength]}</span>
            <button
              type="button"
              aria-expanded={expanded}
              aria-controls="requirements"
              className="guide-toggle"
              aria-label="شرایط رمز عبور"
              onClick={() => setExpanded(!expanded)}
            >
              <ChevronDown size={18} />
            </button>
          </div>
          <div className="strength-bars" aria-hidden="true">
            {checks.map((_, i) => (
              <i key={i} className={i < strength ? "filled" : ""} />
            ))}
          </div>
        </div>
      </div>
    </aside>
  );
}

const fields = ["رمز عبور فعلی", "رمز عبور جدید", "تکرار رمز عبور جدید"];
const empty = ["", "", ""];
const hidden = [false, false, false];

function RecoverySettings({ section, notify }: { section: Section; notify: (text: string) => void }) {
  const [open, setOpen] = useState(false);
  const [exists, setExists] = useState(() => hasRecovery(section));
  const [pin, setPin] = useState("");
  const [visible, setVisible] = useState(false);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setExists(hasRecovery(section));
    setOpen(false);
    setCode("");
    setError("");
  }, [section]);

  const generate = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      if (!(await verifyPassword("accounts", pin))) {
        setError("رمز حساب و کتاب درست نیست.");
        return;
      }
      const fresh = await createRecoveryCode(section);
      setCode(fresh);
      setExists(true);
      setPin("");
      notify(`کلید بازیابی ${sectionNames[section]} ساخته شد.`);
    } catch {
      setError("ساخت کلید بازیابی انجام نشد.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel recovery-settings page-in">
      <div className="panel-heading">
        <div className="heading-icon"><KeyRound /></div>
        <div>
          <h2>کلید بازیابی رمز</h2>
          <p>اگر رمز {sectionNames[section]} را فراموش کردید، با این کلید رمز تازه بسازید؛ داده‌های باشگاه دست‌نخورده می‌مانند.</p>
        </div>
      </div>
      <div className="recovery-status">
        <span className="status-pill">{exists ? "کلید بازیابی ساخته شده است" : "هنوز کلید بازیابی ساخته نشده است"}</span>
        <button className="btn secondary" onClick={() => { setOpen(true); setCode(""); setError(""); }}>
          <KeyRound size={18} /> ساخت کلید بازیابی جدید
        </button>
      </div>
      {open && (
        <Dialog title={`بازیابی رمز ${sectionNames[section]}`} close={() => !busy && setOpen(false)}>
          {code ? (
            <div className="space-y-4">
              <p className="muted">این کلید فقط یک بار نمایش داده می‌شود. آن را یادداشت کنید؛ کلید قبلی باطل شد.</p>
              <div className="recovery-code" dir="ltr">{code}</div>
              <button className="btn primary w-full" onClick={() => setOpen(false)}>ذخیره کرده‌ام</button>
            </div>
          ) : (
            <form onSubmit={generate} className="space-y-4">
              <p className="muted text-sm">برای ساخت کلید جدید، رمز حساب و کتاب (مدیریت) لازم است.</p>
              <PasswordField
                label="رمز حساب و کتاب"
                current
                value={pin}
                visible={visible}
                error={error}
                onReveal={() => setVisible(!visible)}
                onChange={(value) => { setPin(value); setError(""); }}
              />
              <div className="actions">
                <button className="btn primary" type="submit" disabled={busy}>{busy ? "در حال ساخت..." : "ساخت کلید"}</button>
                <button className="btn secondary" type="button" onClick={() => setOpen(false)}>انصراف</button>
              </div>
            </form>
          )}
        </Dialog>
      )}
    </section>
  );
}

export function Security({ department, notify }: { department: Department; notify: (text: string) => void }) {
  const [selected, setSelected] = useState<Section>(department);
  const [passwords, setPasswords] = useState(empty);
  const [visible, setVisible] = useState(hidden);
  const [errors, setErrors] = useState(empty);
  const [isGenerated, setGenerated] = useState(false);
  const [saving, setSaving] = useState(false);
  const [failures, setFailures] = useState(0);
  const [locked, setLocked] = useState(false);
  const lockTimer = useRef<number | undefined>(undefined);
  const form = useRef<HTMLFormElement>(null);

  useEffect(() => () => window.clearTimeout(lockTimer.current), []);

  const clear = () => {
    setPasswords(empty);
    setVisible(hidden);
    setErrors(empty);
    setGenerated(false);
  };

  const suggest = () => {
    const suggestion = suggestPassword();
    setPasswords([passwords[0], suggestion, suggestion]);
    setVisible([visible[0], true, false]);
    setGenerated(true);
    setErrors(empty);
  };

  function showErrors(messages: string[]) {
    setErrors(messages);
    const first = messages.findIndex(Boolean);
    requestAnimationFrame(() => form.current?.querySelectorAll("input")[first]?.focus());
  }

  function registerFailure() {
    const next = failures + 1;
    setFailures(next);
    if (next >= 5) {
      setLocked(true);
      setErrors(["تعداد تلاش‌ها زیاد بود. ۳۰ ثانیه صبر کنید.", "", ""]);
      lockTimer.current = window.setTimeout(() => {
        setLocked(false);
        setFailures(0);
        setErrors(empty);
      }, 30_000);
    } else {
      showErrors(["رمز فعلی درست نیست. برای رمز اولیه، راهنما را ببینید.", "", ""]);
    }
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (saving || locked) return;
    const [current, next, confirm] = passwords;
    const messages = fields.map((field, i) => (passwords[i] ? "" : `${field} را وارد کنید.`));
    if (next && !requirements.every(({ test }) => test(next)))
      messages[1] = "رمز جدید باید همه شرایط را داشته باشد.";
    else if (next && current === next) messages[1] = "رمز جدید باید با رمز فعلی متفاوت باشد.";
    if (confirm && next !== confirm) messages[2] = "رمز عبور و تکرار آن یکسان نیستند.";
    if (messages.some(Boolean)) return showErrors(messages);

    setSaving(true);
    try {
      if (await changePassword(selected, current, next)) {
        setFailures(0);
        clear();
        notify(`رمز عبور ${sectionNames[selected]} تغییر کرد.`);
      } else {
        registerFailure();
      }
    } catch {
      showErrors(["مرورگر اجازه ذخیره امن رمز را نداد.", "", ""]);
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
    <form ref={form} className="security-layout page-in" onSubmit={save} noValidate>
      <fieldset disabled={saving} className="password-editor panel">
        <div className="panel-heading">
          <div className="heading-icon">
            <KeyRound />
          </div>
          <div>
            <h2>تغییر رمز عبور</h2>
            <p>بخش مورد نظر را برای تغییر رمز عبور انتخاب کنید.</p>
          </div>
          <img src={shield} className="mobile-shield" alt="" />
        </div>
        <div className="section-switch" role="group" aria-label="انتخاب بخش برای تغییر رمز عبور">
          {sections.map(({ id, icon: Icon }) => (
            <button
              type="button"
              key={id}
              aria-pressed={selected === id}
              onClick={() => {
                if (selected !== id) {
                  clear();
                  setSelected(id);
                }
              }}
            >
              <Icon size={19} /> <span>{sectionNames[id]}</span>
            </button>
          ))}
        </div>
        <div className="password-fields">
          {fields.map((label, i) => (
            <PasswordField
              key={label}
              label={label}
              current={i === 0}
              placeholder={i === 2 ? "رمز عبور جدید را دوباره وارد کنید" : undefined}
              value={passwords[i]}
              visible={visible[i]}
              error={errors[i]}
              onChange={(value) => {
                if (i === 1) setGenerated(false);
                setPasswords(passwords.map((old, j) => (j === i ? value : old)));
                setErrors(errors.map((old, j) => (j === i || (i === 1 && j === 2) ? "" : old)));
              }}
              onReveal={() => setVisible(visible.map((old, j) => (j === i ? !old : old)))}
              onSuggest={i === 1 ? suggest : undefined}
              generated={i === 1 && isGenerated}
            />
          ))}
        </div>
        <div className="actions">
          <button type="submit" className="btn primary" disabled={saving || locked}>
            <Save size={19} /> {locked ? "۳۰ ثانیه صبر کنید" : saving ? "در حال ذخیره..." : "ذخیره تغییرات"}
          </button>
          <button type="button" className="btn secondary" onClick={clear}>
            انصراف
          </button>
        </div>
      </fieldset>
      <PasswordGuide key={selected} password={passwords[1]} invalid={!!errors[1]} />
    </form>
    <RecoverySettings section={selected} notify={notify} />
    </>
  );
}
