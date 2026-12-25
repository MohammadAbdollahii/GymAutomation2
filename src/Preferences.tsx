import { useRef, useState } from "react";
import { Database, Download, Dumbbell, Upload, UsersRound } from "lucide-react";
import { Actions, Dialog, Heading, TextField } from "./UI";
import { digits, downloadFile, readBackup, type Club, type Tab, type Workspace } from "./club";
import { sectionNames } from "./password";

function ClubSettings({ club, updateClub }: Workspace) {
  const [name, setName] = useState(club.name);
  const [phone, setPhone] = useState(club.phone);
  const [address, setAddress] = useState(club.address);
  return (
    <form
      className="panel prefs page-in"
      onSubmit={(event) => {
        event.preventDefault();
        updateClub({ name: name.trim(), phone: digits(phone), address: address.trim() });
      }}
    >
      <Heading title="اطلاعات باشگاه" description="اطلاعات تماس باشگاه برای هر دو بخش یکسان است." icon={Dumbbell} />
      <div className="grid gap-5 sm:grid-cols-2">
        <TextField label="نام باشگاه" value={name} onChange={setName} />
        <TextField label="شماره تماس" value={phone} onChange={setPhone} numeric maxLength={15} />
        <div className="sm:col-span-2">
          <TextField label="نشانی" value={address} onChange={setAddress} maxLength={250} />
        </div>
      </div>
      <Actions
        cancel={() => {
          setName(club.name);
          setPhone(club.phone);
          setAddress(club.address);
        }}
      />
    </form>
  );
}

function GuestSettings({ department, branch, updateBranch }: Workspace) {
  const [enabled, setEnabled] = useState(branch.allowGuests);
  const [fee, setFee] = useState(String(branch.fee));
  return (
    <form
      className="panel prefs page-in"
      onSubmit={(event) => {
        event.preventDefault();
        updateBranch({ allowGuests: enabled, fee: enabled ? Number(digits(fee)) : branch.fee });
      }}
    >
      <Heading
        title="پذیرش و مهمان"
        description={`قوانین پذیرش مهمان در ${sectionNames[department]} را مشخص کنید.`}
        icon={UsersRound}
      />
      <label className="switch-line">
        <span>امکان ثبت ورود مهمان بدون عضویت</span>
        <input type="checkbox" role="switch" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
      </label>
      {enabled && (
        <TextField numeric label="هزینه هر جلسه مهمان (تومان)" value={fee} onChange={setFee} maxLength={12} />
      )}
      <Actions
        cancel={() => {
          setEnabled(branch.allowGuests);
          setFee(String(branch.fee));
        }}
      />
    </form>
  );
}

function Backup({ club, updateClub, notify }: Workspace) {
  const [imported, setImported] = useState<Club | null>(null);
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);
  return (
    <section className="panel prefs page-in">
      <Heading
        title="پشتیبان و داده‌ها"
        description="نسخه پشتیبان شامل اطلاعات هر دو بخش است و رمزهای عبور را در بر نمی‌گیرد."
        icon={Database}
      />
      <div className="backup-row">
        <div>
          <h3>تهیه نسخه پشتیبان</h3>
          <p>فایل اطلاعات باشگاه را در محل امن نگه دارید.</p>
        </div>
        <button
          className="btn primary"
          onClick={() => {
            downloadFile(
              `Padra-${new Date().toISOString().slice(0, 10)}.json`,
              JSON.stringify(club, null, 2),
              "application/json",
            );
            notify("نسخه پشتیبان آماده شد.");
          }}
        >
          <Download size={18} /> دریافت فایل
        </button>
      </div>
      <div className="backup-row">
        <div>
          <h3>بازیابی اطلاعات</h3>
          <p>یک فایل پشتیبان با فرمت JSON انتخاب کنید.</p>
        </div>
        <input
          type="file"
          className="hidden"
          ref={input}
          accept=".json,application/json"
          onChange={async (e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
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
        <button className="btn secondary" onClick={() => input.current?.click()}>
          <Upload size={18} /> انتخاب فایل
        </button>
      </div>
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
      {imported && (
        <Dialog title="بازیابی نسخه پشتیبان" close={() => setImported(null)}>
          <p className="muted leading-8">
            اطلاعات فعلی با اطلاعات «{imported.name}» جایگزین می‌شود. ادامه می‌دهید؟
          </p>
          <div className="actions">
            <button
              className="btn primary"
              onClick={() => {
                updateClub(imported, "اطلاعات بازیابی شد.");
                setImported(null);
              }}
            >
              بازیابی اطلاعات
            </button>
            <button className="btn secondary" onClick={() => setImported(null)}>
              انصراف
            </button>
          </div>
        </Dialog>
      )}
    </section>
  );
}

export function Preferences({ tab, workspace }: { tab: Exclude<Tab, "security">; workspace: Workspace }) {
  const Page = { club: ClubSettings, guests: GuestSettings, backup: Backup }[tab];
  return <Page {...workspace} />;
}
