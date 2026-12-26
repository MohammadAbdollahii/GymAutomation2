import { useEffect, useRef, useState, type ChangeEvent, type FormEvent, type ReactNode } from "react";
import {
  Bell,
  CalendarDays,
  ChartColumn,
  Check,
  ChevronDown,
  CircleCheck,
  CircleHelp,
  Database,
  DoorOpen,
  Download,
  Dumbbell,
  EllipsisVertical,
  History,
  IdCard,
  Image as ImageIcon,
  LayoutDashboard,
  LockKeyhole,
  Mars,
  Menu,
  PanelRight,
  Settings,
  ShieldCheck,
  UserRoundCog,
  UsersRound,
  Venus,
  Wallet,
  X,
} from "lucide-react";
import panther from "../desktop/padra/assets/padra.svg?inline";
import portrait from "../desktop/padra/assets/portrait.webp";
import desktopSource from "../Padra-PySide6.zip?url&inline";
import { clubKey, loadClub, type Page, type Tab, type Workspace } from "./club";
import { hasRecovery, recoverPassword, requirements, sectionNames, starterPassword, verifyPassword, type Department, type Section } from "./password";
import { Actions, Dialog, TextField } from "./UI";
import { PasswordField, Security } from "./Security";
import { Preferences } from "./Preferences";
import { Management } from "./Management";

const navigation = [
  { id: "dashboard", label: "داشبورد", icon: LayoutDashboard },
  { id: "reception", label: "پذیرش", icon: DoorOpen },
  { id: "members", label: "اعضا", icon: UsersRound },
  { id: "plans", label: "پلن‌های عضویت", icon: IdCard },
  { id: "finance", label: "حساب و کتاب", icon: Wallet },
  { id: "visits", label: "گزارش تردد", icon: History },
  { id: "reports", label: "گزارش‌ها", icon: ChartColumn },
  { id: "settings", label: "تنظیمات", icon: Settings },
] as const;

const tabs = [
  { id: "club", label: "باشگاه", icon: Dumbbell },
  { id: "guests", label: "پذیرش و مهمان", icon: UsersRound },
  { id: "security", label: "امنیت", icon: ShieldCheck },
  { id: "backup", label: "پشتیبان و داده‌ها", icon: Database },
] as const;

function Popover({
  children,
  toggle,
  label,
  className,
  onOpen,
}: {
  children: ReactNode;
  toggle: ReactNode;
  label: string;
  className: string;
  onOpen?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (e: Event) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        ref.current?.querySelector("button")?.focus();
      }
    };
    window.addEventListener("pointerdown", outside);
    window.addEventListener("focusin", outside);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("pointerdown", outside);
      window.removeEventListener("focusin", outside);
      window.removeEventListener("keydown", key);
    };
  }, [open]);
  return (
    <div ref={ref} className={`popover ${className}`}>
      <button
        type="button"
        className="popover-trigger"
        aria-expanded={open}
        aria-label={label}
        title={label}
        onClick={() => {
          if (!open) onOpen?.();
          setOpen(!open);
        }}
      >
        {toggle}
      </button>
      {open && (
        <div className="popover-body" onClick={() => setOpen(false)}>
          {children}
        </div>
      )}
    </div>
  );
}

function Today() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(timer);
  }, []);
  const part = (options: Intl.DateTimeFormatOptions) => now.toLocaleDateString("fa-IR-u-ca-persian", options);
  return (
    <div className="today">
      <CalendarDays size={19} />
      <span>
        {part({ weekday: "long" })}، {part({ day: "numeric" })} {part({ month: "long" })}{" "}
        {part({ year: "numeric" })}
      </span>
    </div>
  );
}

function AccessDialog({ target, unlock, close }: { target: Section; unlock: () => void; close: () => void }) {
  const [mode, setMode] = useState<"password" | "recovery">("password");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [failures, setFailures] = useState(0);
  const [locked, setLocked] = useState(false);
  const lockTimer = useRef<number | undefined>(undefined);
  const [recoveryCode, setRecoveryCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [recoveryError, setRecoveryError] = useState("");
  const [recoveredCode, setRecoveredCode] = useState("");

  useEffect(() => () => window.clearTimeout(lockTimer.current), []);

  const registerFailure = (message: string) => {
    const next = failures + 1;
    setFailures(next);
    if (next >= 5) {
      setLocked(true);
      setError("تعداد تلاش‌ها زیاد بود. ۳۰ ثانیه صبر کنید.");
      setRecoveryError("تعداد تلاش‌ها زیاد بود. ۳۰ ثانیه صبر کنید.");
      lockTimer.current = window.setTimeout(() => {
        setLocked(false);
        setFailures(0);
        setError("");
        setRecoveryError("");
      }, 30_000);
    } else {
      setError(message);
      setRecoveryError(message);
    }
  };

  const submitPassword = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || locked) return;
    setBusy(true);
    try {
      if (await verifyPassword(target, password)) unlock();
      else registerFailure("رمز عبور وارد شده درست نیست.");
    } catch {
      setError("امکان بررسی رمز عبور در این مرورگر وجود ندارد.");
    } finally {
      setBusy(false);
    }
  };

  const submitRecovery = async (event: FormEvent) => {
    event.preventDefault();
    if (busy || locked) return;
    if (!recoveryCode.trim()) return setRecoveryError("کلید بازیابی را وارد کنید.");
    if (newPassword !== confirmPassword) return setRecoveryError("رمز جدید و تکرار آن یکسان نیستند.");
    if (!requirements.every(({ test }) => test(newPassword))) return setRecoveryError("رمز جدید باید همه شرایط رمز عبور را داشته باشد.");
    setBusy(true);
    setRecoveryError("");
    try {
      const fresh = await recoverPassword(target, recoveryCode, newPassword);
      setRecoveredCode(fresh);
    } catch (cause) {
      registerFailure(cause instanceof Error ? cause.message : "بازیابی انجام نشد.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog close={close} title={mode === "password" ? `ورود به ${sectionNames[target]}` : `بازیابی رمز ${sectionNames[target]}`}>
      {recoveredCode ? (
        <div className="space-y-4">
          <p className="muted">رمز جدید ساخته شد. کلید بازیابی تازه را یادداشت کنید؛ کلید قبلی باطل شده است.</p>
          <div className="recovery-code" dir="ltr">{recoveredCode}</div>
          <div className="actions">
            <button className="btn primary" onClick={unlock}><LockKeyhole size={17} /> ورود</button>
            <button className="btn secondary" onClick={close}>بستن</button>
          </div>
        </div>
      ) : mode === "password" ? (
        <form onSubmit={submitPassword}>
          <PasswordField
            label="رمز عبور"
            current
            value={password}
            error={error}
            visible={show}
            onReveal={() => setShow(!show)}
            onChange={(value) => {
              setError("");
              setPassword(value);
            }}
          />
          <p className="muted text-sm mt-3">رمز اولیه در پیش‌نمایش: <bdi>{starterPassword}</bdi></p>
          {hasRecovery(target) && (
            <button type="button" className="recovery-link" onClick={() => { setMode("recovery"); setError(""); }}>
              رمز را فراموش کرده‌اید؟
            </button>
          )}
          <div className="actions">
            <button type="submit" className="btn primary" disabled={busy || locked}>
              <LockKeyhole size={17} /> {locked ? "۳۰ ثانیه صبر کنید" : "ورود"}
            </button>
            <button type="button" className="btn secondary" onClick={close}>انصراف</button>
          </div>
        </form>
      ) : (
        <form onSubmit={submitRecovery} className="space-y-4">
          <p className="muted text-sm">با کلید بازیابی، رمز این بخش را عوض کنید؛ اطلاعات باشگاه پاک نمی‌شود.</p>
          <TextField label="کلید بازیابی" value={recoveryCode} onChange={(value) => { setRecoveryCode(value); setRecoveryError(""); }} />
          <PasswordField label="رمز جدید" value={newPassword} visible={showNew} onReveal={() => setShowNew(!showNew)} onChange={(value) => { setNewPassword(value); setRecoveryError(""); }} />
          <PasswordField label="تکرار رمز جدید" value={confirmPassword} visible={showConfirm} onReveal={() => setShowConfirm(!showConfirm)} onChange={(value) => { setConfirmPassword(value); setRecoveryError(""); }} />
          {recoveryError && <p className="field-error" role="alert">{recoveryError}</p>}
          <div className="actions">
            <button type="submit" className="btn primary" disabled={busy || locked}>{busy ? "در حال بررسی..." : "بازیابی رمز"}</button>
            <button type="button" className="btn secondary" onClick={() => { setMode("password"); setRecoveryError(""); }}>بازگشت به ورود</button>
          </div>
        </form>
      )}
    </Dialog>
  );
}

function DownloadSource({ className }: { className?: string }) {
  return (
    <a href={desktopSource} download="Padra-PySide6.zip" className={className}>
      <Download size={18} /> دانلود کد PySide6
    </a>
  );
}

function Help({ close }: { close: () => void }) {
  return (
    <Dialog title="راهنمای برنامه" close={close}>
      <div className="space-y-4 text-sm/7">
        <h3>تغییر رمز عبور</h3>
        <p className="muted">
          از تنظیمات، زبانه امنیت را باز کنید. بخش مورد نظر را انتخاب کنید و پس از وارد کردن رمز فعلی و رمز جدید،
          «ذخیره تغییرات» را بزنید. با تغییر رمز یک بخش، رمز سایر بخش‌ها عوض نمی‌شود.
        </p>
        <p>
          رمز اولیه هر سه بخش در پیش‌نمایش: <bdi className="accent font-bold">{starterPassword}</bdi>
        </p>
        <p className="muted">
          داده‌های این پیش‌نمایش فقط در همین مرورگر ذخیره می‌شوند. از رمز واقعی یا اطلاعات شخصی استفاده نکنید.
        </p>
        <DownloadSource className="btn primary w-full" />
      </div>
    </Dialog>
  );
}

export default function App() {
  const [club, setClub] = useState(loadClub);
  const [department, setDepartment] = useState<Department>("men");
  const [page, setPage] = useState<Page>("settings");
  const [tab, setTab] = useState<Tab>("security");
  const [drawer, setDrawer] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [modal, setModal] = useState<"help" | "profile" | Section | null>(null);
  const [profile, setProfile] = useState(club.manager);
  const [profilePhoto, setProfilePhoto] = useState(club.managerPhoto || "");
  const [profileError, setProfileError] = useState("");
  const [unread, setUnread] = useState(true);
  const [toast, setToast] = useState("");
  const [saved, setSaved] = useState(true);
  const toastTimer = useRef<number>(0);
  const drawerToggle = useRef<HTMLButtonElement>(null);
  const profileInput = useRef<HTMLInputElement>(null);
  const label = navigation.find((item) => item.id === page)!.label;

  useEffect(() => {
    document.title = `${label} | ${club.name}`;
  }, [label, club.name]);
  useEffect(() => {
    try {
      localStorage.setItem(clubKey, JSON.stringify(club));
      setSaved(true);
    } catch {
      setSaved(false);
    }
  }, [club]);
  useEffect(() => {
    if (!drawer) return;
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !modal) {
        setDrawer(false);
        drawerToggle.current?.focus();
      }
    };
    const wide = window.matchMedia("(min-width: 961px)");
    const close = () => setDrawer(false);
    wide.addEventListener("change", close);
    window.addEventListener("keydown", key);
    return () => {
      wide.removeEventListener("change", close);
      window.removeEventListener("keydown", key);
    };
  }, [drawer, modal]);

  const notify = (text: string) => {
    setToast(text);
    window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(""), 3200);
  };
  const navigate: Workspace["navigate"] = (next, nextTab) => {
    setDrawer(false);
    if (next === "finance" && page !== "finance") {
      setModal("accounts");
      return;
    }
    setPage(next);
    if (nextTab) setTab(nextTab);
    window.scrollTo(0, 0);
  };
  const updateClub: Workspace["updateClub"] = (patch, message = "تغییرات ذخیره شد.") => {
    setClub((old) => ({ ...old, ...patch }));
    notify(message);
  };
  const updateBranch: Workspace["updateBranch"] = (patch, message = "تغییرات ذخیره شد.") => {
    setClub((old) => ({
      ...old,
      [department]: { ...old[department], ...patch },
    }));
    notify(message);
  };
  const workspace: Workspace = {
    club,
    department,
    branch: club[department],
    updateClub,
    notify,
    navigate,
    updateBranch,
  };
  const closeModal = () => setModal(null);
  const chooseProfilePhoto = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (file.size > 1_000_000) {
      setProfileError("حجم عکس نباید بیشتر از ۱ مگابایت باشد.");
      return;
    }
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
      setProfileError("فرمت عکس پشتیبانی نمی‌شود.");
      return;
    }
    setProfileError("");
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        setProfilePhoto(reader.result);
      } else {
        setProfileError("خواندن عکس انجام نشد.");
      }
    };
    reader.onerror = () => setProfileError("خواندن عکس انجام نشد.");
    reader.readAsDataURL(file);
  };
  return (
    <div className={`app-shell ${collapsed ? "collapsed" : ""} ${drawer ? "drawer-open" : ""}`}>
      {drawer && <button className="drawer-overlay" onClick={() => setDrawer(false)} aria-label="بستن منو" />}
      <aside className="sidebar" aria-label="منوی باشگاه">
        <div className="brand" dir="ltr" aria-label="Padra Gym">
          <img src={club.logo || panther} alt="" />
          <span>
            PADRA <em>GYM</em>
          </span>
          <button className="drawer-close" onClick={() => setDrawer(false)} aria-label="بستن منو">
            <X size={21} />
          </button>
        </div>
        <div className="side-links">
          <Popover
            className="dept-picker"
            label={`تعویض بخش، ${sectionNames[department]}`}
            toggle={
              <>
                <Dumbbell className="accent" size={21} />
                <span>{sectionNames[department]}</span>
                <ChevronDown className="down" size={18} />
              </>
            }
          >
            {(["men", "women"] as const).map((key) => (
              <button
                key={key}
                onClick={() => {
                  if (key !== department) setModal(key);
                }}
              >
                {key === "men" ? <Mars size={18} /> : <Venus size={18} />} {sectionNames[key]}
                {key === department && <Check size={16} className="accent mr-auto" />}
              </button>
            ))}
          </Popover>
          <nav aria-label="منوی اصلی">
            {navigation.map(({ id, label: text, icon: Icon }) => (
              <button
                key={id}
                type="button"
                className="nav-item"
                title={text}
                aria-label={text}
                aria-current={page === id ? "page" : undefined}
                onClick={() => navigate(id)}
              >
                <Icon size={21} />
                <span>{text}</span>
              </button>
            ))}
          </nav>
        </div>
        <div key={department} className="training-art" data-department={department} aria-hidden="true" />
        <Popover
          className="account-picker"
          label="منوی کاربر"
          toggle={
            <>
              <div className="avatar">
                <img alt="عکس مدیر" src={club.managerPhoto || portrait} />
              </div>
              <div className="account-text">
                <strong>{club.manager}</strong>
                <small>مدیر باشگاه</small>
              </div>
              <EllipsisVertical size={20} />
            </>
          }
        >
          <button
            onClick={() => {
              setProfile(club.manager);
              setProfilePhoto(club.managerPhoto || "");
              setProfileError("");
              setModal("profile");
            }}
          >
            <UserRoundCog size={18} /> ویرایش پروفایل
          </button>
          <button onClick={() => setModal("help")}>
            <CircleHelp size={18} /> راهنمای برنامه
          </button>
          <DownloadSource />
        </Popover>
      </aside>

      <main className="workspace" inert={drawer}>
        <div className="workspace-inner">
          <header className="topbar">
            <div className="page-title">
              <button
                className="toggle-sidebar"
                aria-label={collapsed ? "باز کردن نوار کناری" : "جمع کردن نوار کناری"}
                aria-expanded={!collapsed}
                onClick={() => setCollapsed(!collapsed)}
              >
                <PanelRight size={23} />
              </button>
              <button
                ref={drawerToggle}
                className="drawer-toggle"
                onClick={() => setDrawer(true)}
                aria-label="باز کردن منو"
              >
                <Menu size={24} />
              </button>
              <h1>{label}</h1>
            </div>
            <div className="top-actions">
              <Today />
              <Popover
                label="اعلان‌ها"
                className="notifications"
                onOpen={() => setUnread(false)}
                toggle={
                  <>
                    <Bell size={21} />
                    {unread && <i />}
                  </>
                }
              >
                <strong>اعلان‌ها</strong>
                <button onClick={() => navigate("settings", "backup")}>
                  <Database size={21} className="accent" />
                  <span>
                    یادآوری پشتیبان‌گیری<small>برای تهیه نسخه پشتیبان از اطلاعات باشگاه کلیک کنید.</small>
                  </span>
                </button>
              </Popover>
              <button
                className="icon-btn"
                type="button"
                aria-label="راهنمای برنامه"
                title="راهنمای برنامه"
                onClick={() => setModal("help")}
              >
                <CircleHelp size={21} />
              </button>
            </div>
          </header>
          {!saved && (
            <p role="alert" className="field-error">
              مرورگر اجازه ذخیره محلی نداد. تغییرات فقط تا زمان بستن صفحه باقی می‌ماند.
            </p>
          )}
          {page === "settings" ? (
            <>
              <nav className="settings-tabs" aria-label="بخش‌های تنظیمات">
                {tabs.map(({ id, label: text, icon: Icon }) => (
                  <button
                    key={id}
                    type="button"
                    aria-current={id === tab ? "page" : undefined}
                    onClick={() => setTab(id)}
                  >
                    <Icon size={20} />
                    <span>{text}</span>
                  </button>
                ))}
              </nav>
              {tab === "security" ? (
                <Security key={department} department={department} notify={notify} />
              ) : (
                <Preferences key={`${tab}:${department}`} tab={tab} workspace={workspace} />
              )}
            </>
          ) : (
            <Management key={`${page}:${department}`} page={page} workspace={workspace} />
          )}
        </div>
      </main>

      {modal === "help" && <Help close={closeModal} />}
      {modal === "profile" && (
        <Dialog close={closeModal} title="ویرایش پروفایل">
          <form
            className="space-y-5"
            onSubmit={(e) => {
              e.preventDefault();
              updateClub({ manager: profile.trim(), managerPhoto: profilePhoto || undefined });
              closeModal();
            }}
          >
            <TextField label="نام و نام خانوادگی مدیر" value={profile} onChange={setProfile} maxLength={35} />
            <div className="member-photo-editor">
              <div className="member-photo-preview">
                {profilePhoto ? <img src={profilePhoto} alt="عکس مدیر" /> : <UserRoundCog size={32} />}
              </div>
              <div>
                <h3>عکس مدیر</h3>
                <p className="muted text-sm">PNG، JPG یا WebP؛ حداکثر ۱ مگابایت.</p>
                <input
                  ref={profileInput}
                  type="file"
                  className="hidden"
                  accept="image/png,image/jpeg,image/webp"
                  onChange={chooseProfilePhoto}
                />
                <div className="settings-button-row">
                  <button type="button" className="btn secondary" onClick={() => profileInput.current?.click()}>
                    <ImageIcon size={17} /> انتخاب عکس
                  </button>
                  <button
                    type="button"
                    className="btn secondary"
                    disabled={!profilePhoto}
                    onClick={() => {
                      setProfilePhoto("");
                      setProfileError("");
                    }}
                  >
                    حذف عکس
                  </button>
                </div>
              </div>
            </div>
            {profileError && <p className="field-error" role="alert">{profileError}</p>}
            <Actions cancel={closeModal} />
          </form>
        </Dialog>
      )}
      {modal && modal !== "help" && modal !== "profile" && (
        <AccessDialog
          target={modal}
          close={closeModal}
          unlock={() => {
            if (modal === "accounts") setPage("finance");
            else {
              setDepartment(modal);
              if (page === "finance") setPage("dashboard");
              notify(`${sectionNames[modal]} فعال شد.`);
            }
            setDrawer(false);
            closeModal();
            window.scrollTo(0, 0);
          }}
        />
      )}
      {toast && (
        <div className="toast" role="status">
          <CircleCheck size={21} className="accent" />
          {toast}
          <button aria-label="بستن پیام" onClick={() => setToast("")}>
            <X size={16} />
          </button>
        </div>
      )}
    </div>
  );
}
