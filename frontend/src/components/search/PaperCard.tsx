"use client";

import { useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  Users,
  BookOpen,
  MessageSquare,
  FileText,
  Tag,
} from "lucide-react";
import {
  Card,
  CardContent,
  CardFooter,
  CardHeader,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import type { Paper } from "@/lib/api";

interface PaperCardProps {
  paper: Paper;
  onSummary?: (paper: Paper) => void;
  onAskQuestion?: (paper: Paper) => void;
}

export function PaperCard({ paper, onSummary, onAskQuestion }: PaperCardProps) {
  const [isHovered, setIsHovered] = useState(false);
  const showExtraActions = Boolean(onSummary || onAskQuestion);

  // Format authors with et al. if more than 3
  const formatAuthors = (authors?: string[]) => {
    if (!authors || authors.length === 0) {
      return "Unknown authors";
    }
    if (authors.length <= 3) {
      return authors.join(", ");
    }
    return `${authors.slice(0, 3).join(", ")} et al.`;
  };

  // Truncate abstract
  const truncateAbstract = (text: string, maxLength = 200) => {
    if (text.length <= maxLength) return text;
    return text.slice(0, maxLength).trim() + "...";
  };

  // Get primary category badge color
  const getCategoryColor = (category?: string) => {
    if (!category) return "bg-muted text-muted-foreground";
    const colors: Record<string, string> = {
      "cs.AI": "bg-blue-500/20 text-blue-400 border-blue-500/30",
      "cs.LG": "bg-purple-500/20 text-purple-400 border-purple-500/30",
      "cs.CV": "bg-green-500/20 text-green-400 border-green-500/30",
      "cs.CL": "bg-yellow-500/20 text-yellow-400 border-yellow-500/30",
      "cs.NE": "bg-pink-500/20 text-pink-400 border-pink-500/30",
      "cs.IR": "bg-cyan-500/20 text-cyan-400 border-cyan-500/30",
      "cs.RO": "bg-orange-500/20 text-orange-400 border-orange-500/30",
    };
    return colors[category] || "bg-muted text-muted-foreground";
  };

  // Determine categories to display
  const displayCategories = paper.categories?.length
    ? paper.categories
    : paper.primary_category
    ? [paper.primary_category]
    : [];

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      whileHover={{ y: -4 }}
      transition={{ duration: 0.2 }}
      onHoverStart={() => setIsHovered(true)}
      onHoverEnd={() => setIsHovered(false)}
    >
      <Card
        className={cn(
          "h-full transition-all duration-300 overflow-hidden",
          isHovered && "shadow-xl shadow-primary/5 border-primary/20"
        )}
      >
        <CardHeader className="pb-3">
          {/* Badges Row */}
          <div className="flex flex-wrap gap-2 mb-2">
            {displayCategories.slice(0, 2).map((category) => (
              <Badge
                key={category}
                variant="outline"
                className={cn("text-xs", getCategoryColor(category))}
              >
                {category}
              </Badge>
            ))}
            {paper.score !== undefined && (
              <Badge variant="outline" className="text-xs">
                Score: {(paper.score * 100).toFixed(0)}%
              </Badge>
            )}
          </div>

          {/* Title */}
          <Link href={`/paper/${encodeURIComponent(paper.paper_id)}`}>
            <h3 className="font-semibold text-lg leading-tight line-clamp-2 hover:text-primary transition-colors cursor-pointer">
              {paper.title}
            </h3>
          </Link>

          {/* Authors */}
          <div className="flex items-center gap-2 text-sm text-muted-foreground mt-2">
            <Users className="h-4 w-4 flex-shrink-0" />
            <span className="truncate">{formatAuthors(paper.authors)}</span>
          </div>
        </CardHeader>

        <CardContent className="pb-3">
          {/* Abstract Preview */}
          <p className="text-sm text-muted-foreground leading-relaxed">
            {truncateAbstract(paper.abstract)}
          </p>
        </CardContent>

        <CardFooter className="flex flex-col gap-3 pt-0">
          {/* Action Buttons */}
          {showExtraActions ? (
            <div className="flex flex-wrap gap-2 w-full">
              <Link
                href={`/paper/${encodeURIComponent(paper.paper_id)}`}
                className="flex-1 min-w-[80px]"
              >
                <Button variant="outline" size="sm" className="w-full">
                  <BookOpen className="h-4 w-4 mr-2" />
                  View
                </Button>
              </Link>
              {onSummary && (
                <Button
                  variant="outline"
                  size="sm"
                  className="flex-1 min-w-[80px]"
                  onClick={() => onSummary(paper)}
                >
                  <FileText className="h-4 w-4 mr-2" />
                  Summary
                </Button>
              )}
              {onAskQuestion && (
                <Button
                  variant="outline"
                  size="sm"
                  className="flex-1 min-w-[80px]"
                  onClick={() => onAskQuestion(paper)}
                >
                  <MessageSquare className="h-4 w-4 mr-2" />
                  Ask Q&A
                </Button>
              )}
            </div>
          ) : (
            <Link
              href={`/paper/${encodeURIComponent(paper.paper_id)}`}
              className="w-full"
            >
              <Button variant="outline" size="sm" className="w-full">
                <BookOpen className="h-4 w-4 mr-2" />
                View
              </Button>
            </Link>
          )}

          {/* Bottom Info Row */}
          <div className="flex items-center justify-between w-full text-xs text-muted-foreground">
            <div className="flex items-center gap-4">
              {paper.primary_category && (
                <span className="flex items-center gap-1">
                  <Tag className="h-3 w-3" />
                  {paper.primary_category}
                </span>
              )}
            </div>
            <span className="text-xs text-muted-foreground">
              {paper.paper_id}
            </span>
          </div>
        </CardFooter>
      </Card>
    </motion.div>
  );
}

// Loading skeleton for PaperCard
export function PaperCardSkeleton() {
  return (
    <Card className="h-full">
      <CardHeader className="pb-3">
        <div className="flex gap-2 mb-2">
          <Skeleton className="h-5 w-16" />
          <Skeleton className="h-5 w-12" />
        </div>
        <Skeleton className="h-6 w-full" />
        <Skeleton className="h-6 w-3/4" />
        <Skeleton className="h-4 w-2/3 mt-2" />
      </CardHeader>
      <CardContent className="pb-3">
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-full mt-2" />
        <Skeleton className="h-4 w-2/3 mt-2" />
      </CardContent>
      <CardFooter className="flex flex-col gap-3 pt-0">
        <div className="flex gap-2 w-full">
          <Skeleton className="h-9 flex-1" />
          <Skeleton className="h-9 flex-1" />
          <Skeleton className="h-9 flex-1" />
        </div>
      </CardFooter>
    </Card>
  );
}
