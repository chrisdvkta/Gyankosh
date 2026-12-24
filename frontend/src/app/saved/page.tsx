"use client";
import { DocumentCard, NeedsProfile } from "@/components/Documents";
import { Empty, ErrorNote, Loading, PageHead } from "@/components/ui";
import { useI18n } from "@/lib/i18n";
import { useProfile } from "@/lib/profile";
import { useSaved } from "@/lib/queries";

export default function SavedPage() {
  const { t } = useI18n();
  const profile = useProfile();
  const saved = useSaved();
  return (
    <>
      <PageHead title={t("saved.title")} lead={t("saved.lead")} />
      {!profile ? <NeedsProfile help={t("saved.guest_help")} />
        : saved.isPending ? <Loading />
        : !saved.data ? <ErrorNote error={saved.error} onRetry={() => saved.refetch()} />
        : saved.data.length === 0 ? <Empty title={t("saved.empty")}>{t("saved.empty_help")}</Empty>
        : <ul className="space-y-3">{saved.data.map((doc) => <DocumentCard key={doc.id} doc={doc} />)}</ul>}
    </>
  );
}
