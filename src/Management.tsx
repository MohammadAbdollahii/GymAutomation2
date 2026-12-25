import { useState, type FormEvent, type ReactNode } from "react";
import { ArrowLeft, ChartColumn, Download, Edit3, History, Plus, Search, UsersRound } from "lucide-react";
import {
  digits,
  downloadFile,
  fa,
  isToday,
  localDate,
  localTime,
  type Member,
  type Page,
  type Plan,
  type Workspace,
} from "./club";
import { sectionNames } from "./password";
import { Actions, Dialog, Heading, TextField } from "./UI";

type TableRow = ReactNode[];
function Table({ columns, rows }: { columns: string[]; rows: TableRow[] }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            {columns.map((text) => (
              <th key={text}>{text}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((cell, j) => (
                <td key={j}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p className="muted py-10 text-center">موردی برای نمایش وجود ندارد.</p>}
    </div>
  );
}

function AddButton({ label, open }: { label: string; open: () => void }) {
  return (
    <button className="btn primary" onClick={open}>
      <Plus size={18} />
      {label}
    </button>
  );
}

function Summary({ club, department, branch, navigate }: Workspace) {
  const values: [Page, string, number][] = [
    ["members", "اعضای فعال", branch.members.filter((m) => m.active).length],
    ["reception", "حاضرین در باشگاه", branch.visits.filter((v) => !v.exit).length],
    ["visits", "ورودهای امروز", branch.visits.filter((v) => isToday(v.enter)).length],
    ["plans", "پلن‌های عضویت", branch.plans.length],
  ];
  return (
    <>
      <Heading title={club.name} icon={ChartColumn} description={`نمای کلی ${sectionNames[department]}`} />
      <div className="mt-7">
        {values.map(([page, name, num]) => (
          <button className="summary-row" key={page} onClick={() => navigate(page)}>
            <span>{name}</span>
            <b className="accent mr-auto">{fa(num)}</b>
            <ArrowLeft size={19} />
          </button>
        ))}
      </div>
    </>
  );
}

function Members({ branch, updateBranch, navigate, reception }: Workspace & { reception: boolean }) {
  const [search, setSearch] = useState("");
  const [guest, setGuest] = useState<string | null>(null);
  const [editing, edit] = useState<Member | null>(null);
  const [error, setError] = useState("");
  const { plans, visits, members, allowGuests, fee } = branch;
  const term = digits(search.trim());
  const filtered = members.filter((m) => m.name.includes(term) || m.phone.includes(term));
  const checkIn = (name: string, member: number | null) => {
    const enter = Date.now();
    const guestEntry = { time: enter, amount: fee, label: `پذیرش مهمان: ${name}` };
    updateBranch(
      {
        visits: [{ name, member, enter, exit: null }, ...visits],
        entries: member === null && fee > 0 ? [guestEntry, ...branch.entries] : branch.entries,
      },
      `ورود ${name} ثبت شد.`,
    );
    setGuest(null);
  };
  const exitButton = (enter: number) => (
    <button
      className="row-button"
      onClick={() =>
        updateBranch(
          {
            visits: visits.map((v) => (v.enter === enter ? { ...v, exit: Date.now() } : v)),
          },
          "خروج ثبت شد.",
        )
      }
    >
      ثبت خروج
    </button>
  );
  const saveMember = (event: FormEvent) => {
    event.preventDefault();
    if (!editing) return;
    const m = { ...editing, name: editing.name.trim(), phone: digits(editing.phone) };
    if (!/^09\d{9}$/.test(m.phone)) return setError("شماره همراه باید ۱۱ رقم و با ۰۹ شروع شود.");
    if (members.some((old) => old.id !== m.id && old.phone === m.phone))
      return setError("این شماره قبلا ثبت شده است.");
    updateBranch(
      {
        members: m.id ? members.map((old) => (m.id === old.id ? m : old)) : [{ ...m, id: Date.now() }, ...members],
      },
      "اطلاعات عضو ذخیره شد.",
    );
    setSearch("");
    edit(null);
  };
  const guests = visits.filter((v) => v.member === null && !v.exit && v.name.includes(term));
  const rows: TableRow[] = filtered.map((m) => {
    const visit = visits.find((v) => v.member === m.id && !v.exit);
    return [
      m.name,
      <bdi>{m.phone}</bdi>,
      plans.find((p) => p.id === m.plan)?.name,
      reception ? (
        visit ? (
          <span className="accent">حاضر از {localTime(visit.enter)}</span>
        ) : (
          "خارج از باشگاه"
        )
      ) : m.active ? (
        "فعال"
      ) : (
        "غیرفعال"
      ),
      reception ? (
        visit ? (
          exitButton(visit.enter)
        ) : m.active ? (
          <button className="row-button accent" onClick={() => checkIn(m.name, m.id)}>
            ثبت ورود
          </button>
        ) : (
          "غیرفعال"
        )
      ) : (
        <button
          aria-label={`ویرایش ${m.name}`}
          className="row-button"
          onClick={() => {
            edit(m);
            setError("");
          }}
        >
          <Edit3 size={17} />
        </button>
      ),
    ];
  });
  if (reception)
    guests.forEach((v) =>
      rows.unshift([v.name, "مهمان", "تک‌جلسه", `حاضر از ${localTime(v.enter)}`, exitButton(v.enter)]),
    );
  return (
    <>
      <div className="table-controls">
        <label className="search">
          <Search size={19} />
          <input
            type="search"
            aria-label="جستجوی اعضا"
            placeholder="جستجوی نام یا شماره همراه"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        {reception ? (
          allowGuests ? (
            <AddButton label="پذیرش مهمان" open={() => setGuest("")} />
          ) : (
            <button className="row-button" onClick={() => navigate("settings", "guests")}>
              فعال‌سازی پذیرش مهمان
            </button>
          )
        ) : (
          <AddButton
            label="عضو جدید"
            open={() => {
              edit({ id: 0, name: "", phone: "", plan: plans[0].id, active: true });
              setError("");
            }}
          />
        )}
      </div>
      <Table columns={["نام و نام خانوادگی", "شماره همراه", "پلن عضویت", "وضعیت", "عملیات"]} rows={rows} />
      {guest !== null && (
        <Dialog title="پذیرش مهمان" close={() => setGuest(null)}>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              checkIn(guest.trim(), null);
            }}
          >
            <TextField label="نام و نام خانوادگی مهمان" value={guest} onChange={setGuest} />
            <p className="muted mt-4 text-sm">مبلغ {fa(fee)} تومان برای این جلسه ثبت می‌شود.</p>
            <Actions cancel={() => setGuest(null)} submit="ثبت ورود" />
          </form>
        </Dialog>
      )}
      {editing && (
        <Dialog title={editing.id ? "ویرایش عضو" : "عضو جدید"} close={() => edit(null)}>
          <form onSubmit={saveMember} className="space-y-4">
            <TextField
              label="نام و نام خانوادگی"
              value={editing.name}
              onChange={(name) => edit({ ...editing, name })}
            />
            <TextField
              label="شماره همراه"
              numeric
              maxLength={11}
              value={editing.phone}
              onChange={(phone) => edit({ ...editing, phone })}
            />
            <label className="text-field">
              <span className="field-label">پلن عضویت</span>
              <select value={editing.plan} onChange={(e) => edit({ ...editing, plan: Number(e.target.value) })}>
                {plans.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="switch-line">
              عضویت فعال
              <input
                type="checkbox"
                role="switch"
                checked={editing.active}
                onChange={(e) => edit({ ...editing, active: e.target.checked })}
              />
            </label>
            {error && (
              <p role="alert" className="field-error">
                {error}
              </p>
            )}
            <Actions cancel={() => edit(null)} />
          </form>
        </Dialog>
      )}
    </>
  );
}

function Plans({ branch, updateBranch }: Workspace) {
  const [plan, edit] = useState<Plan | null>(null);
  const { plans, members } = branch;
  const close = () => edit(null);
  return (
    <>
      <div className="table-controls">
        <Heading
          title="پلن‌های عضویت"
          icon={UsersRound}
          description="مدت اعتبار و مبلغ عضویت هر پلن را مشخص کنید."
        />
        <AddButton label="پلن جدید" open={() => edit({ id: 0, name: "", days: 30, price: 0 })} />
      </div>
      <Table
        columns={["نام پلن", "اعتبار (روز)", "مبلغ (تومان)", "تعداد اعضا", "ویرایش"]}
        rows={plans.map((p) => [
          p.name,
          fa(p.days),
          fa(p.price),
          fa(members.filter((m) => m.plan === p.id).length),
          <button className="row-button" aria-label={`ویرایش ${p.name}`} onClick={() => edit(p)}>
            <Edit3 size={17} />
          </button>,
        ])}
      />
      {plan && (
        <Dialog close={close} title={plan.id ? "ویرایش پلن" : "پلن جدید"}>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              updateBranch({
                plans: plan.id
                  ? plans.map((p) => (p.id === plan.id ? plan : p))
                  : [...plans, { ...plan, id: Date.now() }],
              });
              close();
            }}
          >
            <TextField label="نام پلن" value={plan.name} onChange={(name) => edit({ ...plan, name })} />
            <TextField
              label="مدت اعتبار (روز)"
              numeric
              maxLength={4}
              value={plan.days ? String(plan.days) : ""}
              onChange={(v) => {
                if (/^\d*$/.test(digits(v))) edit({ ...plan, days: Number(digits(v)) });
              }}
            />
            <TextField
              label="مبلغ (تومان)"
              numeric
              maxLength={12}
              value={plan.price ? String(plan.price) : ""}
              onChange={(v) => {
                if (/^\d*$/.test(digits(v))) edit({ ...plan, price: Number(digits(v)) });
              }}
            />
            <Actions cancel={close} />
          </form>
        </Dialog>
      )}
    </>
  );
}

function Finance({ branch, updateBranch }: Workspace) {
  const [open, setOpen] = useState(false);
  const [label, setLabel] = useState("");
  const [cost, setCost] = useState("");
  const [income, setIncome] = useState(true);
  const close = () => {
    setOpen(false);
    setLabel("");
    setCost("");
    setIncome(true);
  };
  return (
    <>
      <div className="table-controls">
        <h3>
          مانده: <bdi className="accent">{fa(branch.entries.reduce((sum, entry) => sum + entry.amount, 0))}</bdi>{" "}
          تومان
        </h3>
        <AddButton label="تراکنش جدید" open={() => setOpen(true)} />
      </div>
      <Table
        columns={["شرح تراکنش", "تاریخ", "نوع", "مبلغ (تومان)"]}
        rows={branch.entries.map((e) => [
          e.label,
          localDate(e.time),
          e.amount > 0 ? "درآمد" : "هزینه",
          fa(Math.abs(e.amount)),
        ])}
      />
      {open && (
        <Dialog close={close} title="ثبت تراکنش">
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              const amount = Number(digits(cost)) * (income ? 1 : -1);
              if (!amount) return;
              updateBranch({ entries: [{ label, amount, time: Date.now() }, ...branch.entries] }, "تراکنش ثبت شد.");
              close();
            }}
          >
            <div className="grid grid-cols-2 gap-3">
              {[true, false].map((item) => (
                <button
                  key={String(item)}
                  type="button"
                  className={`btn ${income === item ? "primary" : "secondary"}`}
                  onClick={() => setIncome(item)}
                >
                  {item ? "درآمد" : "هزینه"}
                </button>
              ))}
            </div>
            <TextField label="شرح تراکنش" value={label} onChange={setLabel} />
            <TextField label="مبلغ (تومان)" numeric maxLength={12} value={cost} onChange={setCost} />
            {cost && !Number(digits(cost)) && <p className="field-error">مبلغ باید بیشتر از صفر باشد.</p>}
            <Actions cancel={close} submit="ثبت تراکنش" />
          </form>
        </Dialog>
      )}
    </>
  );
}

function Reports({ branch, visitsOnly }: Workspace & { visitsOnly: boolean }) {
  const [todayOnly, setTodayOnly] = useState(false);
  const visits = branch.visits.filter((v) => !todayOnly || isToday(v.enter));
  const columns = visitsOnly
    ? ["نام", "نوع پذیرش", "تاریخ", "ورود", "خروج"]
    : ["تاریخ", "تعداد ورود", "مهمان", "تعداد خروج"];
  const dates = [...new Set(visits.map((v) => localDate(v.enter)))];
  const rows = visitsOnly
    ? visits.map((v) => [
        v.name,
        v.member ? "عضو" : "مهمان",
        localDate(v.enter),
        localTime(v.enter),
        v.exit ? localTime(v.exit) : "حاضر",
      ])
    : dates.map((date) => {
        const day = visits.filter((v) => localDate(v.enter) === date);
        return [
          date,
          fa(day.length),
          fa(day.filter((v) => !v.member).length),
          fa(day.filter((v) => v.exit).length),
        ];
      });
  return (
    <>
      <div className="table-controls">
        <Heading
          title={visitsOnly ? "تردد اعضا و مهمان‌ها" : "گزارش روزانه باشگاه"}
          icon={visitsOnly ? History : ChartColumn}
          description={`مجموع ورودها: ${fa(visits.length)}`}
        />
        <div className="flex items-center gap-3 flex-wrap">
          <select
            className="simple-select"
            aria-label="بازه گزارش"
            value={todayOnly ? "today" : "all"}
            onChange={(e) => setTodayOnly(e.target.value === "today")}
          >
            <option value="all">همه روزها</option>
            <option value="today">امروز</option>
          </select>
          <button
            className="btn secondary"
            onClick={() => {
              const csv = [columns, ...rows]
                .map((row) => row.map((s) => `"${s.replace(/^[=+@-]/, "'$&").replace(/"/g, '""')}"`).join(","))
                .join("\n");
              downloadFile("Padra-report.csv", "\uFEFF" + csv, "text/csv;charset=utf-8");
            }}
          >
            <Download size={18} /> خروجی CSV
          </button>
        </div>
      </div>
      <Table columns={columns} rows={rows} />
    </>
  );
}

export function Management({ page, workspace }: { page: Exclude<Page, "settings">; workspace: Workspace }) {
  return (
    <section className="panel management page-in">
      {page === "dashboard" && <Summary {...workspace} />}
      {(page === "members" || page === "reception") && <Members {...workspace} reception={page === "reception"} />}
      {page === "plans" && <Plans {...workspace} />}
      {page === "finance" && <Finance {...workspace} />}
      {(page === "visits" || page === "reports") && <Reports {...workspace} visitsOnly={page === "visits"} />}
    </section>
  );
}
