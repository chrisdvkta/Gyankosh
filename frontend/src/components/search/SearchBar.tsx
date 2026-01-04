"use client";

import { useState, useCallback, useRef, useEffect } from "react";
import { useRouter } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import {
  Search,
  Loader2,
  SlidersHorizontal,
  X,
  Calendar,
  Tag,
} from "lucide-react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { cn } from "@/lib/utils";

// CS Categories from arXiv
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

interface SearchBarProps {
  variant?: "hero" | "compact";
  defaultQuery?: string;
  onSearch?: (query: string, filters: SearchFilters) => void;
  className?: string;
}

export interface SearchFilters {
  categories: string[];
  dateFrom?: string;
  dateTo?: string;
  sortBy: "relevance" | "date";
}

// Simulated suggestions - TODO: replace with real API call
const MOCK_SUGGESTIONS = [
  "transformer architecture neural networks",
  "large language models GPT",
  "attention mechanism deep learning",
  "reinforcement learning robotics",
  "graph neural networks",
  "diffusion models image generation",
  "federated learning privacy",
  "neural radiance fields 3D",
];

export function SearchBar({
  variant = "hero",
  defaultQuery = "",
  onSearch,
  className,
}: SearchBarProps) {
  const router = useRouter();
  const [query, setQuery] = useState(defaultQuery);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [filters, setFilters] = useState<SearchFilters>({
    categories: [],
    sortBy: "relevance",
  });
  const [showFilters, setShowFilters] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const suggestionsRef = useRef<HTMLDivElement>(null);

  // Debounced suggestions fetch
  useEffect(() => {
    if (query.length < 2) {
      setSuggestions([]);
      return;
    }

    const timer = setTimeout(() => {
      // TODO: Replace with real API call
      // api.getSuggestions(query).then(setSuggestions);
      const filtered = MOCK_SUGGESTIONS.filter((s) =>
        s.toLowerCase().includes(query.toLowerCase())
      );
      setSuggestions(filtered.slice(0, 5));
    }, 300);

    return () => clearTimeout(timer);
  }, [query]);

  // Close suggestions on click outside
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (
        suggestionsRef.current &&
        !suggestionsRef.current.contains(e.target as Node) &&
        inputRef.current &&
        !inputRef.current.contains(e.target as Node)
      ) {
        setShowSuggestions(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleSearch = useCallback(() => {
    if (!query.trim()) return;

    setIsLoading(true);
    setShowSuggestions(false);

    if (onSearch) {
      onSearch(query, filters);
      setIsLoading(false);
    } else {
      // Build search URL with query params
      const params = new URLSearchParams({ q: query });
      if (filters.categories.length > 0) {
        params.set("categories", filters.categories.join(","));
      }
      if (filters.dateFrom) params.set("from", filters.dateFrom);
      if (filters.dateTo) params.set("to", filters.dateTo);
      if (filters.sortBy !== "relevance") params.set("sort", filters.sortBy);

      router.push(`/search?${params.toString()}`);
    }
  }, [query, filters, onSearch, router]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") {
      handleSearch();
    } else if (e.key === "Escape") {
      setShowSuggestions(false);
    }
  };

  const handleSuggestionClick = (suggestion: string) => {
    setQuery(suggestion);
    setShowSuggestions(false);
    // Trigger search with the suggestion
    setTimeout(() => {
      handleSearch();
    }, 0);
  };

  const toggleCategory = (categoryId: string) => {
    setFilters((prev) => ({
      ...prev,
      categories: prev.categories.includes(categoryId)
        ? prev.categories.filter((c) => c !== categoryId)
        : [...prev.categories, categoryId],
    }));
  };

  const clearFilters = () => {
    setFilters({
      categories: [],
      sortBy: "relevance",
    });
  };

  const activeFiltersCount =
    filters.categories.length +
    (filters.dateFrom ? 1 : 0) +
    (filters.dateTo ? 1 : 0) +
    (filters.sortBy !== "relevance" ? 1 : 0);

  const isHero = variant === "hero";

  return (
    <div className={cn("relative w-full", className)}>
      <div
        className={cn(
          "relative flex items-center gap-2 rounded-xl border bg-card transition-all duration-300",
          isHero
            ? "p-2 shadow-xl hover:shadow-2xl focus-within:ring-2 focus-within:ring-primary/50"
            : "p-1 shadow-md",
          showSuggestions && suggestions.length > 0 && "rounded-b-none"
        )}
      >
        <Search
          className={cn(
            "text-muted-foreground ml-3",
            isHero ? "h-6 w-6" : "h-5 w-5"
          )}
        />

        <Input
          ref={inputRef}
          type="text"
          placeholder="Search CS papers with natural language..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onFocus={() => setShowSuggestions(true)}
          onKeyDown={handleKeyDown}
          className={cn(
            "flex-1 border-0 bg-transparent focus-visible:ring-0 focus-visible:ring-offset-0",
            isHero ? "text-lg py-6" : "text-base py-4"
          )}
        />

        {/* Filters Button */}
        <Popover open={showFilters} onOpenChange={setShowFilters}>
          <PopoverTrigger asChild>
            <Button
              variant="ghost"
              size={isHero ? "default" : "sm"}
              className="relative"
            >
              <SlidersHorizontal
                className={cn(isHero ? "h-5 w-5" : "h-4 w-4")}
              />
              {activeFiltersCount > 0 && (
                <span className="absolute -top-1 -right-1 h-5 w-5 rounded-full bg-primary text-primary-foreground text-xs flex items-center justify-center">
                  {activeFiltersCount}
                </span>
              )}
            </Button>
          </PopoverTrigger>
          <PopoverContent className="w-80" align="end">
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h4 className="font-medium">Filters</h4>
                {activeFiltersCount > 0 && (
                  <Button variant="ghost" size="sm" onClick={clearFilters}>
                    Clear all
                  </Button>
                )}
              </div>

              {/* Categories */}
              <div>
                <label className="text-sm font-medium flex items-center gap-2 mb-2">
                  <Tag className="h-4 w-4" />
                  Categories
                </label>
                <div className="grid grid-cols-2 gap-2 max-h-48 overflow-y-auto">
                  {CS_CATEGORIES.map((cat) => (
                    <label
                      key={cat.id}
                      className="flex items-center gap-2 text-sm cursor-pointer"
                    >
                      <Checkbox
                        checked={filters.categories.includes(cat.id)}
                        onCheckedChange={() => toggleCategory(cat.id)}
                      />
                      <span className="truncate">{cat.id}</span>
                    </label>
                  ))}
                </div>
              </div>

              {/* Date Range */}
              <div>
                <label className="text-sm font-medium flex items-center gap-2 mb-2">
                  <Calendar className="h-4 w-4" />
                  Date Range
                </label>
                <div className="flex gap-2">
                  <Input
                    type="date"
                    placeholder="From"
                    value={filters.dateFrom || ""}
                    onChange={(e) =>
                      setFilters((prev) => ({
                        ...prev,
                        dateFrom: e.target.value,
                      }))
                    }
                    className="text-sm"
                  />
                  <Input
                    type="date"
                    placeholder="To"
                    value={filters.dateTo || ""}
                    onChange={(e) =>
                      setFilters((prev) => ({
                        ...prev,
                        dateTo: e.target.value,
                      }))
                    }
                    className="text-sm"
                  />
                </div>
              </div>

              {/* Sort By */}
              <div>
                <label className="text-sm font-medium mb-2 block">
                  Sort By
                </label>
                <div className="flex gap-2">
                  <Button
                    variant={
                      filters.sortBy === "relevance" ? "default" : "outline"
                    }
                    size="sm"
                    onClick={() =>
                      setFilters((prev) => ({ ...prev, sortBy: "relevance" }))
                    }
                  >
                    Relevance
                  </Button>
                  <Button
                    variant={filters.sortBy === "date" ? "default" : "outline"}
                    size="sm"
                    onClick={() =>
                      setFilters((prev) => ({ ...prev, sortBy: "date" }))
                    }
                  >
                    Date
                  </Button>
                </div>
              </div>
            </div>
          </PopoverContent>
        </Popover>

        {/* Search Button */}
        <Button
          onClick={handleSearch}
          disabled={!query.trim() || isLoading}
          size={isHero ? "lg" : "default"}
          className="rounded-lg"
        >
          {isLoading ? (
            <Loader2 className="h-5 w-5 animate-spin" />
          ) : (
            <>
              <Search className="h-5 w-5 mr-2" />
              <span className="hidden sm:inline">Search</span>
            </>
          )}
        </Button>
      </div>

      {/* Active Filters Tags */}
      {filters.categories.length > 0 && (
        <div className="flex flex-wrap gap-2 mt-3">
          {filters.categories.map((cat) => (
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

      {/* Suggestions Dropdown */}
      <AnimatePresence>
        {showSuggestions && suggestions.length > 0 && (
          <motion.div
            ref={suggestionsRef}
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.15 }}
            className="absolute top-full left-0 right-0 z-50 bg-card border border-t-0 rounded-b-xl shadow-xl overflow-hidden"
          >
            {suggestions.map((suggestion, index) => (
              <button
                key={suggestion}
                onClick={() => handleSuggestionClick(suggestion)}
                className="w-full px-4 py-3 text-left hover:bg-muted flex items-center gap-3 transition-colors"
              >
                <Search className="h-4 w-4 text-muted-foreground" />
                <span>{suggestion}</span>
              </button>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

// Popover component is from shadcn/ui - need to add it
