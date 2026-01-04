"use client";

import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Loader2,
  Lightbulb,
  Beaker,
  BarChart3,
  Copy,
  Check,
  RefreshCw,
  FileText,
} from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { api, type Paper } from "@/lib/api";

interface SummaryModalProps {
  paper: Paper | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

interface ParsedSummary {
  contribution: string;
  methodology: string;
  results: string;
}

export function SummaryModal({ paper, open, onOpenChange }: SummaryModalProps) {
  const [isLoading, setIsLoading] = useState(false);
  const [rawSummary, setRawSummary] = useState<string | null>(null);
  const [parsedSummary, setParsedSummary] = useState<ParsedSummary | null>(
    null
  );
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Parse the summary into sections
  const parseSummary = (text: string): ParsedSummary => {
    // Try to extract structured sections from the summary
    const sections: ParsedSummary = {
      contribution: "",
      methodology: "",
      results: "",
    };

    // Look for section markers (case-insensitive)
    const lowerText = text.toLowerCase();
    const contributionMatch = lowerText.match(
      /(?:contribution|key contribution|main contribution)[:\s]*(.+?)(?=(?:methodology|method|approach|results|conclusion)|$)/
    );
    const methodologyMatch = lowerText.match(
      /(?:methodology|method|approach)[:\s]*(.+?)(?=(?:results|findings|conclusion)|$)/
    );
    const resultsMatch = lowerText.match(
      /(?:results|findings|conclusion)[:\s]*(.+?)$/
    );

    if (contributionMatch) {
      sections.contribution = contributionMatch[1].trim();
    }
    if (methodologyMatch) {
      sections.methodology = methodologyMatch[1].trim();
    }
    if (resultsMatch) {
      sections.results = resultsMatch[1].trim();
    }

    // If no sections found, split the text roughly into thirds
    if (!sections.contribution && !sections.methodology && !sections.results) {
      const sentences = text.split(/[.!?]+/).filter((s) => s.trim());
      const third = Math.ceil(sentences.length / 3);
      sections.contribution = sentences.slice(0, third).join(". ").trim() + ".";
      sections.methodology =
        sentences
          .slice(third, third * 2)
          .join(". ")
          .trim() + ".";
      sections.results =
        sentences
          .slice(third * 2)
          .join(". ")
          .trim() + ".";
    }

    return sections;
  };

  useEffect(() => {
    if (open && paper && !rawSummary) {
      generateSummary();
    }
  }, [open, paper]);

  // Reset state when paper changes
  useEffect(() => {
    setRawSummary(null);
    setParsedSummary(null);
    setError(null);
  }, [paper?.paper_id]);

  const generateSummary = async () => {
    if (!paper) return;

    setIsLoading(true);
    setError(null);

    try {
      const response = await api.summarize(paper.paper_id);
      setRawSummary(response.summary);
      setParsedSummary(parseSummary(response.summary));
    } catch (err) {
      console.error("Error generating summary:", err);
      const errorMessage =
        err instanceof Error ? err.message : "Failed to generate summary";
      setError(errorMessage);
    } finally {
      setIsLoading(false);
    }
  };

  const copyFullSummary = async () => {
    if (!rawSummary || !paper) return;

    const fullText = `# Summary: ${paper.title}\n\n${rawSummary}`;

    await navigator.clipboard.writeText(fullText);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const sections = parsedSummary
    ? [
        {
          icon: <Lightbulb className="h-5 w-5" />,
          title: "Contribution",
          content: parsedSummary.contribution || "See full summary below.",
          color: "text-yellow-500",
        },
        {
          icon: <Beaker className="h-5 w-5" />,
          title: "Methodology",
          content: parsedSummary.methodology || "See full summary below.",
          color: "text-blue-500",
        },
        {
          icon: <BarChart3 className="h-5 w-5" />,
          title: "Results",
          content: parsedSummary.results || "See full summary below.",
          color: "text-green-500",
        },
      ]
    : [];

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-hidden flex flex-col">
        <DialogHeader>
          <DialogTitle className="pr-8 line-clamp-2">
            {paper?.title}
          </DialogTitle>
          <DialogDescription className="flex items-center gap-2">
            <FileText className="h-4 w-4" />
            AI-Generated Summary
            {rawSummary && (
              <span className="text-xs text-muted-foreground">
                • Based on paper content
              </span>
            )}
          </DialogDescription>
        </DialogHeader>

        <div className="flex-1 overflow-y-auto pr-2">
          {isLoading ? (
            <div className="space-y-6 py-4">
              {[1, 2, 3].map((i) => (
                <div key={i} className="space-y-2">
                  <div className="flex items-center gap-2">
                    <Skeleton className="h-5 w-5 rounded" />
                    <Skeleton className="h-5 w-32" />
                  </div>
                  <Skeleton className="h-4 w-full" />
                  <Skeleton className="h-4 w-full" />
                  <Skeleton className="h-4 w-3/4" />
                </div>
              ))}
            </div>
          ) : error ? (
            <div className="py-8 text-center">
              <p className="text-destructive mb-4">{error}</p>
              <Button onClick={generateSummary} variant="outline">
                <RefreshCw className="h-4 w-4 mr-2" />
                Try Again
              </Button>
            </div>
          ) : parsedSummary ? (
            <AnimatePresence>
              <div className="space-y-6 py-4">
                {sections.map((section, index) => (
                  <motion.div
                    key={section.title}
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: index * 0.1 }}
                    className="space-y-2"
                  >
                    <div className={`flex items-center gap-2 ${section.color}`}>
                      {section.icon}
                      <h3 className="font-semibold">{section.title}</h3>
                    </div>
                    <p className="text-sm text-muted-foreground leading-relaxed pl-7">
                      {section.content}
                    </p>
                    {index < sections.length - 1 && (
                      <Separator className="mt-4" />
                    )}
                  </motion.div>
                ))}

                {/* Show raw summary if parsing didn't work well */}
                {rawSummary &&
                  (!parsedSummary.contribution ||
                    !parsedSummary.methodology ||
                    !parsedSummary.results) && (
                    <>
                      <Separator className="mt-4" />
                      <div className="space-y-2">
                        <h3 className="font-semibold text-muted-foreground">
                          Full Summary
                        </h3>
                        <p className="text-sm text-muted-foreground leading-relaxed whitespace-pre-wrap">
                          {rawSummary}
                        </p>
                      </div>
                    </>
                  )}
              </div>
            </AnimatePresence>
          ) : null}
        </div>

        {/* Actions */}
        {(rawSummary || error) && (
          <div className="flex items-center justify-between pt-4 border-t">
            <Button
              variant="outline"
              size="sm"
              onClick={generateSummary}
              disabled={isLoading}
            >
              <RefreshCw
                className={`h-4 w-4 mr-2 ${isLoading ? "animate-spin" : ""}`}
              />
              Regenerate
            </Button>
            {rawSummary && (
              <Button variant="outline" size="sm" onClick={copyFullSummary}>
                {copied ? (
                  <>
                    <Check className="h-4 w-4 mr-2 text-green-500" />
                    Copied!
                  </>
                ) : (
                  <>
                    <Copy className="h-4 w-4 mr-2" />
                    Copy Summary
                  </>
                )}
              </Button>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
