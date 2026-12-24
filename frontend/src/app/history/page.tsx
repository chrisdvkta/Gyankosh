"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { NeedsProfile } from "@/components/Documents";
import { button, card, DeleteButton, Empty, ErrorNote, Loading, PageHead } from "@/components/ui";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useProfile } from "@/lib/profile";

export default function HistoryPage() {
  const { t, tn, date } = useI18n();
  const client = useQueryClient();
  const profile = useProfile();
  const sessions = useQuery({ queryKey: ["sessions", profile?.id], queryFn: api.sessions, enabled: Boolean(profile) });
  return (
    <>
      <PageHead title={t("history.title")} lead={t("history.lead")} />
      {!profile ? <NeedsProfile help={t("history.guest_help")} />
        : sessions.isPending ? <Loading />
        : !sessions.data ? <ErrorNote error={sessions.error} onRetry={() => sessions.refetch()} />
        : sessions.data.length === 0 ? <Empty title={t("history.empty")} actions={<Link href="/ask/" className={button.main}>{t("ask.title")}</Link>}>{t("history.empty_help")}</Empty>
        : (
          <ul className="space-y-3">
            {sessions.data.map((session) => (
              <li key={session.id} className={`${card} flex items-center gap-2 pr-2`}>
                <Link href={`/ask/?session=${encodeURIComponent(session.id)}`} className="min-w-0 flex-1 rounded-xl p-4 hover:bg-sunk">
                  <span className="line-clamp-2 font-semibold">{session.title || t("history.untitled")}</span>
                  <span className="text-base text-soft">{date(session.updated_at)} · {tn("history.messages", session.message_count)}</span>
                </Link>
                <DeleteButton
                  iconOnly
                  label={`${t("history.delete")}: ${session.title || t("history.untitled")}`}
                  title={t("history.delete_title")}
                  body={t("history.delete_body")}
                  onDelete={() => api.deleteSession(session.id)}
                  onDeleted={() => client.invalidateQueries({ queryKey: ["sessions"] })}
                />
              </li>
            ))}
          </ul>
        )}
    </>
  );
}
