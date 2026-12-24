"use client";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { Conversation } from "@/components/Conversation";
import { button, ErrorNote, Loading, PageHead } from "@/components/ui";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useProfile } from "@/lib/profile";

export default function AskPage() {
  const params = useSearchParams();
  const profile = useProfile()?.id ?? "";
  const session = params.get("session") ?? "";
  const collection = params.get("collection") ?? "";
  const document = params.get("document") ?? "";
  const address = [profile, session, collection, document].join("\n");

  // A new conversation gets its session id after the first answer. The address then changes to that id,
  // but the conversation on screen must stay; any other change of address starts afresh.
  const [open, setOpen] = useState({ key: 0, address, stored: session, created: "" });
  if (open.address !== address) {
    const same = open.created !== "" && address === [profile, open.created, "", ""].join("\n");
    setOpen(same ? { ...open, address } : { key: open.key + 1, address, stored: session, created: "" });
  }
  const restart = () => {
    window.history.replaceState(null, "", "/ask/");
    setOpen({ key: open.key + 1, address: [profile, "", "", ""].join("\n"), stored: "", created: "" });
  };
  const created = (id: string) => {
    setOpen((current) => ({ ...current, created: id }));
    window.history.replaceState(null, "", `/ask/?session=${encodeURIComponent(id)}`);
  };

  if (open.stored) return <Stored key={open.key} id={open.stored} onNew={restart} onSession={created} />;
  return <Conversation key={open.key} collection={collection} document={document} onNew={restart} onSession={created} />;
}

function Stored({ id, onNew, onSession }: { id: string; onNew: () => void; onSession: (id: string) => void }) {
  const { t } = useI18n();
  const profile = useProfile()?.id;
  // Never cached: the conversation may have grown since it was last opened.
  const stored = useQuery({ queryKey: ["session", profile, id], queryFn: () => api.session(id), gcTime: 0, staleTime: Infinity });
  if (stored.data) {
    const { collection_id, document_id, messages } = stored.data;
    return <Conversation session={id} collection={collection_id ?? ""} document={document_id ?? ""} messages={messages} onNew={onNew} onSession={onSession} />;
  }
  return (
    <>
      <PageHead title={t("ask.title")} />
      {stored.isError ? (
        <div className="space-y-4">
          <ErrorNote error={stored.error} />
          <button type="button" className={button.plain} onClick={onNew}>{t("ask.new")}</button>
        </div>
      ) : <Loading />}
    </>
  );
}
