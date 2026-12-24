import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertCircle,
  ArrowLeft,
  Bot,
  ChevronDown,
  ChevronUp,
  MessageSquarePlus,
  Send,
  Trash2,
  User as UserIcon,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { apiClient } from "@/api/client";
import { AppHeader } from "@/components/layout/AppHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type {
  ConversationResponse,
  MessageResponse,
  RepositoryResponse,
  RetrievalMode,
  UserResponse,
} from "@/types/api";

interface ChatPageProps {
  user: UserResponse | null;
  onLogout: () => void;
}

export function ChatPage({ user, onLogout }: ChatPageProps) {
  const { repoId } = useParams<{ repoId: string }>();
  const [repo, setRepo] = useState<RepositoryResponse | null>(null);
  const [conversations, setConversations] = useState<ConversationResponse[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageResponse[]>([]);
  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState<RetrievalMode>("dependency_hybrid");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedMsgId, setExpandedMsgId] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    if (!repoId || !user) return;
    try {
      const [repoData, convs] = await Promise.all([
        apiClient.getRepository(repoId),
        apiClient.listConversations(repoId),
      ]);
      setRepo(repoData);
      setConversations(convs);
      if (convs.length > 0 && !activeConvId) {
        setActiveConvId(convs[0].id);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load chat workspace");
    }
  }, [repoId, user, activeConvId]);

  const loadMessages = useCallback(async (convId: string) => {
    try {
      const msgs = await apiClient.listMessages(convId);
      setMessages(msgs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversation messages");
    }
  }, []);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  useEffect(() => {
    if (activeConvId) {
      void loadMessages(activeConvId);
    } else {
      setMessages([]);
    }
  }, [activeConvId, loadMessages]);

  async function handleNewConversation() {
    if (!repoId) return;
    setError(null);
    try {
      const created = await apiClient.createConversation(repoId);
      setConversations((prev) => [created, ...prev]);
      setActiveConvId(created.id);
      setMessages([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create conversation");
    }
  }

  async function handleDeleteConversation(convId: string) {
    setError(null);
    try {
      await apiClient.deleteConversation(convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConvId === convId) {
        setActiveConvId(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete conversation");
    }
  }

  async function handleSend(e: FormEvent) {
    e.preventDefault();
    if (!repoId || !question.trim()) return;
    setSending(true);
    setError(null);
    try {
      let targetConvId = activeConvId;
      if (!targetConvId) {
        const created = await apiClient.createConversation(repoId, question.trim().slice(0, 60));
        setConversations((prev) => [created, ...prev]);
        setActiveConvId(created.id);
        targetConvId = created.id;
      }

      const turn = await apiClient.sendChatMessage(targetConvId, {
        content: question.trim(),
        mode,
        top_k: 8,
      });
      setMessages((prev) => [...prev, turn.user_message, turn.assistant_message]);
      setConversations((prev) =>
        prev.map((c) => (c.id === turn.conversation.id ? turn.conversation : c)),
      );
      setQuestion("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setSending(false);
    }
  }

  if (!user) {
    return (
      <div className="min-h-screen pb-16 md:pb-0 text-foreground">
        <AppHeader user={null} onLogout={onLogout} />
        <main className="mx-auto max-w-3xl px-6 py-16 text-center">
          <Link to="/auth">
            <Button>Sign In to Open Repository Chat</Button>
          </Link>
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen pb-16 md:pb-0 text-foreground">
      <AppHeader user={user} onLogout={onLogout} />

      <main className="mx-auto max-w-[1320px] space-y-5 px-6 py-5 sm:px-10">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <Link
              to={`/repositories/${repoId}`}
              className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Back to {repo?.full_name || "Repository"}
            </Link>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight">
              Repository AI Chat {repo ? `· ${repo.full_name}` : ""}
            </h1>
            <p className="text-sm text-muted-foreground">
              Dependency-aware conversational RAG with verified source file and line citations.
            </p>
          </div>
          <Button size="sm" onClick={() => void handleNewConversation()} className="gap-1.5">
            <MessageSquarePlus className="h-4 w-4" /> New Chat
          </Button>
        </div>

        <div className="grid gap-4 lg:grid-cols-12">
          {/* Conversation History Sidebar */}
          <Card className="lg:col-span-3">
            <CardHeader className="pb-3">
              <CardTitle className="text-sm">Conversations ({conversations.length})</CardTitle>
              <CardDescription className="text-xs">
                Scoped to commit {repo?.latest_version?.commit_sha.slice(0, 7) || "—"}
              </CardDescription>
            </CardHeader>
            <CardContent className="max-h-[540px] space-y-1.5 overflow-y-auto">
              {conversations.length === 0 ? (
                <div className="text-xs text-muted-foreground">
                  No conversations yet. Ask a question to begin.
                </div>
              ) : (
                conversations.map((conv) => (
                  <div
                    key={conv.id}
                    className={`flex items-center justify-between rounded-md border px-2.5 py-2 text-xs ${
                      activeConvId === conv.id
                        ? "border-primary bg-primary/10 text-foreground"
                        : "border-border text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setActiveConvId(conv.id)}
                      className="truncate pr-2 text-left font-medium"
                    >
                      {conv.title}
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDeleteConversation(conv.id)}
                      title="Delete conversation"
                    >
                      <Trash2 className="h-3.5 w-3.5 text-muted-foreground hover:text-rose-400" />
                    </button>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          {/* Chat Thread & Prompt Composer */}
          <Card className="flex flex-col lg:col-span-9">
            <CardHeader className="border-b border-border pb-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle className="text-sm">Repository Assistant</CardTitle>
                <div className="flex items-center gap-2 text-xs">
                  <span className="text-muted-foreground">Retrieval:</span>
                  <select
                    className="h-8 rounded-md border border-input bg-background px-2 text-xs text-foreground"
                    value={mode}
                    onChange={(e) => setMode(e.target.value as RetrievalMode)}
                  >
                    <option value="dependency_hybrid">Dependency-Aware Hybrid</option>
                    <option value="bm25_vector">BM25 + Vector (RRF)</option>
                    <option value="vector">Vector Only</option>
                    <option value="bm25">BM25 Lexical Only</option>
                  </select>
                </div>
              </div>
            </CardHeader>

            <CardContent className="flex flex-1 flex-col justify-between gap-4 pt-4">
              <div className="max-h-[460px] space-y-4 overflow-y-auto pr-1">
                {messages.length === 0 ? (
                  <div className="py-12 text-center text-sm text-muted-foreground">
                    Ask about architecture, functions, imports, or implementation details in{" "}
                    <strong className="text-foreground">{repo?.full_name || "this repo"}</strong>.
                  </div>
                ) : (
                  messages.map((msg) => {
                    const isAssistant = msg.role === "assistant";
                    const expanded = expandedMsgId === msg.id;
                    return (
                      <div
                        key={msg.id}
                        className={`space-y-2 rounded-lg border p-4 text-sm ${
                          isAssistant
                            ? "border-border bg-background"
                            : "border-primary/30 bg-primary/5"
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                          <span className="flex items-center gap-1.5 font-medium text-foreground">
                            {isAssistant ? (
                              <Bot className="h-3.5 w-3.5 text-primary" />
                            ) : (
                              <UserIcon className="h-3.5 w-3.5 text-primary" />
                            )}
                            {isAssistant ? "StackMind" : user.username}
                          </span>
                          {isAssistant && (
                            <div className="flex flex-wrap items-center gap-1.5">
                              {msg.model_name && <Badge variant="secondary">{msg.model_name}</Badge>}
                              <Badge variant="secondary">{msg.retrieval_mode}</Badge>
                              <span>
                                {msg.prompt_tokens + msg.completion_tokens} tok · RAG{" "}
                                {msg.retrieval_latency_ms}ms · LLM {msg.llm_latency_ms}ms
                              </span>
                            </div>
                          )}
                        </div>

                        <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>

                        {isAssistant && msg.citations.length > 0 && (
                          <div className="space-y-2 pt-2">
                            <button
                              type="button"
                              onClick={() => setExpandedMsgId(expanded ? null : msg.id)}
                              className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                            >
                              {expanded ? (
                                <ChevronUp className="h-3.5 w-3.5" />
                              ) : (
                                <ChevronDown className="h-3.5 w-3.5" />
                              )}
                              {msg.citations.length} Source Citations
                            </button>

                            <div className="flex flex-wrap gap-1.5">
                              {msg.citations.map((cit) => (
                                <Badge key={cit.chunk_id} variant="secondary" className="font-mono">
                                  {cit.file_path}:{cit.start_line}-{cit.end_line}
                                  {cit.symbol_name ? ` (${cit.symbol_name})` : ""}
                                </Badge>
                              ))}
                            </div>

                            {expanded && (
                              <div className="space-y-2 pt-1">
                                {msg.citations.map((cit) => (
                                  <div
                                    key={cit.chunk_id}
                                    className="rounded-md border border-border bg-card p-2.5 text-xs"
                                  >
                                    <div className="mb-1 flex items-center justify-between text-muted-foreground">
                                      <span className="font-mono text-primary">
                                        {cit.file_path}:{cit.start_line}-{cit.end_line}
                                      </span>
                                      <span>{cit.retrieval_reason}</span>
                                    </div>
                                    <pre className="max-h-40 overflow-auto font-mono text-[11px]">
                                      <code>{cit.snippet_preview}</code>
                                    </pre>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>

              {error && (
                <div className="flex items-start gap-2 rounded-md border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-300">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              <form onSubmit={handleSend} className="flex gap-2">
                <Input
                  placeholder="Ask how a module, class, or function works..."
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  disabled={sending}
                  required
                />
                <Button type="submit" disabled={sending} className="gap-1.5">
                  <Send className="h-3.5 w-3.5" />
                  {sending ? "Thinking..." : "Send"}
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      </main>
    </div>
  );
}
