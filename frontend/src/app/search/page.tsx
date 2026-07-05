"use client";

import { useState, useEffect, useCallback, useRef, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import {
  Search,
  Filter,
  X,
  Loader2,
  AlertCircle,
  SlidersHorizontal,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { SearchBar } from "@/components/search/SearchBar";
import { PaperCard, PaperCardSkeleton } from "@/components/search/PaperCard";
import { ChatDrawer } from "@/components/chat/ChatDrawer";
import { SummaryModal } from "@/components/paper/SummaryModal";
import { api, searchResultToPaper, type Paper } from "@/lib/api";

const PAGE_SIZE = 20;

// CS Categories for filter
const CS_CATEGORIES = [
  { id: "cs.AI", label: "Artificial Intelligence" },
  { id: "cs.CL", label: "Computation and Language" },
  { id: "cs.CV", label: "Computer Vision" },
  { id: "cs.LG", label: "Machine Learning" },
  { id: "cs.NE", label: "Neural and Evolutionary Computing" },
  { id: "cs.IR", label: "Information Retrieval" },
  { id: "cs.RO", label: "Robotics" },
  { id: "cs.SE", label: "Software Engineering" },
  { id: "cs.DB", label: "Databases" },
  { id: "cs.CR", label: "Cryptography and Security" },
];

function SearchContent() {
  const searchParams = useSearchParams();
  const query = searchParams.get("q") || "";
  const categoriesParam = searchParams.get("categories");

  const [papers, setPapers] = useState<Paper[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(false);
  const [selectedCategories, setSelectedCategories] = useState<string[]>(
    categoriesParam ? categoriesParam.split(",") : []
  );
  const [authorFilter, setAuthorFilter] = useState("");
  const [sortBy, setSortBy] = useState<"relevance" | "date">("relevance");
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);
  const lastSearchSignature = useRef("");

  // Modal states
  const [chatOpen, setChatOpen] = useState(false);
  const [summaryOpen, setSummaryOpen] = useState(false);
  const [selectedPaper, setSelectedPaper] = useState<Paper | null>(null);

  // Fetch results from API
  const fetchResults = useCallback(async () => {
    if (!query.trim()) {
      setPapers([]);
      setHasMore(false);
      return;
    }

    setIsLoading(true);
    setError(null);

    try {
      const response = await api.search({
        query,
        page,
        limit: PAGE_SIZE,
      });

      // Convert search results to Paper format
      let results = response.results.map(searchResultToPaper);

      // Client-side category filter (backend doesn't support filtering yet)
      if (selectedCategories.length > 0 && results.length > 0) {
        // No filtering since backend doesn't return categories
      }

      // Client-side author filter (backend doesn't have authors yet)
      if (authorFilter && results.length > 0) {
        const lowerAuthor = authorFilter.toLowerCase();
        results = results.filter((p) =>
          p.authors?.some((a: string) => a.toLowerCase().includes(lowerAuthor))
        );
      }

      // Client-side sorting by date
      if (sortBy === "date" && results.length > 0) {
        results.sort((a, b) => {
          const dateA = a.published ? new Date(a.published).getTime() : 0;
          const dateB = b.published ? new Date(b.published).getTime() : 0;
          return dateB - dateA;
        });
      }

      setPapers(results);
      setHasMore(response.has_more);
    } catch (err) {
      console.error("Search error:", err);
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to fetch results. Please try again.");
      }
      setPapers([]);
      setHasMore(false);
    } finally {
      setIsLoading(false);
    }
  }, [query, page, selectedCategories, authorFilter, sortBy]);

  useEffect(() => {
    const signature = [
      query,
      selectedCategories.join(","),
      authorFilter,
      sortBy,
    ].join("|");

    if (lastSearchSignature.current !== signature) {
      lastSearchSignature.current = signature;

      if (page !== 1) {
        setPage(1);
        return;
      }
    }

    fetchResults();
  }, [query, selectedCategories, authorFilter, sortBy, page, fetchResults]);

  const toggleCategory = (categoryId: string) => {
    setSelectedCategories((prev) =>
      prev.includes(categoryId)
        ? prev.filter((c) => c !== categoryId)
        : [...prev, categoryId]
    );
  };

  const clearFilters = () => {
    setSelectedCategories([]);
    setAuthorFilter("");
    setSortBy("relevance");
  };

  const handleSummary = (paper: Paper) => {
    setSelectedPaper(paper);
    setSummaryOpen(true);
  };

  const handleAskQuestion = (paper: Paper) => {
    setSelectedPaper(paper);
    setChatOpen(true);
  };

  const activeFiltersCount =
    selectedCategories.length +
    (authorFilter ? 1 : 0) +
    (sortBy !== "relevance" ? 1 : 0);

  // Filter Sidebar Content
  const FiltersContent = () => (
    <div className="space-y-6">
      {/* Clear Filters */}
      {activeFiltersCount > 0 && (
        <Button
          variant="ghost"
          className="w-full justify-start text-destructive hover:text-destructive"
          onClick={clearFilters}
        >
          <X className="h-4 w-4 mr-2" />
          Clear all filters ({activeFiltersCount})
        </Button>
      )}

      <Separator />

      {/* Categories */}
      <div>
        <h3 className="font-medium mb-3 flex items-center gap-2">
          <Filter className="h-4 w-4" />
          Categories
        </h3>
        <ScrollArea className="h-[240px]">
          <div className="space-y-2 pr-4">
            {CS_CATEGORIES.map((category) => (
              <label
                key={category.id}
                className="flex items-center gap-2 cursor-pointer hover:text-foreground text-sm"
              >
                <Checkbox
                  checked={selectedCategories.includes(category.id)}
                  onCheckedChange={() => toggleCategory(category.id)}
                />
                <span className="flex-1">{category.id}</span>
                <span className="text-xs text-muted-foreground">
                  {category.label}
                </span>
              </label>
            ))}
          </div>
        </ScrollArea>
      </div>

      <Separator />

      {/* Author Filter */}
      <div>
        <h3 className="font-medium mb-3">Author</h3>
        <Input
          placeholder="Filter by author..."
          value={authorFilter}
          onChange={(e) => setAuthorFilter(e.target.value)}
        />
      </div>

      <Separator />

      {/* Sort By */}
      <div>
        <h3 className="font-medium mb-3">Sort By</h3>
        <div className="flex gap-2">
          <Button
            variant={sortBy === "relevance" ? "default" : "outline"}
            size="sm"
            onClick={() => setSortBy("relevance")}
            className="flex-1"
          >
            Relevance
          </Button>
          <Button
            variant={sortBy === "date" ? "default" : "outline"}
            size="sm"
            onClick={() => setSortBy("date")}
            className="flex-1"
          >
            Date
          </Button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen">
      {/* Sticky Header with Search */}
      <div className="sticky top-16 z-40 bg-background/95 backdrop-blur-sm border-b py-4">
        <div className="container mx-auto px-4">
          <div className="flex items-center gap-4">
            {/* Mobile Filter Toggle */}
            <Sheet open={mobileFiltersOpen} onOpenChange={setMobileFiltersOpen}>
              <SheetTrigger asChild>
                <Button
                  variant="outline"
                  size="icon"
                  className="lg:hidden relative"
                >
                  <SlidersHorizontal className="h-5 w-5" />
                  {activeFiltersCount > 0 && (
                    <Badge
                      variant="destructive"
                      className="absolute -top-1 -right-1 h-5 w-5 p-0 flex items-center justify-center text-xs"
                    >
                      {activeFiltersCount}
                    </Badge>
                  )}
                </Button>
              </SheetTrigger>
              <SheetContent side="left" className="w-[300px]">
                <SheetHeader>
                  <SheetTitle>Filters</SheetTitle>
                </SheetHeader>
                <div className="mt-6">
                  <FiltersContent />
                </div>
              </SheetContent>
            </Sheet>

            {/* Compact Search Bar */}
            <div className="flex-1">
              <SearchBar variant="compact" defaultQuery={query} />
            </div>
          </div>
        </div>
      </div>

      <div className="container mx-auto px-4 py-8">
        <div className="flex gap-8">
          {/* Desktop Sidebar */}
          <aside className="hidden lg:block w-64 flex-shrink-0">
            <div className="sticky top-36">
              <h2 className="font-semibold mb-4">Filters</h2>
              <FiltersContent />
            </div>
          </aside>

          {/* Main Content */}
          <main className="flex-1 min-w-0">
            {/* Results Header */}
            <div className="mb-6">
              {query && (
                <h1 className="text-2xl font-bold mb-2">
                  Results for &quot;{query}&quot;
                </h1>
              )}
              <p className="text-muted-foreground">
                {isLoading
                  ? "Searching..."
                  : error
                  ? "Error loading results"
                  : `Page ${page}`}
              </p>
            </div>

            {/* Active Filters Tags */}
            {selectedCategories.length > 0 && (
              <div className="flex flex-wrap gap-2 mb-6">
                {selectedCategories.map((cat) => (
                  <Badge
                    key={cat}
                    variant="secondary"
                    className="cursor-pointer hover:bg-destructive/20 group"
                    onClick={() => toggleCategory(cat)}
                  >
                    {cat}
                    <X className="h-3 w-3 ml-1 group-hover:text-destructive" />
                  </Badge>
                ))}
              </div>
            )}

            {!isLoading && !error && papers.length > 0 && (
              <div className="flex items-center justify-between gap-4 mb-6">
                <p className="text-sm text-muted-foreground">
                  Showing {papers.length} papers on this page
                </p>
                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setPage((current) => Math.max(1, current - 1))}
                    disabled={page === 1}
                  >
                    Previous
                  </Button>
                  <span className="text-sm text-muted-foreground">{page}</span>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setPage((current) => current + 1)}
                    disabled={!hasMore}
                  >
                    Next
                  </Button>
                </div>
              </div>
            )}

            {/* Error State */}
            {error && (
              <div className="text-center py-12">
                <AlertCircle className="h-12 w-12 text-destructive mx-auto mb-4" />
                <h3 className="font-semibold mb-2">Something went wrong</h3>
                <p className="text-muted-foreground mb-4">{error}</p>
                <Button onClick={fetchResults}>Try Again</Button>
              </div>
            )}

            {/* Loading State */}
            {isLoading && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {[1, 2, 3, 4, 5, 6].map((i) => (
                  <PaperCardSkeleton key={i} />
                ))}
              </div>
            )}

            {/* Results Grid */}
            {!isLoading && !error && (
              <>
                {papers.length === 0 ? (
                  <div className="text-center py-12">
                    <Search className="h-12 w-12 text-muted-foreground mx-auto mb-4" />
                    <h3 className="font-semibold mb-2">
                      {query ? "No papers found" : "Enter a search query"}
                    </h3>
                    <p className="text-muted-foreground mb-4">
                      {query
                        ? "Try adjusting your search terms or filters"
                        : "Search for CS papers using natural language"}
                    </p>
                    {query && activeFiltersCount > 0 && (
                      <Button variant="outline" onClick={clearFilters}>
                        Clear Filters
                      </Button>
                    )}
                  </div>
                ) : (
                  <motion.div
                    layout
                    className="grid grid-cols-1 md:grid-cols-2 gap-6"
                  >
                    <AnimatePresence>
                      {papers.map((paper) => (
                        <PaperCard
                          key={paper.paper_id}
                          paper={paper}
                          onSummary={handleSummary}
                          onAskQuestion={handleAskQuestion}
                        />
                      ))}
                    </AnimatePresence>
                  </motion.div>
                )}
              </>
            )}
          </main>
        </div>
      </div>

      {/* Modals */}
      <ChatDrawer
        open={chatOpen}
        onOpenChange={setChatOpen}
        paper={selectedPaper || undefined}
      />
      <SummaryModal
        paper={selectedPaper}
        open={summaryOpen}
        onOpenChange={setSummaryOpen}
      />
    </div>
  );
}

export default function SearchPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen flex items-center justify-center">
          <Loader2 className="h-8 w-8 animate-spin text-primary" />
        </div>
      }
    >
      <SearchContent />
    </Suspense>
  );
}
