import { useEffect, useId, useRef, type ReactNode } from "react";
import { Save, X, type LucideIcon } from "lucide-react";

export function Dialog({ title, children, close }: { title: string; children: ReactNode; close: () => void }) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={dialog}
      className="dialog"
      aria-labelledby={id}
      onCancel={close}
      onClick={(event) => {
        if (event.target === dialog.current) close();
      }}
    >
      <div className="dialog-inner">
        <div className="flex items-center justify-between gap-4 mb-5">
          <h2 id={id}>{title}</h2>
          <button className="icon-btn" aria-label="بستن" type="button" onClick={close}>
            <X size={19} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

export function Heading({
  title,
  description,
  icon: Icon,
}: {
  title: string;
  description: string;
  icon: LucideIcon;
}) {
  return (
    <div className="panel-heading">
      <div className="heading-icon">
        <Icon />
      </div>
      <div>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </div>
  );
}

export function Actions({ cancel, submit = "ذخیره تغییرات" }: { cancel: () => void; submit?: string }) {
  return (
    <div className="actions">
      <button type="submit" className="btn primary">
        <Save size={18} />
        {submit}
      </button>
      <button type="button" className="btn secondary" onClick={cancel}>
        انصراف
      </button>
    </div>
  );
}

export function TextField({
  label,
  value,
  onChange,
  numeric,
  signed = false,
  readOnly = false,
  optional,
  password,
  placeholder,
  maxLength = 70,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  numeric?: boolean;
  signed?: boolean;
  readOnly?: boolean;
  optional?: boolean;
  password?: boolean;
  placeholder?: string;
  maxLength?: number;
}) {
  return (
    <label className="text-field">
      <span className="field-label">{label}</span>
      <input
        value={value}
        type={password ? "password" : "text"}
        autoComplete={password ? "current-password" : undefined}
        required={!optional}
        readOnly={readOnly}
        maxLength={maxLength}
        onChange={(event) => onChange(event.target.value)}
        inputMode={numeric ? "numeric" : "text"}
        pattern={numeric ? `${signed ? "-?" : ""}[0-9۰-۹٠-٩]+` : ".*\\S.*"}
        placeholder={placeholder}
        title={numeric ? "فقط عدد وارد کنید" : label}
      />
    </label>
  );
}
