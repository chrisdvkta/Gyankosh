"use client";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Bookmark, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

interface BookmarkButtonProps {
  paperId: string;
  variant?: "default" | "outline" | "ghost";
  size?: "default" | "sm" | "lg" | "icon";
  showText?: boolean;
  className?: string;
  onAuthRequired?: () => void;
}

export function BookmarkButton({
  paperId,
  variant = "outline",
  size = "icon",
  showText = false,
  className,
  onAuthRequired,
}: BookmarkButtonProps) {
  const { isAuthenticated } = useAuth();
  const [isSaved, setIsSaved] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [isChecking, setIsChecking] = useState(true);
  const resolvedSize = showText ? "default" : size;

  // Check if paper is saved on mount
  useEffect(() => {
    const checkSavedStatus = async () => {
      if (!isAuthenticated) {
        setIsChecking(false);
        return;
      }

      try {
        const status = await api.getPaperSavedStatus(paperId);
        setIsSaved(status.is_saved);
      } catch (error) {
        console.error("Error checking saved status:", error);
      } finally {
        setIsChecking(false);
      }
    };

    checkSavedStatus();
  }, [paperId, isAuthenticated]);

  const handleClick = async () => {
    if (!isAuthenticated) {
      if (onAuthRequired) {
        onAuthRequired();
      } else {
        toast.error("Please sign in to save papers");
      }
      return;
    }

    setIsLoading(true);

    try {
      if (isSaved) {
        await api.unsavePaper(paperId);
        setIsSaved(false);
        toast.success("Paper removed from saved list");
      } else {
        await api.savePaper(paperId);
        setIsSaved(true);
        toast.success("Paper saved to your list");
      }
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : "Failed to save paper",
      );
    } finally {
      setIsLoading(false);
    }
  };

  const isDisabled = isLoading || isChecking;

  return (
    <Button
      variant={variant}
      size={resolvedSize}
      onClick={handleClick}
      disabled={isDisabled}
      className={cn(isSaved && "text-primary", className)}
      title={isSaved ? "Remove from saved papers" : "Save paper"}
    >
      {isLoading || isChecking ? (
        <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
      ) : (
        <Bookmark className={cn("h-4 w-4 shrink-0", isSaved && "fill-current")} />
      )}
      {showText && <span className="ml-2">{isSaved ? "Saved" : "Save"}</span>}
    </Button>
  );
}
