"use client";
import { useState, type ReactNode } from "react";
import { useI18n } from "@/lib/i18n";
import { setPref, usePref } from "@/lib/prefs";
import { useConfig } from "@/lib/queries";
import { button, Field, field } from "./ui";

/** Asks for the teacher code when the server wants one. The content stays mounted so that nothing typed is lost. */
export function AdminGate({ children }: { children: ReactNode }) {
  const { t } = useI18n();
  const required = useConfig().data?.admin_required ?? false;
  const token = usePref("adminToken");
  const [tried, setTried] = useState(false);
  const [code, setCode] = useState("");
  const locked = required && !token;
  return (
    <>
      {locked && (
        <form
          className="space-y-3 rounded-xl bg-amber-wash p-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (!code.trim()) return;
            setTried(true);
            setPref("adminToken", code.trim());
            setCode("");
          }}
        >
          <h3 className="text-lg">{t("teacher.title")}</h3>
          <p>{t("teacher.help")}</p>
          <Field label={t("teacher.code")} error={tried ? t("teacher.wrong") : undefined}>
            {(props) => <input {...props} type="password" autoComplete="off" className={field} value={code} onChange={(e) => setCode(e.target.value)} />}
          </Field>
          <button className={button.main} disabled={!code.trim()}>{t("teacher.enter")}</button>
        </form>
      )}
      <div hidden={locked}>{children}</div>
    </>
  );
}
