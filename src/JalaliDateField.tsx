import { useEffect, useId, useRef, useState } from "react";
import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import { fa } from "./club";
import {
  JALALI_MONTHS,
  formatJalali,
  jalaliFirstWeekday,
  jalaliToGregorian,
  monthLength,
  parseJalaliDate,
  shiftMonth,
  toJalali,
} from "./jalali";

const SHORT_WEEKDAYS = ["ش", "ی", "د", "س", "چ", "پ", "ج"] as const;

type MonthView = { year: number; month: number };

function viewFromDate(date: Date): MonthView {
  const [year, month] = toJalali(date);
  return { year, month };
}

function viewFromText(value: string): MonthView | null {
  try {
    return viewFromDate(parseJalaliDate(value));
  } catch {
    return null;
  }
}

/**
 * A Jalali date input with both a free-text field and a month calendar.
 * The value remains a string so the existing report validation stays in one place.
 */
export function JalaliDateField({
  label,
  value,
  onChange,
  required = true,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
}) {
  const id = useId();
  const calendarId = `${id}-calendar`;
  const root = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<MonthView>(() => viewFromDate(new Date()));

  let selected: Date | null = null;
  try {
    selected = parseJalaliDate(value);
  } catch {
    // Free-text input is allowed to be incomplete while the user is typing.
  }
  const selectedKey = selected ? formatJalali(selected) : "";
  const todayKey = formatJalali(new Date());

  useEffect(() => {
    if (!open) return;
    const nextView = viewFromText(value) ?? viewFromDate(new Date());
    setView(nextView);
  }, [open, value]);

  useEffect(() => {
    if (!open) return;
    const outside = (event: Event) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const keydown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        input.current?.focus();
      }
    };
    window.addEventListener("pointerdown", outside);
    window.addEventListener("keydown", keydown);
    return () => {
      window.removeEventListener("pointerdown", outside);
      window.removeEventListener("keydown", keydown);
    };
  }, [open]);

  const changeMonth = (amount: number) => {
    setView((current) => {
      const [year, month] = shiftMonth(current.year, current.month, amount);
      return { year, month };
    });
  };

  const chooseDate = (date: Date) => {
    onChange(formatJalali(date, true));
    setOpen(false);
    input.current?.focus();
  };

  const firstWeekday = jalaliFirstWeekday(view.year, view.month);
  const daysInMonth = monthLength(view.year, view.month);
  const cells: (number | null)[] = [
    ...Array.from({ length: firstWeekday }, () => null),
    ...Array.from({ length: daysInMonth }, (_, index) => index + 1),
  ];
  while (cells.length % 7) cells.push(null);

  return (
    <div className="text-field jalali-date-field" ref={root}>
      <label className="field-label" htmlFor={id}>{label}</label>
      <div className="jalali-date-control">
        <input
          ref={input}
          id={id}
          value={value}
          required={required}
          autoComplete="off"
          placeholder="۱۴۰۵/۰۹/۰۱"
          dir="ltr"
          aria-haspopup="dialog"
          aria-expanded={open}
          aria-controls={open ? calendarId : undefined}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown") {
              event.preventDefault();
              setOpen(true);
            } else if (event.key === "Escape") {
              setOpen(false);
            }
          }}
        />
        <button
          type="button"
          className="jalali-calendar-button"
          aria-label={`انتخاب ${label} از تقویم`}
          aria-expanded={open}
          aria-controls={open ? calendarId : undefined}
          title="انتخاب از تقویم شمسی"
          onClick={() => setOpen(!open)}
        >
          <CalendarDays size={19} />
        </button>
      </div>
      {open && (
        <div id={calendarId} className="jalali-calendar-popover" role="dialog" aria-label={`تقویم ${label}`} dir="rtl">
          <div className="jalali-calendar-header">
            <button type="button" aria-label="ماه قبل" onClick={() => changeMonth(-1)}><ChevronRight size={18} /></button>
            <strong>{JALALI_MONTHS[view.month - 1]} {fa(view.year)}</strong>
            <button type="button" aria-label="ماه بعد" onClick={() => changeMonth(1)}><ChevronLeft size={18} /></button>
          </div>
          <div className="jalali-calendar-weekdays" aria-hidden="true">
            {SHORT_WEEKDAYS.map((day) => <span key={day}>{day}</span>)}
          </div>
          <div className="jalali-calendar-grid">
            {cells.map((day, index) => {
              if (day === null) return <span key={`empty-${index}`} aria-hidden="true" />;
              const date = jalaliToGregorian(view.year, view.month, day);
              const key = formatJalali(date);
              const selectedDay = key === selectedKey;
              const today = key === todayKey;
              return (
                <button
                  type="button"
                  key={day}
                  className={`jalali-calendar-day ${selectedDay ? "selected" : ""} ${today ? "today" : ""}`}
                  aria-label={`${fa(day)} ${JALALI_MONTHS[view.month - 1]} ${fa(view.year)}`}
                  aria-pressed={selectedDay}
                  onClick={() => chooseDate(date)}
                >
                  {fa(day)}
                </button>
              );
            })}
          </div>
          <div className="jalali-calendar-footer">
            <button type="button" onClick={() => chooseDate(new Date())}>انتخاب امروز</button>
            <span className="muted">یا تاریخ را دستی وارد کنید</span>
          </div>
        </div>
      )}
    </div>
  );
}
