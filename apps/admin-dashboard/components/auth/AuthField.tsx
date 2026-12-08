import type { InputHTMLAttributes } from "react";

const inputCls =
  "mt-1 w-full rounded-xl border border-line bg-canvas px-3 py-2 text-sm text-ink outline-none focus:border-accent focus:ring-2 focus:ring-accent/20";

interface AuthFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
}

/**
 * Labelled input: the <label> wraps its input, so the accessible name and
 * click-to-focus work without ids. suppressHydrationWarning tolerates the
 * attributes password managers inject before hydration.
 */
export function AuthField({ label, ...inputProps }: AuthFieldProps) {
  return (
    <label className="block" suppressHydrationWarning>
      <span className="block text-xs font-semibold uppercase tracking-wide text-ink-muted">
        {label}
      </span>
      <input {...inputProps} className={inputCls} suppressHydrationWarning />
    </label>
  );
}

export function AuthError({ id, message }: { id: string; message: string | null }) {
  if (!message) return null;
  return (
    <p id={id} role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
      {message}
    </p>
  );
}
