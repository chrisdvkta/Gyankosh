"use client";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileText, Upload, X } from "lucide-react";
import { useId, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useConfig } from "@/lib/queries";
import { parseWhole } from "@/lib/text";
import type { Config, SourceParam, SourcePlugin } from "@/lib/types";
import { AdminGate } from "./AdminGate";
import RubberSegment from "./react-bits/RubberSegment";
import { button, card, ErrorNote, Field, field } from "./ui";

export function AddMaterial({ collectionId }: { collectionId: string }) {
  const { t } = useI18n();
  const config = useConfig().data;
  const [from, setFrom] = useState("files");
  if (!config) return null;
  const sources = config.sources.filter((source) => source.importable);
  const source = sources.find((candidate) => candidate.id === from);
  return (
    <section className={`${card} p-5`}>
      <h2 className="mb-3 text-xl">{t("add.title")}</h2>
      <AdminGate>
        {sources.length > 0 && (
          <div className="mb-4 max-w-full overflow-x-auto p-1">
            <RubberSegment
              aria-label={t("add.from")}
              items={[{ value: "files", label: t("add.files") }, ...sources.map(({ id, name }) => ({ value: id, label: name }))]}
              value={from}
              onChange={setFrom}
              size="lg"
              trackColor="var(--sunk)"
              thumbColor="var(--paper)"
              textColor="var(--ink)"
              activeTextColor="var(--ink)"
              className="[&_button]:opacity-100"
            />
          </div>
        )}
        {source ? <ImportForm key={source.id} collectionId={collectionId} source={source} /> : <UploadForm collectionId={collectionId} limits={config.upload} />}
      </AdminGate>
    </section>
  );
}

function UploadForm({ collectionId, limits }: { collectionId: string; limits: Config["upload"] }) {
  const { t, tn } = useI18n();
  const client = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const inputId = useId();
  const [files, setFiles] = useState<File[]>([]);
  const [over, setOver] = useState(false);
  const send = useMutation({
    mutationFn: (good: File[]) => api.upload(collectionId, good),
    onSuccess: () => {
      setFiles([]);
      return client.invalidateQueries({ queryKey: ["jobs", collectionId] });
    },
  });

  const add = (list: FileList | null) => {
    if (!list) return;
    const incoming = [...list];
    send.reset();
    setFiles((current) => [...current, ...incoming.filter((file) => !current.some((other) => other.name === file.name && other.size === file.size))]);
  };
  // One bad file makes the server refuse the whole request, so bad ones are kept out here and explained.
  let room = limits.max_files;
  const checked = files.map((file) => {
    const name = file.name.toLowerCase();
    let problem = "";
    if (!limits.extensions.some((extension) => name.endsWith(extension.toLowerCase()))) problem = name.endsWith(".doc") ? t("add.bad_doc") : t("add.bad_type");
    else if (file.size === 0) problem = t("add.bad_empty");
    else if (file.size > limits.max_file_mb * 1024 * 1024) problem = t("add.bad_size", { mb: limits.max_file_mb });
    else if (room <= 0) problem = t("add.bad_count");
    else room--;
    return { file, problem };
  });
  const good = checked.filter(({ problem }) => !problem).map(({ file }) => file);
  const types = limits.extensions.map((extension) => extension.replace(".", "").toUpperCase()).join(", ");

  return (
    <div>
      <div
        className={`rounded-xl border-2 border-dashed p-5 ${over ? "border-blue bg-sunk" : "border-field"}`}
        onDragOver={(event) => { event.preventDefault(); setOver(true); }}
        onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false); }}
        onDrop={(event) => { event.preventDefault(); setOver(false); if (!send.isPending) add(event.dataTransfer.files); }}
      >
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <Upload aria-hidden className="size-6 shrink-0 text-blue" />
          <span>{t("add.drop")}</span>
          <button type="button" className={button.plain} aria-describedby={`${inputId}-rules`} disabled={send.isPending} onClick={() => input.current?.click()}>{t("add.choose")}</button>
        </div>
        <p id={`${inputId}-rules`} className="mt-2 text-base text-soft">{t("add.rules", { types, mb: limits.max_file_mb, count: limits.max_files })}</p>
        <input ref={input} type="file" hidden multiple accept={limits.extensions.join(",")} onChange={(event) => { add(event.target.files); event.target.value = ""; }} />
      </div>
      {checked.length > 0 && (
        <ul className="mt-3 space-y-2">
          {checked.map(({ file, problem }, index) => (
            <li key={`${file.name}-${file.size}`} className="flex items-center gap-3 rounded-lg bg-ground py-1 pr-1 pl-3">
              <FileText aria-hidden className={`size-5 shrink-0 ${problem ? "text-rose" : "text-blue"}`} />
              <span className="min-w-0 flex-1">
                <span className="line-clamp-2">{file.name}</span>
                {problem && <span className="block text-base text-rose">{problem}</span>}
              </span>
              <button type="button" aria-label={t("add.remove", { name: file.name })} disabled={send.isPending} onClick={() => setFiles((current) => current.filter((_, i) => i !== index))} className="grid size-11 shrink-0 place-items-center rounded-lg hover:bg-sunk">
                <X aria-hidden className="size-5" />
              </button>
            </li>
          ))}
        </ul>
      )}
      {send.isError && <div className="mt-3"><ErrorNote error={send.error} /></div>}
      {files.length > 0 && (
        <button type="button" className={`${button.main} mt-3`} disabled={!good.length || send.isPending} onClick={() => send.mutate(good)}>
          {send.isPending ? t("add.sending") : tn("add.send", good.length)}
        </button>
      )}
      {send.isSuccess && !files.length && <p role="status" className="mt-3 text-leaf">{t("add.started")}</p>}
    </div>
  );
}

const asText = (value: unknown) => (Array.isArray(value) ? value.join(", ") : value === null || value === undefined ? "" : String(value));

function ImportForm({ collectionId, source }: { collectionId: string; source: SourcePlugin }) {
  const { t, maybe } = useI18n();
  const client = useQueryClient();
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(source.params.map((param) => [param.name, asText(param.default)])));
  const [checked, setChecked] = useState(false);
  const run = useMutation({
    mutationFn: (params: Record<string, unknown>) => api.importFrom(collectionId, source.id, params),
    onSuccess: () => client.invalidateQueries({ queryKey: ["jobs", collectionId] }),
  });

  const read = (param: SourceParam): { value?: unknown; error?: string } => {
    const text = (values[param.name] ?? "").trim();
    if (!text) return param.required ? { error: t("error.invalid_input") } : {};
    if (param.type === "integer") {
      const value = parseWhole(text);
      return value === null ? { error: t("add.bad_number") } : { value };
    }
    if (param.type === "string_list") return { value: text.split(/[,\n]/).map((item) => item.trim()).filter(Boolean) };
    return { value: text };
  };

  return (
    <form
      noValidate
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (run.isPending) return;
        setChecked(true);
        const params: Record<string, unknown> = {};
        for (const param of source.params) {
          const { value, error } = read(param);
          if (error) return;
          if (value !== undefined) params[param.name] = value;
        }
        run.mutate(params);
      }}
    >
      <p>
        {maybe(`source.${source.id}.description`, source.description)}
        {source.needs_network && <> <strong>{t("add.network")}</strong></>}
      </p>
      {source.params.map((param) => {
        const key = `source.${source.id}.${param.name}`;
        const help = maybe(`${key}.help`, param.help ?? "");
        const hint = [help, param.type === "string_list" ? t("add.list_hint") : ""].filter(Boolean).join(" ");
        return (
          <Field key={param.name} label={maybe(`${key}.label`, param.label)} optional={!param.required} hint={hint || undefined} error={checked ? read(param).error : undefined}>
            {(props) => (
              <input
                {...props}
                className={field}
                inputMode={param.type === "integer" ? "numeric" : undefined}
                value={values[param.name] ?? ""}
                onChange={(event) => { run.reset(); setValues((current) => ({ ...current, [param.name]: event.target.value })); }}
              />
            )}
          </Field>
        );
      })}
      {run.isError && <ErrorNote error={run.error} />}
      <button className={button.main} disabled={run.isPending}>{run.isPending ? t("add.sending") : t("add.import")}</button>
      {run.isSuccess && <p role="status" className="text-leaf">{t("add.started")}</p>}
    </form>
  );
}
