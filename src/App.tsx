import { useEffect, useRef, useState, type ReactNode } from "react";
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
import { sectionNames, starterPassword, verifyPassword, type Department, type Section } from "./password";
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
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Dialog close={close} title={`ورود به ${sectionNames[target]}`}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          setBusy(true);
          try {
            if (await verifyPassword(target, password)) unlock();
            else setError("رمز عبور وارد شده درست نیست.");
          } catch {
            setError("امکان بررسی رمز عبور در این مرورگر وجود ندارد.");
          } finally {
            setBusy(false);
          }
        }}
      >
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
        <p className="muted text-sm mt-3">
          رمز اولیه در پیش‌نمایش: <bdi>{starterPassword}</bdi>
        </p>
        <div className="actions">
          <button type="submit" className="btn primary" disabled={busy}>
            <LockKeyhole size={17} /> ورود
          </button>
          <button type="button" className="btn secondary" onClick={close}>
            انصراف
          </button>
        </div>
      </form>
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
  const [unread, setUnread] = useState(true);
  const [toast, setToast] = useState("");
  const [saved, setSaved] = useState(true);
  const toastTimer = useRef<number>(0);
  const drawerToggle = useRef<HTMLButtonElement>(null);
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
  const workspace: Workspace = {
    club,
    department,
    branch: club[department],
    updateClub,
    notify,
    navigate,
    updateBranch: (patch, message) => updateClub({ [department]: { ...club[department], ...patch } }, message),
  };
  const closeModal = () => setModal(null);
  return (
    <div className={`app-shell ${collapsed ? "collapsed" : ""} ${drawer ? "drawer-open" : ""}`}>
      {drawer && <button className="drawer-overlay" onClick={() => setDrawer(false)} aria-label="بستن منو" />}
      <aside className="sidebar" aria-label="منوی باشگاه">
        <div className="brand" dir="ltr" aria-label="Padra Gym">
          <img src={panther} alt="" />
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
                <img alt="" src={portrait} />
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
              updateClub({ manager: profile.trim() });
              closeModal();
            }}
          >
            <TextField label="نام و نام خانوادگی مدیر" value={profile} onChange={setProfile} maxLength={35} />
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
