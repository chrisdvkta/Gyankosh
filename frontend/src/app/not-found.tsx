"use client";
import Link from "next/link";
import { button, PageHead } from "@/components/ui";
import { useI18n } from "@/lib/i18n";

export default function NotFound() {
  const { t } = useI18n();
  return (
    <>
      <PageHead title={t("error.page_title")} />
      <Link href="/" className={button.main}>{t("error.page_home")}</Link>
    </>
  );
}
