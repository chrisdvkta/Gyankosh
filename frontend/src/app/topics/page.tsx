"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  TrendingUp,
  TrendingDown,
  Minus,
  Search,
  FileText,
  ArrowRight,
  Loader2,
  Calendar,
} from "lucide-react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  BarChart,
  Bar,
} from "recharts";
// Define Topic type locally since it's not used from API yet
interface TopicType {
  id: string;
  name: string;
  keywords: string[];
  paperCount: number;
  trend: "up" | "down" | "stable";
  trend_data?: { month: string; count: number }[];
}

// Mock topics data
const MOCK_TOPICS: TopicType[] = [
  {
    id: "1",
    name: "Large Language Models",
    keywords: ["GPT", "LLM", "language model", "pre-training", "fine-tuning"],
    paperCount: 8542,
    trend: "up",
    trend_data: [
      { month: "Jul", count: 450 },
      { month: "Aug", count: 520 },
      { month: "Sep", count: 680 },
      { month: "Oct", count: 890 },
      { month: "Nov", count: 1100 },
      { month: "Dec", count: 1350 },
    ],
  },
  {
    id: "2",
    name: "Diffusion Models",
    keywords: [
      "diffusion",
      "denoising",
      "score matching",
      "generative",
      "DDPM",
    ],
    paperCount: 4281,
    trend: "up",
    trend_data: [
      { month: "Jul", count: 180 },
      { month: "Aug", count: 250 },
      { month: "Sep", count: 380 },
      { month: "Oct", count: 520 },
      { month: "Nov", count: 680 },
      { month: "Dec", count: 850 },
    ],
  },
  {
    id: "3",
    name: "Vision Transformers",
    keywords: [
      "ViT",
      "vision",
      "transformer",
      "image classification",
      "attention",
    ],
    paperCount: 3892,
    trend: "stable",
    trend_data: [
      { month: "Jul", count: 320 },
      { month: "Aug", count: 310 },
      { month: "Sep", count: 345 },
      { month: "Oct", count: 330 },
      { month: "Nov", count: 355 },
      { month: "Dec", count: 340 },
    ],
  },
  {
    id: "4",
    name: "Reinforcement Learning",
    keywords: ["RL", "policy", "reward", "agent", "Q-learning"],
    paperCount: 6234,
    trend: "stable",
    trend_data: [
      { month: "Jul", count: 420 },
      { month: "Aug", count: 410 },
      { month: "Sep", count: 445 },
      { month: "Oct", count: 430 },
      { month: "Nov", count: 425 },
      { month: "Dec", count: 450 },
    ],
  },
  {
    id: "5",
    name: "Graph Neural Networks",
    keywords: ["GNN", "graph", "node embedding", "message passing", "GCN"],
    paperCount: 3156,
    trend: "up",
    trend_data: [
      { month: "Jul", count: 180 },
      { month: "Aug", count: 210 },
      { month: "Sep", count: 250 },
      { month: "Oct", count: 290 },
      { month: "Nov", count: 340 },
      { month: "Dec", count: 380 },
    ],
  },
  {
    id: "6",
    name: "Federated Learning",
    keywords: ["federated", "privacy", "distributed", "decentralized", "FL"],
    paperCount: 2847,
    trend: "up",
    trend_data: [
      { month: "Jul", count: 140 },
      { month: "Aug", count: 170 },
      { month: "Sep", count: 210 },
      { month: "Oct", count: 258 },
      { month: "Nov", count: 295 },
      { month: "Dec", count: 340 },
    ],
  },
  {
    id: "7",
    name: "Neural Radiance Fields",
    keywords: [
      "NeRF",
      "3D",
      "novel view",
      "rendering",
      "implicit representation",
    ],
    paperCount: 1892,
    trend: "stable",
    trend_data: [
      { month: "Jul", count: 120 },
      { month: "Aug", count: 135 },
      { month: "Sep", count: 140 },
      { month: "Oct", count: 138 },
      { month: "Nov", count: 145 },
      { month: "Dec", count: 142 },
    ],
  },
  {
    id: "8",
    name: "Multimodal Learning",
    keywords: [
      "multimodal",
      "vision-language",
      "CLIP",
      "cross-modal",
      "fusion",
    ],
    paperCount: 4123,
    trend: "up",
    trend_data: [
      { month: "Jul", count: 220 },
      { month: "Aug", count: 280 },
      { month: "Sep", count: 350 },
      { month: "Oct", count: 420 },
      { month: "Nov", count: 510 },
      { month: "Dec", count: 620 },
    ],
  },
  {
    id: "9",
    name: "Autonomous Driving",
    keywords: ["self-driving", "perception", "planning", "lidar", "vehicle"],
    paperCount: 2456,
    trend: "down",
    trend_data: [
      { month: "Jul", count: 280 },
      { month: "Aug", count: 260 },
      { month: "Sep", count: 235 },
      { month: "Oct", count: 210 },
      { month: "Nov", count: 195 },
      { month: "Dec", count: 180 },
    ],
  },
];

// Trend data for the main chart
const trendingData = [
  { month: "Jul", llm: 450, diffusion: 180, multimodal: 220 },
  { month: "Aug", llm: 520, diffusion: 250, multimodal: 280 },
  { month: "Sep", llm: 680, diffusion: 380, multimodal: 350 },
  { month: "Oct", llm: 890, diffusion: 520, multimodal: 420 },
  { month: "Nov", llm: 1100, diffusion: 680, multimodal: 510 },
  { month: "Dec", llm: 1350, diffusion: 850, multimodal: 620 },
];

function TopicCard({ topic }: { topic: (typeof MOCK_TOPICS)[0] }) {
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
            </div>
          </div>
          <CardDescription className="flex items-center gap-2">
            <FileText className="h-4 w-4" />
            {topic.paperCount.toLocaleString()} papers
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* Mini Chart */}
          {topic.trend_data && (
            <div className="h-[60px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={topic.trend_data}>
                  <Line
                    type="monotone"
                    dataKey="count"
                    stroke="hsl(var(--primary))"
                    strokeWidth={2}
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Keywords */}
          <div>
            <span className="text-xs text-muted-foreground">Top keywords:</span>
            <div className="flex flex-wrap gap-1 mt-1">
              {topic.keywords.slice(0, 3).map((keyword) => (
                <Badge key={keyword} variant="outline" className="text-xs">
                  {keyword}
                </Badge>
              ))}
            </div>
          </div>

          {/* View Papers Link */}
          <Link
            href={`/search?q=${encodeURIComponent(topic.name)}`}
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

function TopicCardSkeleton() {
  return (
    <Card className="h-full">
      <CardHeader className="pb-3">
        <Skeleton className="h-6 w-3/4" />
        <Skeleton className="h-4 w-1/2 mt-2" />
      </CardHeader>
      <CardContent className="space-y-4">
        <Skeleton className="h-[60px] w-full" />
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

// We need to add Select component
function SelectComponent() {
  return null; // Placeholder
}

export default function TopicsPage() {
  const [topics, setTopics] = useState<typeof MOCK_TOPICS>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [timeRange, setTimeRange] = useState("6m");

  useEffect(() => {
    const fetchTopics = async () => {
      setIsLoading(true);
      try {
        // TODO: Replace with real API call
        // const response = await api.getTopics();
        // setTopics(response);

        await new Promise((resolve) => setTimeout(resolve, 800));
        setTopics(MOCK_TOPICS);
      } catch (err) {
        console.error("Error fetching topics:", err);
      } finally {
        setIsLoading(false);
      }
    };

    fetchTopics();
  }, []);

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
          Discover trending research areas in Computer Science through
          AI-powered topic clustering. Click on any topic to explore related
          papers.
        </p>
      </motion.div>

      {/* Trending Overview Chart */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.1 }}
        className="mb-12"
      >
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Trending Topics Over Time</CardTitle>
              <CardDescription>
                Paper publications across top research areas
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <Calendar className="h-4 w-4 text-muted-foreground" />
              <select
                value={timeRange}
                onChange={(e) => setTimeRange(e.target.value)}
                className="bg-transparent border rounded-md px-2 py-1 text-sm"
              >
                <option value="3m">Last 3 months</option>
                <option value="6m">Last 6 months</option>
                <option value="1y">Last year</option>
              </select>
            </div>
          </CardHeader>
          <CardContent>
            <div className="h-[300px]">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trendingData}>
                  <XAxis
                    dataKey="month"
                    tick={{ fontSize: 12 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    tick={{ fontSize: 12 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "hsl(var(--card))",
                      border: "1px solid hsl(var(--border))",
                      borderRadius: "8px",
                    }}
                  />
                  <Line
                    type="monotone"
                    dataKey="llm"
                    name="Large Language Models"
                    stroke="hsl(var(--primary))"
                    strokeWidth={2}
                    dot={{ fill: "hsl(var(--primary))", strokeWidth: 0, r: 4 }}
                  />
                  <Line
                    type="monotone"
                    dataKey="diffusion"
                    name="Diffusion Models"
                    stroke="hsl(var(--secondary))"
                    strokeWidth={2}
                    dot={{
                      fill: "hsl(var(--secondary))",
                      strokeWidth: 0,
                      r: 4,
                    }}
                  />
                  <Line
                    type="monotone"
                    dataKey="multimodal"
                    name="Multimodal Learning"
                    stroke="hsl(var(--chart-3))"
                    strokeWidth={2}
                    dot={{ fill: "hsl(var(--chart-3))", strokeWidth: 0, r: 4 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>

            {/* Legend */}
            <div className="flex justify-center gap-6 mt-4">
              <div className="flex items-center gap-2">
                <div className="h-3 w-3 rounded-full bg-primary" />
                <span className="text-sm">LLMs</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="h-3 w-3 rounded-full bg-secondary" />
                <span className="text-sm">Diffusion</span>
              </div>
              <div className="flex items-center gap-2">
                <div
                  className="h-3 w-3 rounded-full"
                  style={{ backgroundColor: "hsl(var(--chart-3))" }}
                />
                <span className="text-sm">Multimodal</span>
              </div>
            </div>
          </CardContent>
        </Card>
      </motion.div>

      {/* Topics Grid */}
      <div className="mb-8">
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-2xl font-bold">All Topics</h2>
          <div className="flex items-center gap-2">
            <span className="text-sm text-muted-foreground">
              {topics.length} topics discovered
            </span>
          </div>
        </div>

        {isLoading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <TopicCardSkeleton key={i} />
            ))}
          </div>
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

      {/* Coming Soon Section */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.3 }}
      >
        <Card className="bg-gradient-to-r from-primary/5 to-secondary/5">
          <CardContent className="flex flex-col md:flex-row items-center justify-between gap-6 py-8">
            <div>
              <Badge variant="secondary" className="mb-2">
                Coming Soon
              </Badge>
              <h3 className="text-xl font-bold mb-2">
                Topic Network Visualization
              </h3>
              <p className="text-muted-foreground max-w-md">
                Explore the connections between research topics with our
                interactive network graph. See how different areas of CS
                research relate to each other.
              </p>
            </div>
            <div className="flex-shrink-0">
              <div className="h-32 w-32 rounded-full bg-gradient-to-br from-primary/20 to-secondary/20 flex items-center justify-center">
                <Search className="h-12 w-12 text-primary/50" />
              </div>
            </div>
          </CardContent>
        </Card>
      </motion.div>
    </div>
  );
}
