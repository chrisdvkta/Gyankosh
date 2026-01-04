"use client";

import { motion } from "framer-motion";
import Link from "next/link";
import {
  Github,
  Mail,
  Brain,
  Database,
  Search,
  MessageSquare,
  FileText,
  Zap,
  Shield,
  Globe,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";

const techStack = [
  { name: "FastAPI", description: "Backend API framework" },
  { name: "Sentence Transformers", description: "Semantic embeddings" },
  { name: "FAISS", description: "Vector similarity search" },
  { name: "FLAN-T5", description: "Question answering" },
  { name: "Next.js", description: "Frontend framework" },
  { name: "arXiv", description: "Paper source" },
];

const features = [
  {
    icon: Search,
    title: "Semantic Search",
    description:
      "Find papers using natural language queries. Our AI understands context and meaning, not just keywords.",
  },
  {
    icon: MessageSquare,
    title: "Intelligent Q&A",
    description:
      "Ask questions about specific papers or the entire corpus and get accurate, contextual answers.",
  },
  {
    icon: FileText,
    title: "Smart Summaries",
    description:
      "Get structured summaries highlighting key contributions, methodology, and results.",
  },
  {
    icon: Database,
    title: "Vast Corpus",
    description:
      "Access over 100,000 Computer Science papers from arXiv, updated daily.",
  },
  {
    icon: Zap,
    title: "Fast & Efficient",
    description:
      "Lightning-fast search powered by optimized vector indices and caching.",
  },
  {
    icon: Shield,
    title: "Privacy-Focused",
    description:
      "All processing happens on our servers. We never share or sell your search data.",
  },
];

export default function AboutPage() {
  return (
    <div className="container mx-auto px-4 py-12">
      {/* Hero Section */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="text-center mb-16"
      >
        <Badge variant="secondary" className="mb-4">
          About CS ResearchAI
        </Badge>
        <h1 className="text-4xl md:text-5xl font-bold mb-6">
          AI-Powered Research
          <br />
          <span className="text-gradient">Discovery Platform</span>
        </h1>
        <p className="text-lg text-muted-foreground max-w-2xl mx-auto">
          We're building tools that help researchers discover, understand, and
          explore Computer Science literature more effectively using
          state-of-the-art AI.
        </p>
      </motion.div>

      {/* Mission Section */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.1 }}
        className="mb-16"
      >
        <Card className="bg-gradient-to-r from-primary/5 to-secondary/5">
          <CardContent className="py-12 text-center">
            <Brain className="h-16 w-16 text-primary mx-auto mb-6" />
            <h2 className="text-2xl md:text-3xl font-bold mb-4">Our Mission</h2>
            <p className="text-muted-foreground max-w-3xl mx-auto text-lg leading-relaxed">
              Research shouldn't be limited by how well you can guess the right
              keywords. CS ResearchAI uses semantic understanding to help you
              find relevant papers based on concepts and ideas, not just exact
              word matches. We believe AI should augment human intelligence,
              making the vast ocean of academic knowledge accessible to
              everyone.
            </p>
          </CardContent>
        </Card>
      </motion.div>

      {/* Features Grid */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.2 }}
        className="mb-16"
      >
        <h2 className="text-3xl font-bold text-center mb-10">Features</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {features.map((feature, index) => (
            <motion.div
              key={feature.title}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.1 * index }}
            >
              <Card className="h-full hover:shadow-lg transition-shadow">
                <CardHeader>
                  <div className="h-12 w-12 rounded-lg bg-primary/10 flex items-center justify-center mb-4">
                    <feature.icon className="h-6 w-6 text-primary" />
                  </div>
                  <CardTitle>{feature.title}</CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-muted-foreground">{feature.description}</p>
                </CardContent>
              </Card>
            </motion.div>
          ))}
        </div>
      </motion.div>

      {/* Tech Stack */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.3 }}
        className="mb-16"
      >
        <h2 className="text-3xl font-bold text-center mb-6">Built With</h2>
        <p className="text-center text-muted-foreground mb-10">
          Modern, open-source technologies powering intelligent research
          discovery
        </p>
        <div className="flex flex-wrap justify-center gap-4">
          {techStack.map((tech) => (
            <Badge
              key={tech.name}
              variant="secondary"
              className="px-4 py-2 text-base"
            >
              {tech.name}
            </Badge>
          ))}
        </div>
      </motion.div>

      <Separator className="my-16" />

      {/* How It Works */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.4 }}
        className="mb-16"
      >
        <h2 className="text-3xl font-bold text-center mb-10">How It Works</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
          <div className="text-center">
            <div className="h-16 w-16 rounded-full bg-primary/20 flex items-center justify-center mx-auto mb-4">
              <span className="text-2xl font-bold text-primary">1</span>
            </div>
            <h3 className="font-semibold mb-2">Semantic Indexing</h3>
            <p className="text-muted-foreground text-sm">
              Papers are processed through transformer models to create rich
              semantic embeddings that capture meaning and context.
            </p>
          </div>
          <div className="text-center">
            <div className="h-16 w-16 rounded-full bg-primary/20 flex items-center justify-center mx-auto mb-4">
              <span className="text-2xl font-bold text-primary">2</span>
            </div>
            <h3 className="font-semibold mb-2">Vector Search</h3>
            <p className="text-muted-foreground text-sm">
              Your queries are converted to the same embedding space and matched
              against our index using efficient approximate nearest neighbor
              search.
            </p>
          </div>
          <div className="text-center">
            <div className="h-16 w-16 rounded-full bg-primary/20 flex items-center justify-center mx-auto mb-4">
              <span className="text-2xl font-bold text-primary">3</span>
            </div>
            <h3 className="font-semibold mb-2">AI Enhancement</h3>
            <p className="text-muted-foreground text-sm">
              Language models provide Q&A capabilities and generate structured
              summaries, making papers easier to understand.
            </p>
          </div>
        </div>
      </motion.div>

      {/* Roadmap */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.5 }}
        className="mb-16"
      >
        <h2 className="text-3xl font-bold text-center mb-10">Roadmap</h2>
        <div className="max-w-2xl mx-auto space-y-4">
          <Card>
            <CardContent className="py-4 flex items-center gap-4">
              <Badge className="bg-green-500/20 text-green-500 border-green-500/30">
                Completed
              </Badge>
              <span>Semantic Search & Vector Indexing</span>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="py-4 flex items-center gap-4">
              <Badge className="bg-green-500/20 text-green-500 border-green-500/30">
                Completed
              </Badge>
              <span>AI Question Answering</span>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="py-4 flex items-center gap-4">
              <Badge className="bg-green-500/20 text-green-500 border-green-500/30">
                Completed
              </Badge>
              <span>Automatic Paper Summarization</span>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="py-4 flex items-center gap-4">
              <Badge className="bg-yellow-500/20 text-yellow-500 border-yellow-500/30">
                In Progress
              </Badge>
              <span>Topic Clustering & Exploration</span>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="py-4 flex items-center gap-4">
              <Badge variant="outline">Planned</Badge>
              <span>Citation Network Visualization</span>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="py-4 flex items-center gap-4">
              <Badge variant="outline">Planned</Badge>
              <span>User Accounts & Saved Papers</span>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="py-4 flex items-center gap-4">
              <Badge variant="outline">Planned</Badge>
              <span>Export to Notion/Obsidian</span>
            </CardContent>
          </Card>
        </div>
      </motion.div>

      {/* Contact */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.6 }}
      >
        <Card className="text-center py-12">
          <CardContent>
            <Globe className="h-12 w-12 text-primary mx-auto mb-4" />
            <h2 className="text-2xl font-bold mb-4">Get in Touch</h2>
            <p className="text-muted-foreground mb-6 max-w-md mx-auto">
              Have questions, feedback, or want to contribute? We'd love to hear
              from you.
            </p>
            <div className="flex flex-col sm:flex-row gap-4 justify-center">
              <Button asChild>
                <a
                  href="https://github.com"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <Github className="h-4 w-4 mr-2" />
                  View on GitHub
                </a>
              </Button>
              <Button variant="outline" asChild>
                <a href="mailto:contact@example.com">
                  <Mail className="h-4 w-4 mr-2" />
                  Contact Us
                </a>
              </Button>
            </div>
          </CardContent>
        </Card>
      </motion.div>
    </div>
  );
}
