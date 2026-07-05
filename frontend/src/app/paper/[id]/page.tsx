"use client";

import { useState, useEffect } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  ArrowLeft,
  Calendar,
  Users,
  ExternalLink,
  Download,
  Copy,
  Check,
  MessageSquare,
  FileText,
  Loader2,
  ChevronRight,
  Sparkles,
  Maximize2,
  Minimize2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { ChatDrawer } from "@/components/chat/ChatDrawer";
import { SummaryModal } from "@/components/paper/SummaryModal";
import { BookmarkButton } from "@/components/paper/BookmarkButton";
import { api, type Paper, type RelatedPaper } from "@/lib/api";

// Quick questions for Q&A
const quickQuestions = [
  "What is the main contribution?",
  "What methodology does this paper use?",
  "What are the key results?",
  "What are the limitations?",
];

export default function PaperDetailPage() {
  const params = useParams();
  const id = params.id as string;

  const [paper, setPaper] = useState<Paper | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [summaryOpen, setSummaryOpen] = useState(false);
  const [pdfFullscreen, setPdfFullscreen] = useState(false);
  const [pdfLoading, setPdfLoading] = useState(true);
  const [relatedPapers, setRelatedPapers] = useState<RelatedPaper[]>([]);
  const [relatedLoading, setRelatedLoading] = useState(false);

  useEffect(() => {
    const fetchPaper = async () => {
      if (!id) return;

      setIsLoading(true);
      setError(null);

      try {
        const response = await api.getPaper(id);
        setPaper(response);
      } catch (err) {
        console.error("Error fetching paper:", err);
        if (err instanceof Error) {
          setError(err.message);
        } else {
          setError("Failed to load paper");
        }
      } finally {
        setIsLoading(false);
      }
    };

    fetchPaper();
  }, [id]);

  // Fetch related papers
  useEffect(() => {
    const fetchRelatedPapers = async () => {
      if (!id) return;

      setRelatedLoading(true);
      try {
        const related = await api.getRelatedPapers(id, 5);
        setRelatedPapers(related);
      } catch (err) {
        console.error("Error fetching related papers:", err);
      } finally {
        setRelatedLoading(false);
      }
    };

    fetchRelatedPapers();
  }, [id]);

  const copyBibTeX = async () => {
    if (!paper) return;

    const year = paper.published
      ? new Date(paper.published).getFullYear()
      : "N/A";
    const authorStr = paper.authors?.join(" and ") || "Unknown";

    const bibtex = `@article{${paper.paper_id.replace(/[^a-zA-Z0-9]/g, "")},
  title={${paper.title}},
  author={${authorStr}},
  journal={arXiv preprint arXiv:${paper.paper_id}},
  year={${year}}
}`;

    await navigator.clipboard.writeText(bibtex);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  // Helper functions
  const formatDate = (dateStr?: string | null) => {
    if (!dateStr) return "N/A";
    try {
      return new Date(dateStr).toLocaleDateString("en-US", {
        year: "numeric",
        month: "long",
        day: "numeric",
      });
    } catch {
      return "N/A";
    }
  };

  const getArxivUrl = (paperId: string) => `https://arxiv.org/abs/${paperId}`;
  // Remove version suffix for PDF URL (e.g., 2512.16280v2 -> 2512.16280)
  const getPdfUrl = (paperId: string) => {
    const baseId = paperId.replace(/v\d+$/, "");
    return `https://arxiv.org/pdf/${baseId}`;
  };

  if (isLoading) {
    return (
      <div className="container mx-auto px-4 py-8">
        {/* Breadcrumb Skeleton */}
        <Skeleton className="h-5 w-48 mb-8" />

        <div className="grid grid-cols-1 lg:grid-cols-[1fr,320px] gap-8">
          <div className="space-y-6">
            {/* Header Skeleton */}
            <div className="space-y-4">
              <div className="flex gap-2">
                <Skeleton className="h-6 w-16" />
                <Skeleton className="h-6 w-16" />
              </div>
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-3/4" />
              <Skeleton className="h-5 w-2/3" />
              <div className="flex gap-2">
                <Skeleton className="h-10 w-32" />
                <Skeleton className="h-10 w-32" />
                <Skeleton className="h-10 w-32" />
              </div>
            </div>

            {/* Content Skeleton */}
            <Skeleton className="h-[400px] w-full" />
          </div>

          {/* Sidebar Skeleton */}
          <div className="space-y-6">
            <Skeleton className="h-[200px] w-full" />
            <Skeleton className="h-[200px] w-full" />
          </div>
        </div>
      </div>
    );
  }

  if (error || !paper) {
    return (
      <div className="container mx-auto px-4 py-8 text-center">
        <h1 className="text-2xl font-bold mb-4">
          {error || "Paper not found"}
        </h1>
        <p className="text-muted-foreground mb-6">
          The paper you&apos;re looking for doesn&apos;t exist or couldn&apos;t be loaded.
        </p>
        <Link href="/">
          <Button>
            <ArrowLeft className="h-4 w-4 mr-2" />
            Back to Home
          </Button>
        </Link>
      </div>
    );
  }

  // Get categories to display
  const displayCategories = paper.categories?.length
    ? paper.categories
    : paper.primary_category
    ? [paper.primary_category]
    : [];

  const pdfUrl = getPdfUrl(paper.paper_id);

  return (
    <div className="container mx-auto px-4 py-8">
      {/* Breadcrumb */}
      <nav className="flex items-center gap-2 text-sm text-muted-foreground mb-8">
        <Link href="/" className="hover:text-foreground transition-colors">
          Home
        </Link>
        <ChevronRight className="h-4 w-4" />
        <Link
          href="/search"
          className="hover:text-foreground transition-colors"
        >
          Search
        </Link>
        <ChevronRight className="h-4 w-4" />
        <span className="text-foreground truncate max-w-[200px]">
          {paper.paper_id}
        </span>
      </nav>

      <div className="grid grid-cols-1 lg:grid-cols-[1fr,320px] gap-8">
        {/* Main Content */}
        <div className="min-w-0">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
          >
            {/* Paper Header */}
            <header className="mb-8">
              {/* Categories */}
              <div className="flex flex-wrap gap-2 mb-4">
                {displayCategories.map((cat) => (
                  <Link key={cat} href={`/search?categories=${cat}`}>
                    <Badge
                      variant="secondary"
                      className="hover:bg-primary/20 cursor-pointer"
                    >
                      {cat}
                    </Badge>
                  </Link>
                ))}
              </div>

              {/* Title */}
              <h1 className="text-3xl md:text-4xl font-bold tracking-tight mb-4">
                {paper.title}
              </h1>

              {/* Authors */}
              {paper.authors && paper.authors.length > 0 && (
                <div className="flex items-start gap-2 mb-4">
                  <Users className="h-5 w-5 text-muted-foreground flex-shrink-0 mt-0.5" />
                  <div className="flex flex-wrap gap-x-2 gap-y-1">
                    {paper.authors.map((author, i) => (
                      <span key={author}>
                        <Link
                          href={`/search?q=${encodeURIComponent(author)}`}
                          className="text-primary hover:underline"
                        >
                          {author}
                        </Link>
                        {i < paper.authors!.length - 1 && ", "}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* Meta info */}
              <div className="flex flex-wrap items-center gap-4 text-sm text-muted-foreground mb-6">
                <span className="flex items-center gap-1">
                  <Calendar className="h-4 w-4" />
                  Published {formatDate(paper.published)}
                </span>
                <span>arXiv:{paper.paper_id}</span>
              </div>

              {/* Action Buttons */}
              <div className="flex flex-wrap gap-3">
                <Button asChild>
                  <a href={pdfUrl} target="_blank" rel="noopener noreferrer">
                    <Download className="h-4 w-4 mr-2" />
                    Download PDF
                  </a>
                </Button>
                <Button variant="outline" onClick={copyBibTeX}>
                  {copied ? (
                    <>
                      <Check className="h-4 w-4 mr-2 text-green-500" />
                      Copied!
                    </>
                  ) : (
                    <>
                      <Copy className="h-4 w-4 mr-2" />
                      Export BibTeX
                    </>
                  )}
                </Button>
                <Button variant="outline" asChild>
                  <a
                    href={getArxivUrl(paper.paper_id)}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <ExternalLink className="h-4 w-4 mr-2" />
                    arXiv
                  </a>
                </Button>
                <BookmarkButton
                  paperId={paper.paper_id}
                  variant="outline"
                  showText
                />
              </div>
            </header>

            {/* Tabs */}
            <Tabs defaultValue="abstract" className="w-full">
              <TabsList className="mb-6">
                <TabsTrigger value="abstract">Abstract</TabsTrigger>
                <TabsTrigger value="pdf">
                  <FileText className="h-4 w-4 mr-2" />
                  PDF
                </TabsTrigger>
                <TabsTrigger value="qa">Q&A</TabsTrigger>
              </TabsList>

              <TabsContent value="abstract" className="space-y-6">
                <Card>
                  <CardContent className="pt-6">
                    <p className="text-lg leading-relaxed whitespace-pre-line">
                      {paper.abstract}
                    </p>
                  </CardContent>
                </Card>

                {/* Generate Summary Button */}
                <Button
                  onClick={() => setSummaryOpen(true)}
                  className="w-full sm:w-auto"
                >
                  <Sparkles className="h-4 w-4 mr-2" />
                  Generate AI Summary
                </Button>
              </TabsContent>

              <TabsContent value="pdf" className="space-y-4">
                {/* PDF Viewer Controls */}
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Badge variant="outline">
                      <FileText className="h-3 w-3 mr-1" />
                      PDF Viewer
                    </Badge>
                    {pdfLoading && (
                      <div className="flex items-center gap-2 text-sm text-muted-foreground">
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Loading PDF...
                      </div>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setPdfFullscreen(!pdfFullscreen)}
                    >
                      {pdfFullscreen ? (
                        <>
                          <Minimize2 className="h-4 w-4 mr-2" />
                          Exit Fullscreen
                        </>
                      ) : (
                        <>
                          <Maximize2 className="h-4 w-4 mr-2" />
                          Fullscreen
                        </>
                      )}
                    </Button>
                    <Button variant="outline" size="sm" asChild>
                      <a
                        href={pdfUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        <ExternalLink className="h-4 w-4 mr-2" />
                        Open in New Tab
                      </a>
                    </Button>
                  </div>
                </div>

                {/* PDF Embed */}
                <Card
                  className={`overflow-hidden transition-all duration-300 ${
                    pdfFullscreen
                      ? "fixed inset-4 z-50 m-0 rounded-lg"
                      : "relative"
                  }`}
                >
                  {pdfFullscreen && (
                    <div className="absolute top-4 right-4 z-10">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => setPdfFullscreen(false)}
                      >
                        <Minimize2 className="h-4 w-4 mr-2" />
                        Exit Fullscreen
                      </Button>
                    </div>
                  )}
                  <div
                    className={`relative ${
                      pdfFullscreen ? "h-full" : "h-[800px]"
                    }`}
                  >
                    {/* Loading overlay */}
                    {pdfLoading && (
                      <div className="absolute inset-0 flex items-center justify-center bg-background/80 z-10">
                        <div className="flex flex-col items-center gap-4">
                          <Loader2 className="h-8 w-8 animate-spin text-primary" />
                          <p className="text-sm text-muted-foreground">
                            Loading PDF from arXiv...
                          </p>
                        </div>
                      </div>
                    )}
                    <iframe
                      src={pdfUrl}
                      className="w-full h-full border-0"
                      title={`PDF: ${paper.title}`}
                      onLoad={() => setPdfLoading(false)}
                    />
                  </div>
                </Card>

                {/* Fallback notice */}
                <p className="text-sm text-muted-foreground text-center">
                  If the PDF doesn&apos;t load, you can{" "}
                  <a
                    href={pdfUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-primary hover:underline"
                  >
                    open it directly on arXiv
                  </a>
                  .
                </p>
              </TabsContent>

              <TabsContent value="qa" className="space-y-6">
                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <MessageSquare className="h-5 w-5" />
                      Ask Questions
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <p className="text-muted-foreground">
                      Use our AI to ask questions about this paper. Get instant
                      answers based on the paper&apos;s content.
                    </p>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {quickQuestions.map((q) => (
                        <Button
                          key={q}
                          variant="outline"
                          className="justify-start h-auto py-3 text-left"
                          onClick={() => setChatOpen(true)}
                        >
                          {q}
                        </Button>
                      ))}
                    </div>

                    <Separator />

                    <Button
                      onClick={() => setChatOpen(true)}
                      className="w-full"
                    >
                      <MessageSquare className="h-4 w-4 mr-2" />
                      Open Chat
                    </Button>
                  </CardContent>
                </Card>
              </TabsContent>
            </Tabs>
          </motion.div>
        </div>

        {/* Sidebar */}
        <aside className="space-y-6">
          {/* Quick Stats */}
          <motion.div
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.1 }}
          >
            <Card>
              <CardHeader>
                <CardTitle className="text-lg">Quick Stats</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Published</span>
                  <span className="font-medium">
                    {formatDate(paper.published)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Paper ID</span>
                  <span className="font-medium font-mono text-sm">
                    {paper.paper_id}
                  </span>
                </div>
                <Separator />
                <div>
                  <span className="text-muted-foreground text-sm">
                    Categories
                  </span>
                  <div className="flex flex-wrap gap-1 mt-2">
                    {displayCategories.map((cat) => (
                      <Badge key={cat} variant="outline" className="text-xs">
                        {cat}
                      </Badge>
                    ))}
                  </div>
                </div>
              </CardContent>
            </Card>
          </motion.div>

          {/* Quick Actions */}
          <motion.div
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.2 }}
          >
            <Card>
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-primary" />
                  Ask about this paper
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                {quickQuestions.slice(0, 3).map((q) => (
                  <Button
                    key={q}
                    variant="ghost"
                    size="sm"
                    className="w-full justify-start text-left h-auto py-2"
                    onClick={() => setChatOpen(true)}
                  >
                    {q}
                  </Button>
                ))}
              </CardContent>
            </Card>
          </motion.div>

          {/* PDF Quick Access */}
          <motion.div
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.3 }}
          >
            <Card>
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <FileText className="h-4 w-4 text-primary" />
                  Quick Access
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                <Button variant="outline" size="sm" className="w-full" asChild>
                  <a href={pdfUrl} target="_blank" rel="noopener noreferrer">
                    <Download className="h-4 w-4 mr-2" />
                    Download PDF
                  </a>
                </Button>
                <Button variant="outline" size="sm" className="w-full" asChild>
                  <a
                    href={getArxivUrl(paper.paper_id)}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <ExternalLink className="h-4 w-4 mr-2" />
                    View on arXiv
                  </a>
                </Button>
              </CardContent>
            </Card>
          </motion.div>

          {/* Related Papers */}
          <motion.div
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.4 }}
          >
            <Card>
              <CardHeader>
                <CardTitle className="text-lg">Related Papers</CardTitle>
              </CardHeader>
              <CardContent>
                {relatedLoading ? (
                  <div className="space-y-3">
                    {[1, 2, 3].map((i) => (
                      <Skeleton key={i} className="h-12 w-full" />
                    ))}
                  </div>
                ) : relatedPapers.length > 0 ? (
                  <div className="space-y-3">
                    {relatedPapers.map((related) => (
                      <Link
                        key={related.paper_id}
                        href={`/paper/${related.paper_id}`}
                        className="block group"
                      >
                        <div className="p-2 rounded-md hover:bg-muted transition-colors">
                          <p className="text-sm font-medium line-clamp-2 group-hover:text-primary transition-colors">
                            {related.title}
                          </p>
                          <div className="flex items-center gap-2 mt-1">
                            {related.primary_category && (
                              <Badge variant="outline" className="text-xs">
                                {related.primary_category}
                              </Badge>
                            )}
                            <span className="text-xs text-muted-foreground">
                              {Math.round(related.similarity_score * 100)}% match
                            </span>
                          </div>
                        </div>
                      </Link>
                    ))}
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    No related papers found.
                  </p>
                )}
              </CardContent>
            </Card>
          </motion.div>
        </aside>
      </div>

      {/* Fullscreen PDF overlay background */}
      {pdfFullscreen && (
        <div
          className="fixed inset-0 bg-background/80 backdrop-blur-sm z-40"
          onClick={() => setPdfFullscreen(false)}
        />
      )}

      {/* Modals */}
      <ChatDrawer open={chatOpen} onOpenChange={setChatOpen} paper={paper} />
      <SummaryModal
        paper={paper}
        open={summaryOpen}
        onOpenChange={setSummaryOpen}
      />
    </div>
  );
}
