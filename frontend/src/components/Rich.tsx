"use client";
import { Fragment, type ReactNode } from "react";
import { useI18n } from "@/lib/i18n";
import { parseBlocks, parseInline, type Block, type Inline } from "@/lib/text";

type Cite = { has: (n: number) => boolean; go: (n: number) => void };

/** Draws model output. Everything is React text, so markup in a document or an answer cannot run. */
export function Rich({ text, lang, cite }: { text: string; lang?: string; cite?: Cite }) {
  return <div lang={lang} className="exercise-page space-y-[var(--row)] rounded-xl border border-line text-lg">{parseBlocks(text).map((block, index) => <Fragment key={index}>{drawBlock(block, cite)}</Fragment>)}</div>;
}

function drawBlock(block: Block, cite?: Cite): ReactNode {
  const inline = (text: string) => <Line nodes={parseInline(text)} cite={cite} />;
  switch (block.type) {
    case "h":
      return <h3 className="text-xl">{inline(block.text)}</h3>;
    case "code":
      return <pre className="overflow-x-auto font-mono text-base leading-8">{block.text}</pre>;
    case "ul":
      return <ul className="list-disc pl-5">{block.items.map((item, index) => <li key={index}>{inline(item)}</li>)}</ul>;
    case "ol":
      return <ol start={block.start} className={`${block.devanagari ? "[list-style-type:devanagari]" : "list-decimal"} pl-6`}>{block.items.map((item, index) => <li key={index}>{inline(item)}</li>)}</ol>;
    default:
      return <p className="whitespace-pre-line">{inline(block.text)}</p>;
  }
}

function Line({ nodes, cite }: { nodes: Inline[]; cite?: Cite }): ReactNode {
  const { t, num } = useI18n();
  return nodes.map((node, index) => {
    switch (node.type) {
      case "text":
        return <Fragment key={index}>{node.text}</Fragment>;
      case "code":
        return <code key={index} className="font-mono text-base">{node.text}</code>;
      case "strong":
        return <strong key={index}><Line nodes={node.children} cite={cite} /></strong>;
      case "em":
        return <em key={index}><Line nodes={node.children} cite={cite} /></em>;
      case "cite":
        return node.numbers.map((n) =>
          cite?.has(n) ? (
            <button key={`${index}-${n}`} type="button" aria-label={t("ask.go_source", { n })} onClick={() => cite.go(n)} className="relative mx-0.5 inline-block h-6 min-w-6 rounded bg-marker px-1.5 align-baseline text-base leading-6 font-semibold text-on-marker after:absolute after:-inset-2">
              {num(n)}
            </button>
          ) : (
            <Fragment key={`${index}-${n}`}>[{num(n)}]</Fragment>
          ),
        );
    }
  });
}
