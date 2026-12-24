"use client";
import { AlertTriangle, ChevronDown, Trash2, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type ComponentProps, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useConfig } from "@/lib/queries";
import { AdminGate } from "./AdminGate";

const base = "inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-4 py-1.5 text-center font-semibold transition-colors disabled:border disabled:border-line disabled:bg-sunk disabled:text-soft";
export const button = {
  main: `${base} bg-blue text-on-blue hover:not-disabled:bg-ink hover:not-disabled:text-paper`,
  plain: `${base} border border-field bg-paper text-ink hover:not-disabled:bg-sunk`,
  danger: `${base} bg-rose text-paper hover:not-disabled:bg-ink`,
  text: "inline-flex min-h-11 items-center gap-1.5 rounded font-semibold text-blue underline-offset-4 hover:underline",
};
export const field = "min-h-11 w-full rounded-lg border border-field bg-paper px-3 py-2 text-ink placeholder:text-soft";
export const card = "rounded-xl border border-line bg-paper";

export function PageHead({ title, lead, lang, children }: { title: string; lead?: string; lang?: string; children?: ReactNode }) {
  const app = useConfig().data?.app_name;
  return (
    <header className="mb-6">
      <title>{app ? `${title} · ${app}` : title}</title>
      <h1 className="text-3xl" lang={lang}>{title}</h1>
      {lead && <p className="mt-1 max-w-prose text-soft">{lead}</p>}
      {children}
    </header>
  );
}

export function Loading({ label }: { label?: string }) {
  const { t } = useI18n();
  return <p role="status" className="py-6 text-soft">{label ?? t("app.loading")}</p>;
}

export function Empty({ title, children, actions }: { title: string; children?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="rounded-xl border-2 border-dashed border-line px-5 py-8">
      <h2 className="text-xl">{title}</h2>
      {children && <p className="mt-1 max-w-prose text-soft">{children}</p>}
      {actions && <div className="mt-4 flex flex-wrap gap-3">{actions}</div>}
    </div>
  );
}

/** Says what went wrong in the reader's language. The server's own (English) text is one click away. */
export function ErrorNote({ error, message, onRetry }: { error: unknown; message?: string; onRetry?: () => void }) {
  const i18n = useI18n();
  const detail = error instanceof ApiError && error.code !== "offline" && error.message ? i18n.server(error.message) : null;
  // For these the server says exactly what is wrong, so that comes first when the reader can read it.
  const direct = !message && error instanceof ApiError && ["invalid_input", "conflict"].includes(error.code) && detail?.lang === i18n.locale;
  return (
    <div role="alert" className="flex gap-3 rounded-xl bg-rose-wash p-4">
      <AlertTriangle aria-hidden className="mt-0.5 size-5 shrink-0 text-rose" />
      <div className="min-w-0">
        <p>{direct ? detail?.text : (message ?? i18n.error(error))}</p>
        {detail && !direct && (
          <details className="mt-1 text-soft">
            <summary>{i18n.t("error.detail")}</summary>
            <p lang={detail.lang}>{detail.text}</p>
          </details>
        )}
        {onRetry && <button type="button" className={`${button.plain} mt-3`} onClick={onRetry}>{i18n.t("action.retry")}</button>}
      </div>
    </div>
  );
}

export function LoadMore({ query }: { query: { hasNextPage: boolean; isFetchingNextPage: boolean; isFetchNextPageError: boolean; error: unknown; fetchNextPage: () => unknown } }) {
  const { t } = useI18n();
  if (query.isFetchNextPageError) return <ErrorNote error={query.error} onRetry={() => query.fetchNextPage()} />;
  if (!query.hasNextPage) return null;
  return (
    <button type="button" className={button.plain} disabled={query.isFetchingNextPage} onClick={() => query.fetchNextPage()}>
      {query.isFetchingNextPage ? t("app.loading") : t("action.more")}
    </button>
  );
}

export function Field({ label, hint, optional, error, children }: { label: string; hint?: string; optional?: boolean; error?: string; children: (props: { id: string; "aria-describedby"?: string; "aria-invalid"?: true }) => ReactNode }) {
  const { t } = useI18n();
  const id = useId();
  const note = error ?? hint;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block font-semibold">
        {label}
        {optional && <span className="font-normal text-soft"> ({t("collection.optional")})</span>}
      </label>
      {children({ id, "aria-describedby": note ? `${id}-note` : undefined, "aria-invalid": error ? true : undefined })}
      {note && <p id={`${id}-note`} className={`mt-1 text-base ${error ? "text-rose" : "text-soft"}`}>{note}</p>}
    </div>
  );
}

export function Select(props: ComponentProps<"select">) {
  return (
    <span className="relative block">
      <select {...props} className={`${field} appearance-none truncate pr-10`} />
      <ChevronDown aria-hidden className="pointer-events-none absolute top-1/2 right-3 size-5 -translate-y-1/2" />
    </span>
  );
}

export function Dialog({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const { t } = useI18n();
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (open && dialog && !dialog.open) dialog.showModal();
    else if (!open && dialog?.open) dialog.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby={id} className={`${card} m-auto max-h-[calc(100dvh-2rem)] w-[min(32rem,calc(100vw-2rem))] overflow-y-auto p-5 text-ink backdrop:bg-black/60`}>
      {open && (
        <>
          <div className="mb-4 flex items-start justify-between gap-3">
            <h2 id={id} className="min-w-0 text-xl">{title}</h2>
            <button type="button" aria-label={t("action.close")} onClick={onClose} className="-mt-2 -mr-2 grid size-11 shrink-0 place-items-center rounded-lg hover:bg-sunk">
              <X aria-hidden className="size-5" />
            </button>
          </div>
          {children}
        </>
      )}
    </dialog>
  );
}

export function DeleteButton({ label, title, body, onDelete, onDeleted, admin = false, iconOnly = false }: {
  label: string; title: string; body: string; onDelete: () => Promise<unknown>; onDeleted?: () => void; admin?: boolean; iconOnly?: boolean;
}) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      await onDelete();
    } catch (reason) {
      // Someone else deleted it first: the result is what was asked for.
      if (!(reason instanceof ApiError && reason.code === "not_found")) {
        setError(reason);
        setBusy(false);
        return;
      }
    }
    setBusy(false);
    setOpen(false);
    onDeleted?.();
  };
  const confirm = (
    <div className="flex flex-wrap justify-end gap-3">
      <button type="button" className={button.plain} onClick={() => setOpen(false)}>{t("action.cancel")}</button>
      <button type="button" className={button.danger} disabled={busy} onClick={run}>{t("action.delete")}</button>
    </div>
  );
  return (
    <>
      <button
        type="button"
        aria-label={iconOnly ? label : undefined}
        title={iconOnly ? label : undefined}
        className={iconOnly ? "grid size-11 shrink-0 place-items-center rounded-lg text-soft hover:bg-rose-wash hover:text-rose" : button.plain}
        onClick={() => { setError(null); setOpen(true); }}
      >
        <Trash2 aria-hidden className="size-5" />
        {!iconOnly && label}
      </button>
      <Dialog open={open} onClose={() => setOpen(false)} title={title}>
        <p className="mb-5">{body}</p>
        {error !== null && <div className="mb-4"><ErrorNote error={error} /></div>}
        {admin ? <AdminGate>{confirm}</AdminGate> : confirm}
      </Dialog>
    </>
  );
}
