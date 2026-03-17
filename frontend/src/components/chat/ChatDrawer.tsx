"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Send,
  Loader2,
  Trash2,
  Globe,
  FileText,
  Bot,
  User,
  Copy,
  Check,
  Sparkles,
  BookOpen,
  History,
  Plus,
  ChevronLeft,
} from "lucide-react";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import {
  api,
  type Paper,
  type PDFChunkSource,
  type ChatSession,
  type ChatMessage as APIChatMessage,
} from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: { paper_id: string; title: string }[];
  pdfSources?: PDFChunkSource[];
  timestamp: Date;
  usedPdf?: boolean;
}

interface ChatDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  paper?: Paper;
}

export function ChatDrawer({ open, onOpenChange, paper }: ChatDrawerProps) {
  const { user, isAuthenticated } = useAuth();
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [mode, setMode] = useState<"global" | "paper">(
    paper ? "paper" : "global"
  );
  const [usePdfContent, setUsePdfContent] = useState(false);
  const [pdfStatus, setPdfStatus] = useState<{
    cached: boolean;
    loading: boolean;
  }>({ cached: false, loading: false });
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Chat session state (for authenticated users)
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [showHistory, setShowHistory] = useState(false);
  const [loadingSessions, setLoadingSessions] = useState(false);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  // Focus input when drawer opens
  useEffect(() => {
    if (open && inputRef.current) {
      setTimeout(() => inputRef.current?.focus(), 100);
    }
  }, [open]);

  // Update mode when paper changes
  useEffect(() => {
    if (paper) {
      setMode("paper");
    }
  }, [paper]);

  // Load sessions when authenticated and drawer opens
  useEffect(() => {
    if (open && isAuthenticated) {
      loadSessions();
    }
  }, [open, isAuthenticated]);

  // Check PDF status when enabling PDF mode
  useEffect(() => {
    const checkPdfStatus = async () => {
      if (paper && usePdfContent) {
        try {
          const status = await api.getPDFStatus(paper.paper_id);
          setPdfStatus({ cached: status.is_cached, loading: false });
        } catch (err) {
          console.error("Error checking PDF status:", err);
          setPdfStatus({ cached: false, loading: false });
        }
      }
    };
    checkPdfStatus();
  }, [paper, usePdfContent]);

  const loadSessions = async () => {
    if (!isAuthenticated) return;
    setLoadingSessions(true);
    try {
      const loadedSessions = await api.getChatSessions();
      // Filter sessions for current paper if in paper mode
      const filteredSessions = paper
        ? loadedSessions.filter((s) => s.paper_id === paper.paper_id)
        : loadedSessions.filter((s) => !s.paper_id);
      setSessions(filteredSessions);
    } catch (err) {
      console.error("Error loading sessions:", err);
    } finally {
      setLoadingSessions(false);
    }
  };

  const loadSession = async (sessionId: string) => {
    try {
      const session = await api.getChatSession(sessionId);
      setCurrentSessionId(sessionId);
      setMessages(
        session.messages.map((msg) => ({
          id: String(msg.id),
          role: msg.role,
          content: msg.content,
          timestamp: new Date(msg.created_at),
          // Parse metadata for sources if present
          ...(msg.metadata ? JSON.parse(msg.metadata) : {}),
        }))
      );
      setShowHistory(false);
    } catch (err) {
      console.error("Error loading session:", err);
    }
  };

  const startNewSession = () => {
    setCurrentSessionId(null);
    setMessages([]);
    setShowHistory(false);
    setError(null);
  };

  const deleteSession = async (sessionId: string) => {
    try {
      await api.deleteChatSession(sessionId);
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
      if (currentSessionId === sessionId) {
        startNewSession();
      }
    } catch (err) {
      console.error("Error deleting session:", err);
    }
  };

  // Convert messages to API format
  const getConversationHistory = () => {
    return messages.map((m) => ({
      role: m.role,
      content: m.content,
    }));
  };

  const handleSend = useCallback(async () => {
    if (!input.trim() || isLoading) return;

    const userMessage: Message = {
      id: `user-${Date.now()}`,
      role: "user",
      content: input.trim(),
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setIsLoading(true);
    setError(null);

    // Create session if authenticated and no current session
    let sessionId = currentSessionId;
    if (isAuthenticated && !sessionId) {
      try {
        const newSession = await api.createChatSession({
          paper_id: paper?.paper_id || null,
          title: null, // Will be set from first message
        });
        sessionId = newSession.id;
        setCurrentSessionId(sessionId);
      } catch (err) {
        console.error("Error creating session:", err);
      }
    }

    // Save user message if authenticated
    if (isAuthenticated && sessionId) {
      try {
        await api.addChatMessage(sessionId, {
          role: "user",
          content: userMessage.content,
        });
      } catch (err) {
        console.error("Error saving user message:", err);
      }
    }

    try {
      let assistantMessage: Message;
      let metadata: Record<string, unknown> = {};

      // Use PDF-enhanced Q&A if enabled and in paper mode
      if (usePdfContent && mode === "paper" && paper) {
        const response = await api.askQuestionWithPDF({
          question: userMessage.content,
          paper_id: paper.paper_id,
          history: getConversationHistory(),
          top_k: 5,
        });

        assistantMessage = {
          id: `assistant-${Date.now()}`,
          role: "assistant",
          content: response.answer,
          pdfSources: response.sources,
          timestamp: new Date(),
          usedPdf: true,
        };

        metadata = { pdfSources: response.sources, usedPdf: true };
        setPdfStatus((prev) => ({ ...prev, cached: response.cached }));
      } else {
        // Regular Q&A
        const response = await api.askQuestion({
          question: userMessage.content,
          paper_id: mode === "paper" && paper ? paper.paper_id : undefined,
          history: getConversationHistory(),
          top_k: 5,
        });

        assistantMessage = {
          id: `assistant-${Date.now()}`,
          role: "assistant",
          content: response.answer,
          sources: response.citations,
          timestamp: new Date(),
          usedPdf: false,
        };

        metadata = { sources: response.citations };
      }

      setMessages((prev) => [...prev, assistantMessage]);

      // Save assistant message if authenticated
      if (isAuthenticated && sessionId) {
        try {
          await api.addChatMessage(sessionId, {
            role: "assistant",
            content: assistantMessage.content,
            metadata: JSON.stringify(metadata),
          });
        } catch (err) {
          console.error("Error saving assistant message:", err);
        }
      }
    } catch (err) {
      console.error("Error sending message:", err);
      const errorMessage =
        err instanceof Error ? err.message : "Failed to get response";
      setError(errorMessage);

      // Add error message to chat
      const errorAssistantMessage: Message = {
        id: `error-${Date.now()}`,
        role: "assistant",
        content: `Sorry, I encountered an error: ${errorMessage}. Please try again.`,
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, errorAssistantMessage]);
    } finally {
      setIsLoading(false);
    }
  }, [input, isLoading, messages, mode, paper, usePdfContent, isAuthenticated, currentSessionId]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const clearConversation = () => {
    if (currentSessionId && isAuthenticated) {
      deleteSession(currentSessionId);
    } else {
      setMessages([]);
      setError(null);
    }
  };

  const copyMessage = async (content: string, id: string) => {
    await navigator.clipboard.writeText(content);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  // Suggested questions
  const suggestedQuestions = paper
    ? usePdfContent
      ? [
          "What are the main experimental results?",
          "Describe the methodology in detail.",
          "What datasets were used in the experiments?",
          "What are the ablation study findings?",
        ]
      : [
          "What is the main contribution of this paper?",
          "What methodology does this paper use?",
          "What are the key results?",
          "What are the limitations of this work?",
        ]
    : [
        "What are the latest advances in transformer architectures?",
        "How does RLHF work in language models?",
        "What are the key challenges in federated learning?",
      ];

  // History view
  if (showHistory) {
    return (
      <Sheet open={open} onOpenChange={onOpenChange}>
        <SheetContent
          side="right"
          className="w-full sm:w-[540px] p-0 flex flex-col"
        >
          <SheetHeader className="px-4 py-3 border-b">
            <div className="flex items-center gap-2">
              <Button
                variant="ghost"
                size="icon"
                onClick={() => setShowHistory(false)}
              >
                <ChevronLeft className="h-4 w-4" />
              </Button>
              <SheetTitle>Conversation History</SheetTitle>
            </div>
          </SheetHeader>

          <ScrollArea className="flex-1 px-4 py-4">
            {loadingSessions ? (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
              </div>
            ) : sessions.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                <History className="h-12 w-12 mx-auto mb-4 opacity-50" />
                <p>No saved conversations</p>
                <p className="text-sm mt-1">
                  Your conversations will appear here
                </p>
              </div>
            ) : (
              <div className="space-y-2">
                {sessions.map((session) => (
                  <div
                    key={session.id}
                    className={cn(
                      "p-3 rounded-lg border cursor-pointer hover:bg-muted/50 transition-colors",
                      currentSessionId === session.id && "bg-muted border-primary"
                    )}
                    onClick={() => loadSession(session.id)}
                  >
                    <div className="flex items-start justify-between">
                      <div className="flex-1 min-w-0">
                        <p className="font-medium truncate">
                          {session.title || "Untitled conversation"}
                        </p>
                        <p className="text-xs text-muted-foreground mt-1">
                          {session.message_count} messages •{" "}
                          {new Date(session.updated_at).toLocaleDateString()}
                        </p>
                      </div>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 shrink-0"
                        onClick={(e) => {
                          e.stopPropagation();
                          deleteSession(session.id);
                        }}
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </ScrollArea>

          <div className="p-4 border-t">
            <Button className="w-full" onClick={startNewSession}>
              <Plus className="h-4 w-4 mr-2" />
              New Conversation
            </Button>
          </div>
        </SheetContent>
      </Sheet>
    );
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        side="right"
        className="w-full sm:w-[540px] p-0 flex flex-col"
      >
        {/* Header */}
        <SheetHeader className="px-4 py-3 border-b">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="h-8 w-8 rounded-full bg-primary/20 flex items-center justify-center">
                <Sparkles className="h-4 w-4 text-primary" />
              </div>
              <div>
                <SheetTitle className="text-left">
                  {paper ? "Ask about this paper" : "Research Assistant"}
                </SheetTitle>
                {paper && (
                  <p className="text-xs text-muted-foreground truncate max-w-[300px]">
                    {paper.title}
                  </p>
                )}
              </div>
            </div>
            <div className="flex items-center gap-1">
              {isAuthenticated && (
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => {
                        loadSessions();
                        setShowHistory(true);
                      }}
                    >
                      <History className="h-4 w-4" />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent>View history</TooltipContent>
                </Tooltip>
              )}
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={clearConversation}
                    disabled={messages.length === 0}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </TooltipTrigger>
                <TooltipContent>Clear conversation</TooltipContent>
              </Tooltip>
            </div>
          </div>

          {/* Mode Toggle */}
          {paper && (
            <>
              <div className="flex gap-2 mt-2">
                <Button
                  variant={mode === "paper" ? "default" : "outline"}
                  size="sm"
                  onClick={() => setMode("paper")}
                  className="flex-1"
                >
                  <FileText className="h-4 w-4 mr-2" />
                  This Paper
                </Button>
                <Button
                  variant={mode === "global" ? "default" : "outline"}
                  size="sm"
                  onClick={() => setMode("global")}
                  className="flex-1"
                >
                  <Globe className="h-4 w-4 mr-2" />
                  All Papers
                </Button>
              </div>

              {/* PDF Enhanced Toggle - Only show when in paper mode */}
              {mode === "paper" && (
                <div className="flex items-center justify-between mt-3 p-3 rounded-lg bg-muted/50 border">
                  <div className="flex items-center gap-2">
                    <BookOpen className="h-4 w-4 text-primary" />
                    <div>
                      <Label
                        htmlFor="pdf-mode"
                        className="text-sm font-medium cursor-pointer"
                      >
                        Use Full PDF Content
                      </Label>
                      <p className="text-xs text-muted-foreground">
                        Better answers using entire paper
                      </p>
                    </div>
                  </div>
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <div className="flex items-center gap-2">
                        {pdfStatus.cached && usePdfContent && (
                          <Badge
                            variant="outline"
                            className="text-xs text-green-600 border-green-600"
                          >
                            Cached
                          </Badge>
                        )}
                        <Switch
                          id="pdf-mode"
                          checked={usePdfContent}
                          onCheckedChange={setUsePdfContent}
                        />
                      </div>
                    </TooltipTrigger>
                    <TooltipContent side="left">
                      <p className="max-w-[200px] text-xs">
                        When enabled, the AI will download and analyze the full
                        PDF for more detailed answers. First request may take
                        longer.
                      </p>
                    </TooltipContent>
                  </Tooltip>
                </div>
              )}
            </>
          )}
        </SheetHeader>

        {/* Messages */}
        <ScrollArea className="flex-1 px-4 py-4" ref={scrollRef}>
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center">
              <div className="h-16 w-16 rounded-full bg-muted flex items-center justify-center mb-4">
                <Bot className="h-8 w-8 text-muted-foreground" />
              </div>
              <h3 className="font-medium mb-2">
                {paper ? "Ask about this paper" : "Research Assistant"}
              </h3>
              <p className="text-sm text-muted-foreground mb-6 max-w-[300px]">
                {paper
                  ? usePdfContent
                    ? "I can answer detailed questions using the full PDF content, including methodology, experiments, and results."
                    : "I can answer questions about this paper's contributions, methodology, and results."
                  : "I can help you explore research topics and find answers across papers."}
              </p>

              {/* Auth notice */}
              {!isAuthenticated && (
                <div className="flex items-center gap-2 mb-4 p-2 rounded-lg bg-muted text-muted-foreground text-xs">
                  <History className="h-4 w-4" />
                  <span>Sign in to save conversations</span>
                </div>
              )}

              {/* PDF Mode Notice */}
              {paper && usePdfContent && (
                <div className="flex items-center gap-2 mb-4 p-2 rounded-lg bg-primary/10 text-primary text-xs">
                  <BookOpen className="h-4 w-4" />
                  <span>PDF mode enabled - more detailed answers</span>
                </div>
              )}

              {/* Suggested Questions */}
              <div className="flex flex-col gap-2 w-full max-w-[300px]">
                <span className="text-xs text-muted-foreground mb-1">
                  Try asking:
                </span>
                {suggestedQuestions.map((q) => (
                  <Button
                    key={q}
                    variant="outline"
                    size="sm"
                    className="text-left justify-start h-auto py-2 px-3 text-wrap"
                    onClick={() => {
                      setInput(q);
                      inputRef.current?.focus();
                    }}
                  >
                    {q}
                  </Button>
                ))}
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <AnimatePresence>
                {messages.map((message) => (
                  <motion.div
                    key={message.id}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -10 }}
                    className={cn(
                      "flex gap-3",
                      message.role === "user" && "flex-row-reverse"
                    )}
                  >
                    {/* Avatar */}
                    <div
                      className={cn(
                        "h-8 w-8 rounded-full flex-shrink-0 flex items-center justify-center",
                        message.role === "user"
                          ? "bg-primary text-primary-foreground"
                          : "bg-muted"
                      )}
                    >
                      {message.role === "user" ? (
                        <User className="h-4 w-4" />
                      ) : (
                        <Bot className="h-4 w-4" />
                      )}
                    </div>

                    {/* Message Content */}
                    <div
                      className={cn(
                        "flex-1 max-w-[85%]",
                        message.role === "user" && "text-right"
                      )}
                    >
                      <div
                        className={cn(
                          "inline-block rounded-2xl px-4 py-2 text-sm",
                          message.role === "user"
                            ? "bg-primary text-primary-foreground"
                            : "bg-muted"
                        )}
                      >
                        {/* PDF Badge */}
                        {message.role === "assistant" && message.usedPdf && (
                          <div className="flex items-center gap-1 mb-2 text-xs text-primary">
                            <BookOpen className="h-3 w-3" />
                            <span>Based on full PDF</span>
                          </div>
                        )}

                        <p className="whitespace-pre-wrap text-left">
                          {message.content}
                        </p>

                        {/* Regular Sources */}
                        {message.sources && message.sources.length > 0 && (
                          <div className="mt-3 pt-3 border-t border-current/20">
                            <span className="text-xs opacity-70">Sources:</span>
                            {message.sources.map((source) => (
                              <div
                                key={source.paper_id}
                                className="mt-1 text-xs opacity-70"
                              >
                                • {source.title || source.paper_id}
                              </div>
                            ))}
                          </div>
                        )}

                        {/* PDF Sources */}
                        {message.pdfSources &&
                          message.pdfSources.length > 0 && (
                            <div className="mt-3 pt-3 border-t border-current/20">
                              <span className="text-xs opacity-70">
                                Referenced Sections:
                              </span>
                              {message.pdfSources
                                .slice(0, 3)
                                .map((source, i) => (
                                  <div
                                    key={i}
                                    className="mt-1 text-xs opacity-70"
                                  >
                                    <span className="font-medium">
                                      Page {source.page}:
                                    </span>{" "}
                                    {source.preview.slice(0, 100)}...
                                  </div>
                                ))}
                              {message.pdfSources.length > 3 && (
                                <div className="mt-1 text-xs opacity-50">
                                  +{message.pdfSources.length - 3} more sections
                                </div>
                              )}
                            </div>
                          )}
                      </div>

                      {/* Copy Button for Assistant */}
                      {message.role === "assistant" && (
                        <Button
                          variant="ghost"
                          size="icon"
                          className="h-6 w-6 mt-1"
                          onClick={() =>
                            copyMessage(message.content, message.id)
                          }
                        >
                          {copiedId === message.id ? (
                            <Check className="h-3 w-3 text-green-500" />
                          ) : (
                            <Copy className="h-3 w-3" />
                          )}
                        </Button>
                      )}
                    </div>
                  </motion.div>
                ))}
              </AnimatePresence>

              {/* Loading Indicator */}
              {isLoading && (
                <motion.div
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="flex gap-3"
                >
                  <div className="h-8 w-8 rounded-full bg-muted flex items-center justify-center">
                    <Bot className="h-4 w-4" />
                  </div>
                  <div className="bg-muted rounded-2xl px-4 py-3">
                    <div className="flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" />
                      <span className="text-sm text-muted-foreground">
                        {usePdfContent && mode === "paper"
                          ? pdfStatus.cached
                            ? "Analyzing PDF content..."
                            : "Downloading and processing PDF (this may take a moment)..."
                          : "Thinking..."}
                      </span>
                    </div>
                  </div>
                </motion.div>
              )}
            </div>
          )}
        </ScrollArea>

        {/* Input Area */}
        <div className="p-4 border-t bg-card">
          <div className="flex gap-2">
            <Textarea
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={
                usePdfContent && mode === "paper"
                  ? "Ask detailed questions about the paper..."
                  : mode === "paper"
                  ? "Ask about this paper..."
                  : "Ask a research question..."
              }
              className="min-h-[80px] resize-none"
              disabled={isLoading}
            />
          </div>
          <div className="flex items-center justify-between mt-2">
            <div className="flex items-center gap-2">
              <Badge variant="outline" className="text-xs">
                {usePdfContent && mode === "paper" ? (
                  <>
                    <BookOpen className="h-3 w-3 mr-1" />
                    Full PDF
                  </>
                ) : mode === "paper" ? (
                  <>
                    <FileText className="h-3 w-3 mr-1" />
                    Paper
                  </>
                ) : (
                  <>
                    <Globe className="h-3 w-3 mr-1" />
                    Global
                  </>
                )}
              </Badge>
              {isAuthenticated && currentSessionId && (
                <Badge variant="secondary" className="text-xs">
                  Saving
                </Badge>
              )}
            </div>
            <Button
              onClick={handleSend}
              disabled={!input.trim() || isLoading}
              size="sm"
            >
              {isLoading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <>
                  <Send className="h-4 w-4 mr-2" />
                  Send
                </>
              )}
            </Button>
          </div>
        </div>
      </SheetContent>
    </Sheet>
  );
}
