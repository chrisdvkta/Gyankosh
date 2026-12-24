"use client";
import { button, ErrorNote } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

export default function PageError({ error }: { error: Error }) {
  const { t } = useI18n();
  return (
    <div className="space-y-4">
      <ErrorNote error={error} message={t("error.crash")} />
      <button type="button" className={button.main} onClick={() => window.location.reload()}>{t("action.retry")}</button>
    </div>
  );
}
