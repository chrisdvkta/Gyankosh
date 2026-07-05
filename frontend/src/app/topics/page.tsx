"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { api, type Topic } from "@/lib/api";
import { motion } from "framer-motion";
import {
  ArrowRight,
  FileText,
  Loader2,
  Minus,
  RefreshCw,
  Search,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

function TopicCard({ topic }: { topic: Topic }) {
  const getTrendIcon = () => {
    switch (topic.trend) {
      case "up":
        return <TrendingUp className="h-4 w-4 text-green-500" />;
      case "down":
        return <TrendingDown className="h-4 w-4 text-red-500" />;
      default:
        return <Minus className="h-4 w-4 text-muted-foreground" />;
    }
  };

  const getTrendColor = () => {
    switch (topic.trend) {
      case "up":
        return "text-green-500";
      case "down":
        return "text-red-500";
      default:
        return "text-muted-foreground";
    }
  };

  const getTrendLabel = () => {
    switch (topic.trend) {
      case "up":
        return "Trending up";
      case "down":
        return "Declining";
      default:
        return "Stable";
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      whileHover={{ y: -4 }}
      transition={{ duration: 0.2 }}
    >
      <Card className="h-full hover:shadow-lg hover:border-primary/20 transition-all group">
        <CardHeader className="pb-3">
          <div className="flex items-start justify-between">
            <CardTitle className="text-lg group-hover:text-primary transition-colors">
              {topic.name}
            </CardTitle>
            <div className={`flex items-center gap-1 ${getTrendColor()}`}>
              {getTrendIcon()}
              <span className="text-xs">{getTrendLabel()}</span>
            </div>
          </div>
          <CardDescription className="flex items-center gap-2">
            <FileText className="h-4 w-4" />
            {topic.paperCount.toLocaleString()} papers
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* Keywords */}
          <div>
            <span className="text-xs text-muted-foreground">Top keywords:</span>
            <div className="flex flex-wrap gap-1 mt-1">
              {topic.keywords.slice(0, 4).map((keyword) => (
                <Badge key={keyword} variant="outline" className="text-xs">
                  {keyword}
                </Badge>
              ))}
            </div>
          </div>

          {/* View Papers Link */}
          <Link
            href={`/topics/${encodeURIComponent(topic.id)}`}
            className="block"
          >
            <Button
              variant="ghost"
              className="w-full justify-between group-hover:bg-primary/10"
            >
              View Papers
              <ArrowRight className="h-4 w-4" />
            </Button>
          </Link>
        </CardContent>
      </Card>
    </motion.div>
  );
}

function dedupeTopicsByName(topics: Topic[]): Topic[] {
  const merged = new Map<string, Topic & { _order: number }>();

  topics.forEach((topic, index) => {
    const key = topic.name.trim().toLowerCase();
    const existing = merged.get(key);

    if (!existing) {
      merged.set(key, { ...topic, _order: index });
      return;
    }

    merged.set(key, {
      ...existing,
      keywords: Array.from(new Set([...existing.keywords, ...topic.keywords])),
      paperCount: existing.paperCount + topic.paperCount,
      trend:
        existing.paperCount >= topic.paperCount ? existing.trend : topic.trend,
    });
  });

  return Array.from(merged.values())
    .sort((a, b) => b.paperCount - a.paperCount)
    .map((topic) => {
      const { _order, ...topicData } = topic;
      void _order;
      return topicData;
    });
}

function TopicCardSkeleton() {
  return (
    <Card className="h-full">
      <CardHeader className="pb-3">
        <Skeleton className="h-6 w-3/4" />
        <Skeleton className="h-4 w-1/2 mt-2" />
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-2">
          <Skeleton className="h-4 w-1/4" />
          <div className="flex gap-1">
            <Skeleton className="h-5 w-16" />
            <Skeleton className="h-5 w-16" />
            <Skeleton className="h-5 w-16" />
          </div>
        </div>
        <Skeleton className="h-9 w-full" />
      </CardContent>
    </Card>
  );
}

export default function TopicsPage() {
  const [topics, setTopics] = useState<Topic[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchTopics = async (refresh: boolean = false) => {
    if (refresh) {
      setIsRefreshing(true);
    } else {
      setIsLoading(true);
    }
    setError(null);

    try {
      const response = await api.getTopics(refresh);
      setTopics(dedupeTopicsByName(response.topics));
    } catch (err) {
      console.error("Error fetching topics:", err);
      setError("Failed to load topics. Please try again.");
    } finally {
      setIsLoading(false);
      setIsRefreshing(false);
    }
  };

  useEffect(() => {
    fetchTopics();
  }, []);

  // Calculate stats
  const totalPapers = topics.reduce((sum, t) => sum + t.paperCount, 0);
  const trendingTopics = topics.filter((t) => t.trend === "up").length;

  return (
    <div className="container mx-auto px-4 py-8">
      {/* Page Header */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="text-center mb-12"
      >
        <h1 className="text-4xl font-bold mb-4">Explore Research Topics</h1>
        <p className="text-muted-foreground max-w-2xl mx-auto">
          Discover research areas in Computer Science through AI-powered topic
          clustering. Topics are automatically generated by analyzing paper
          embeddings and extracting common themes.
        </p>
      </motion.div>

      {/* Stats Overview */}
      {!isLoading && topics.length > 0 && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 }}
          className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-8"
        >
          <Card>
            <CardContent className="pt-6">
              <div className="text-center">
                <p className="text-3xl font-bold text-primary">
                  {topics.length}
                </p>
                <p className="text-sm text-muted-foreground">
                  Topics Discovered
                </p>
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-6">
              <div className="text-center">
                <p className="text-3xl font-bold text-primary">
                  {totalPapers.toLocaleString()}
                </p>
                <p className="text-sm text-muted-foreground">Total Papers</p>
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-6">
              <div className="text-center">
                <p className="text-3xl font-bold text-green-500">
                  {trendingTopics}
                </p>
                <p className="text-sm text-muted-foreground">Trending Topics</p>
              </div>
            </CardContent>
          </Card>
        </motion.div>
      )}

      {/* Topics Grid */}
      <div className="mb-8">
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-2xl font-bold">All Topics</h2>
          <div className="flex items-center gap-4">
            {!isLoading && (
              <span className="text-sm text-muted-foreground">
                {topics.length} topics discovered
              </span>
            )}
            <Button
              variant="outline"
              size="sm"
              onClick={() => fetchTopics(true)}
              disabled={isRefreshing || isLoading}
            >
              {isRefreshing ? (
                <Loader2 className="h-4 w-4 animate-spin mr-2" />
              ) : (
                <RefreshCw className="h-4 w-4 mr-2" />
              )}
              Refresh
            </Button>
          </div>
        </div>

        {error && (
          <Card className="mb-6 border-destructive">
            <CardContent className="pt-6">
              <p className="text-destructive text-center">{error}</p>
              <Button
                variant="outline"
                className="mx-auto mt-4 block"
                onClick={() => fetchTopics()}
              >
                Try Again
              </Button>
            </CardContent>
          </Card>
        )}

        {isLoading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <TopicCardSkeleton key={i} />
            ))}
          </div>
        ) : topics.length === 0 ? (
          <Card>
            <CardContent className="pt-6 text-center">
              <Search className="h-12 w-12 mx-auto mb-4 text-muted-foreground opacity-50" />
              <p className="text-muted-foreground">
                No topics have been generated yet.
              </p>
              <p className="text-sm text-muted-foreground mt-1">
                Topics will be available once papers have been indexed.
              </p>
            </CardContent>
          </Card>
        ) : (
          <motion.div
            layout
            className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6"
          >
            {topics.map((topic, index) => (
              <motion.div
                key={topic.id}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: index * 0.05 }}
              >
                <TopicCard topic={topic} />
              </motion.div>
            ))}
          </motion.div>
        )}
      </div>

      {/* Info Section */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.3 }}
      >
        {/* <Card className="bg-gradient-to-r from-primary/5 to-secondary/5">
          <CardContent className="flex flex-col md:flex-row items-center justify-between gap-6 py-8">
            <div>
              <Badge variant="secondary" className="mb-2">
                How It Works
              </Badge>
              <h3 className="text-xl font-bold mb-2">AI-Powered Clustering</h3>
              <p className="text-muted-foreground max-w-md">
                Topics are automatically discovered by clustering paper
                embeddings using machine learning. Keywords are extracted using
                TF-IDF analysis of paper abstracts within each cluster.
              </p>
            </div>
            <div className="flex-shrink-0">
              <div className="h-32 w-32 rounded-full bg-gradient-to-br from-primary/20 to-secondary/20 flex items-center justify-center">
                <Search className="h-12 w-12 text-primary/50" />
              </div>
            </div>
          </CardContent>
        </Card> */}
      </motion.div>
    </div>
  );
}
