"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Camera,
  Check,
  Copy,
  FileText,
  Image as ImageIcon,
  ImagePlus,
  Loader2,
  Menu,
  MessageSquare,
  Mic,
  PanelLeftClose,
  PanelLeftOpen,
  Paperclip,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Send,
  Settings as SettingsIcon,
  Sparkles,
  Trash2,
  Wand2,
  X,
} from "lucide-react";
import RobotOrbitHero from "./RobotOrbitHero";
import ProtectedImage from "./ProtectedImage";
import SettingsModal from "./SettingsModal";
import VoiceAssistantModal from "./VoiceAssistantModal";
import { api } from "@/lib/api";
import type {
  ChatMessage,
  Conversation,
  ImageUsageAllowance,
  PdfDocument,
  User,
  UserSettings,
} from "@/lib/types";

interface ChatWorkspaceProps {
  user: User;
  onUserUpdated: (user: User) => void;
  onLogout: () => void;
}

type ComposerMode = "chat" | "pdf_rag" | "image_gen" | "image_edit" | "vision";

export default function ChatWorkspace({
  user,
  onUserUpdated,
  onLogout,
}: ChatWorkspaceProps) {
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);

  const [pdfs, setPdfs] = useState<PdfDocument[]>([]);
  const [selectedPdfIds, setSelectedPdfIds] = useState<string[]>([]);
  const [ragStyle, setRagStyle] = useState<string>("standard");
  const [pdfUploading, setPdfUploading] = useState(false);

  const [pendingImage, setPendingImage] = useState<{
    file_id: string;
    filename: string;
    url: string;
  } | null>(null);
  const [editSourceImage, setEditSourceImage] = useState<{
    file_id: string;
    url: string;
  } | null>(null);

  const [mode, setMode] = useState<ComposerMode>("chat");
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [attachMenuOpen, setAttachMenuOpen] = useState(false);

  const [allowance, setAllowance] = useState<ImageUsageAllowance | null>(null);
  const [userSettings, setUserSettings] = useState<UserSettings>({
    theme: "dark",
    voice_output_enabled: true,
    language: "en",
    notifications_enabled: true,
  });

  const [settingsOpen, setSettingsOpen] = useState(false);
  const [voiceOpen, setVoiceOpen] = useState(false);

  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameText, setRenameText] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const pdfInputRef = useRef<HTMLInputElement | null>(null);
  const imageInputRef = useRef<HTMLInputElement | null>(null);
  const cameraInputRef = useRef<HTMLInputElement | null>(null);

  const loadInitialData = useCallback(async () => {
    try {
      const [convs, docs, allow, sett] = await Promise.all([
        api.listConversations(),
        api.listPdfs(),
        api.getImageAllowance(),
        api.getSettings(),
      ]);
      setConversations(convs);
      setPdfs(docs);
      setAllowance(allow);
      setUserSettings(sett);
    } catch {
      // handled gracefully
    }
  }, []);

  useEffect(() => {
    loadInitialData();
  }, [loadInitialData]);

  useEffect(() => {
    const timer = setTimeout(() => {
      api.listConversations(searchQuery.trim() || undefined).then(setConversations).catch(() => {});
    }, 200);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const openConversation = async (convId: string) => {
    setActiveConvId(convId);
    setMobileMenuOpen(false);
    setErrorBanner(null);
    try {
      const msgs = await api.getMessages(convId);
      setMessages(msgs);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to load messages.");
    }
  };

  const startNewChat = () => {
    setActiveConvId(null);
    setMessages([]);
    setPendingImage(null);
    setEditSourceImage(null);
    setMode(selectedPdfIds.length > 0 ? "pdf_rag" : "chat");
    setErrorBanner(null);
    setMobileMenuOpen(false);
  };

  const handlePdfUpload = async (file: File) => {
    setPdfUploading(true);
    setErrorBanner(null);
    try {
      const doc = await api.uploadPdf(file);
      setPdfs((prev) => [doc, ...prev]);
      if (doc.status === "ready") {
        setSelectedPdfIds((prev) => (prev.includes(doc.id) ? prev : [doc.id, ...prev]));
        setMode("pdf_rag");
      } else if (doc.status === "failed") {
        setErrorBanner(doc.error_message || "PDF processing failed.");
      }
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "PDF upload failed.");
    } finally {
      setPdfUploading(false);
    }
  };

  const handleImageUpload = async (file: File) => {
    setErrorBanner(null);
    try {
      const uploaded = await api.uploadImage(file);
      setPendingImage(uploaded);
      setEditSourceImage(null);
      setMode("vision");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Image upload failed.");
    }
  };

  const handleSend = async (overrideText?: string) => {
    const text = (overrideText ?? input).trim();
    if (!text && !pendingImage) return;

    setErrorBanner(null);
    setSending(true);
    setInput("");

    try {
      // 1. Image Understanding
      if (mode === "vision" && pendingImage) {
        const question = text || "Describe and analyse this image in detail.";
        const tempUser: ChatMessage = {
          id: `tmp-u-${Date.now()}`,
          conversation_id: activeConvId || "pending",
          role: "user",
          content: question,
          modality: "vision",
          attachments_json: [
            {
              file_id: pendingImage.file_id,
              filename: pendingImage.filename,
              content_type: "image/png",
              file_kind: "image",
              url: pendingImage.url,
            },
          ],
          created_at: new Date().toISOString(),
        };
        setMessages((prev) => [...prev, tempUser]);

        const res = await api.understandImage({
          file_id: pendingImage.file_id,
          question,
          conversation_id: activeConvId,
        });
        setPendingImage(null);
        setMode("chat");
        setActiveConvId(res.conversation_id);
        const refreshed = await api.getMessages(res.conversation_id);
        setMessages(refreshed);
        api.listConversations().then(setConversations).catch(() => {});
        return;
      }

      // 2. Image Generation (3 per 24h limit)
      if (mode === "image_gen") {
        const res = await api.generateImage({
          prompt: text,
          conversation_id: activeConvId,
        });
        setAllowance(res.allowance);
        setActiveConvId(res.conversation_id);
        const refreshed = await api.getMessages(res.conversation_id);
        setMessages(refreshed);
        setMode("chat");
        api.listConversations().then(setConversations).catch(() => {});
        return;
      }

      // 3. Image Editing
      if (mode === "image_edit" && editSourceImage) {
        const res = await api.editImage({
          source_file_id: editSourceImage.file_id,
          instruction: text,
          conversation_id: activeConvId,
        });
        setEditSourceImage(null);
        setMode("chat");
        setActiveConvId(res.conversation_id);
        const refreshed = await api.getMessages(res.conversation_id);
        setMessages(refreshed);
        api.listConversations().then(setConversations).catch(() => {});
        return;
      }

      // 4. PDF RAG Q&A
      if (mode === "pdf_rag" || selectedPdfIds.length > 0) {
        const tempUser: ChatMessage = {
          id: `tmp-u-${Date.now()}`,
          conversation_id: activeConvId || "pending",
          role: "user",
          content: text,
          modality: "pdf_rag",
          created_at: new Date().toISOString(),
        };
        setMessages((prev) => [...prev, tempUser]);

        const res = await api.queryRag({
          question: text,
          document_ids: selectedPdfIds.length ? selectedPdfIds : undefined,
          conversation_id: activeConvId,
          style: ragStyle,
        });
        setActiveConvId(res.conversation_id);
        const refreshed = await api.getMessages(res.conversation_id);
        setMessages(refreshed);
        api.listConversations().then(setConversations).catch(() => {});
        return;
      }

      // 5. General Streaming Chat
      const tempUserId = `tmp-u-${Date.now()}`;
      const tempBotId = `tmp-a-${Date.now()}`;
      setMessages((prev) => [
        ...prev,
        {
          id: tempUserId,
          conversation_id: activeConvId || "pending",
          role: "user",
          content: text,
          modality: "text",
          created_at: new Date().toISOString(),
        },
        {
          id: tempBotId,
          conversation_id: activeConvId || "pending",
          role: "assistant",
          content: "",
          modality: "text",
          created_at: new Date().toISOString(),
        },
      ]);

      let resolvedConvId = activeConvId;
      await api.streamMessage(
        { conversation_id: activeConvId, content: text },
        {
          onMeta: (meta) => {
            resolvedConvId = meta.conversation_id;
            setActiveConvId(meta.conversation_id);
          },
          onDelta: (delta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId ? { ...m, content: m.content + delta } : m
              )
            );
          },
          onDone: (done) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId ? { ...m, id: done.message_id, content: done.content } : m
              )
            );
            if (resolvedConvId) {
              api.listConversations().then(setConversations).catch(() => {});
            }
          },
          onError: (err) => {
            setErrorBanner(err);
          },
        }
      );
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to send message.");
      api.getImageAllowance().then(setAllowance).catch(() => {});
    } finally {
      setSending(false);
    }
  };

  const handleRegenerate = async () => {
    if (!activeConvId || sending) return;
    setSending(true);
    setErrorBanner(null);
    try {
      await api.regenerateMessage(activeConvId);
      const refreshed = await api.getMessages(activeConvId);
      setMessages(refreshed);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Regeneration failed.");
    } finally {
      setSending(false);
    }
  };

  const handleCopy = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const isEmptyState = messages.length === 0;

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#211F28] border-r border-[#312D3D] w-72">
      {/* Sidebar Top */}
      <div className="p-3.5 flex items-center justify-between border-b border-[#312D3D]">
        <button
          type="button"
          onClick={startNewChat}
          className="flex-1 flex items-center gap-2 rounded-xl bg-[#A99AE5] hover:bg-[#9988DC] px-3 py-2 text-xs font-semibold text-[#151419] transition cursor-pointer"
        >
          <Plus className="h-4 w-4" />
          New Chat
        </button>
        <button
          type="button"
          onClick={() => setSidebarOpen(false)}
          aria-label="Collapse sidebar"
          className="hidden md:flex ml-2 rounded-xl p-2 text-[#AAA7B5] hover:text-[#F5F4FA] hover:bg-[#282532] cursor-pointer"
        >
          <PanelLeftClose className="h-4 w-4" />
        </button>
      </div>

      {/* Search */}
      <div className="px-3.5 pt-3">
        <div className="relative">
          <Search className="h-3.5 w-3.5 text-[#AAA7B5] absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search conversations..."
            className="w-full rounded-xl bg-[#151419] border border-[#312D3D] pl-8 pr-3 py-1.5 text-xs text-[#F5F4FA] placeholder-[#AAA7B5]/60 focus:outline-none focus:border-[#A99AE5]"
          />
        </div>
      </div>

      {/* PDFs Section */}
      <div className="px-3.5 pt-4 pb-2 border-b border-[#312D3D]">
        <div className="flex items-center justify-between mb-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#AAA7B5]">
            PDF Knowledge ({pdfs.length})
          </span>
          <button
            type="button"
            onClick={() => pdfInputRef.current?.click()}
            disabled={pdfUploading}
            className="text-[11px] text-[#91B5D2] hover:underline flex items-center gap-1 cursor-pointer"
          >
            {pdfUploading ? <Loader2 className="h-3 w-3 animate-spin" /> : <Plus className="h-3 w-3" />}
            Upload PDF
          </button>
        </div>
        {pdfs.length > 0 && (
          <div className="space-y-1 max-h-32 overflow-y-auto pr-1">
            {pdfs.map((doc) => {
              const selected = selectedPdfIds.includes(doc.id);
              return (
                <div
                  key={doc.id}
                  className={`flex items-center justify-between rounded-lg px-2 py-1.5 text-xs transition ${
                    selected
                      ? "bg-[#91B5D2]/15 border border-[#91B5D2]/40 text-[#F5F4FA]"
                      : "bg-[#151419]/60 border border-transparent text-[#AAA7B5] hover:text-[#F5F4FA]"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => {
                      if (doc.status !== "ready") return;
                      setSelectedPdfIds((prev) =>
                        prev.includes(doc.id)
                          ? prev.filter((id) => id !== doc.id)
                          : [...prev, doc.id]
                      );
                      setMode("pdf_rag");
                    }}
                    className="flex items-center gap-1.5 truncate text-left flex-1 cursor-pointer"
                    title={`${doc.title} (${doc.status})`}
                  >
                    <FileText className="h-3.5 w-3.5 shrink-0 text-[#91B5D2]" />
                    <span className="truncate">{doc.title}</span>
                  </button>
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#282532] text-[#AAA7B5] ml-1 shrink-0">
                    {doc.status === "ready" ? `${doc.page_count}p` : doc.status}
                  </span>
                  <button
                    type="button"
                    onClick={async () => {
                      await api.deletePdf(doc.id);
                      setPdfs((prev) => prev.filter((p) => p.id !== doc.id));
                      setSelectedPdfIds((prev) => prev.filter((id) => id !== doc.id));
                    }}
                    aria-label={`Remove ${doc.title}`}
                    className="ml-1 text-[#AAA7B5] hover:text-red-400 cursor-pointer"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Conversation History */}
      <div className="flex-1 overflow-y-auto p-3 space-y-1">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-[#AAA7B5] px-1 mb-1.5">
          Recent Conversations
        </div>
        {conversations.length === 0 ? (
          <p className="text-xs text-[#AAA7B5]/70 px-2 py-3">
            No conversations yet. Start a new chat below.
          </p>
        ) : (
          conversations.map((conv) => {
            const active = conv.id === activeConvId;
            return (
              <div
                key={conv.id}
                className={`group flex items-center justify-between rounded-xl px-2.5 py-2 text-xs transition ${
                  active
                    ? "bg-[#282532] text-[#F5F4FA] border border-[#312D3D]"
                    : "text-[#AAA7B5] hover:bg-[#282532]/60 hover:text-[#F5F4FA]"
                }`}
              >
                {renamingId === conv.id ? (
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      if (!renameText.trim()) return;
                      const updated = await api.renameConversation(conv.id, renameText.trim());
                      setConversations((prev) =>
                        prev.map((c) => (c.id === conv.id ? updated : c))
                      );
                      setRenamingId(null);
                    }}
                    className="flex-1 flex items-center gap-1"
                  >
                    <input
                      autoFocus
                      value={renameText}
                      onChange={(e) => setRenameText(e.target.value)}
                      onBlur={() => setRenamingId(null)}
                      className="w-full rounded bg-[#151419] px-2 py-0.5 text-xs text-[#F5F4FA] border border-[#A99AE5] focus:outline-none"
                    />
                  </form>
                ) : (
                  <button
                    type="button"
                    onClick={() => openConversation(conv.id)}
                    className="flex items-center gap-2 truncate flex-1 text-left cursor-pointer"
                  >
                    <MessageSquare className="h-3.5 w-3.5 shrink-0 text-[#A99AE5]" />
                    <span className="truncate">{conv.title}</span>
                  </button>
                )}

                <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition ml-1">
                  <button
                    type="button"
                    onClick={() => {
                      setRenamingId(conv.id);
                      setRenameText(conv.title);
                    }}
                    aria-label="Rename conversation"
                    className="p-1 hover:text-[#F5F4FA] cursor-pointer"
                  >
                    <Pencil className="h-3 w-3" />
                  </button>
                  {confirmDeleteId === conv.id ? (
                    <button
                      type="button"
                      onClick={async () => {
                        await api.deleteConversation(conv.id);
                        setConversations((prev) => prev.filter((c) => c.id !== conv.id));
                        if (activeConvId === conv.id) startNewChat();
                        setConfirmDeleteId(null);
                      }}
                      className="px-1.5 py-0.5 rounded bg-red-500 text-[10px] text-white font-semibold cursor-pointer"
                    >
                      Del
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(conv.id)}
                      aria-label="Delete conversation"
                      className="p-1 hover:text-red-400 cursor-pointer"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Bottom User & Settings */}
      <div className="p-3 border-t border-[#312D3D] flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="h-8 w-8 rounded-full bg-[#A99AE5]/20 border border-[#A99AE5]/40 flex items-center justify-center text-xs font-semibold text-[#A99AE5] shrink-0">
            {(user.full_name || user.email)[0]?.toUpperCase()}
          </div>
          <div className="min-w-0">
            <div className="text-xs font-medium text-[#F5F4FA] truncate">
              {user.full_name || "User"}
            </div>
            <div className="text-[11px] text-[#AAA7B5] truncate">{user.email}</div>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setSettingsOpen(true)}
          aria-label="Open settings"
          className="rounded-xl p-2 text-[#AAA7B5] hover:text-[#F5F4FA] hover:bg-[#282532] cursor-pointer"
        >
          <SettingsIcon className="h-4 w-4" />
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex h-[100dvh] w-full bg-[#151419] text-[#F5F4FA] overflow-hidden">
      {/* Desktop Sidebar */}
      {sidebarOpen && <aside className="hidden md:block shrink-0">{sidebarContent}</aside>}

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/60"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative z-10 h-full">{sidebarContent}</aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex flex-1 flex-col min-w-0 h-full">
        {/* Top Header */}
        <header className="flex items-center justify-between px-3 sm:px-5 py-3 border-b border-[#312D3D]/80 bg-[#151419]">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open menu"
              className="md:hidden rounded-xl p-2 text-[#AAA7B5] hover:text-[#F5F4FA] hover:bg-[#211F28] cursor-pointer"
            >
              <Menu className="h-5 w-5" />
            </button>
            {!sidebarOpen && (
              <button
                type="button"
                onClick={() => setSidebarOpen(true)}
                aria-label="Expand sidebar"
                className="hidden md:flex rounded-xl p-2 text-[#AAA7B5] hover:text-[#F5F4FA] hover:bg-[#211F28] cursor-pointer"
              >
                <PanelLeftOpen className="h-4 w-4" />
              </button>
            )}
            <span className="text-sm font-semibold tracking-tight text-[#F5F4FA]">
              Deskmate AI
            </span>
            {selectedPdfIds.length > 0 && (
              <span className="hidden sm:inline-flex items-center gap-1 rounded-full bg-[#91B5D2]/15 border border-[#91B5D2]/35 px-2.5 py-0.5 text-[11px] text-[#91B5D2]">
                <FileText className="h-3 w-3" />
                {selectedPdfIds.length} PDF active
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            {allowance && (
              <span
                title="Remaining free-tier image generations in rolling 24h window"
                className="rounded-full bg-[#211F28] border border-[#312D3D] px-2.5 py-1 text-[11px] text-[#AAA7B5]"
              >
                Images:{" "}
                <strong className="text-[#A99AE5]">
                  {allowance.remaining}/{allowance.limit}
                </strong>
              </span>
            )}
            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              aria-label="Settings"
              className="md:hidden rounded-xl p-2 text-[#AAA7B5] hover:text-[#F5F4FA] cursor-pointer"
            >
              <SettingsIcon className="h-4 w-4" />
            </button>
          </div>
        </header>

        {errorBanner && (
          <div className="px-3 sm:px-6 pt-3 bg-[#151419]">
            <div className="max-w-3xl mx-auto flex items-center justify-between gap-3 rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs sm:text-sm text-red-200">
              <span>{errorBanner}</span>
              <button
                type="button"
                onClick={() => setErrorBanner(null)}
                className="text-red-300 hover:text-white cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* Main Content Area */}
        <div className="flex-1 overflow-y-auto px-3 sm:px-6 py-4">

          {isEmptyState ? (
            <div className="min-h-full flex flex-col items-center justify-center max-w-2xl mx-auto text-center gap-4 sm:gap-5 py-4">
              <h1 className="text-xl sm:text-2xl font-semibold text-[#F5F4FA]">
                Hello! How can I help you today?
              </h1>

              <RobotOrbitHero size="md" />

              <p className="text-xs sm:text-sm text-[#AAA7B5] max-w-md">
                Your AI assistant for conversations, documents, images, and voice.
              </p>

              {/* Suggested Actions */}
              <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => {
                    setMode("chat");
                    setInput("Explain quantum computing in simple terms.");
                  }}
                  className="rounded-xl bg-[#211F28] hover:bg-[#2A2733] border border-[#312D3D] px-3.5 py-2 text-xs text-[#F5F4FA] transition cursor-pointer"
                >
                  Ask anything
                </button>
                <button
                  type="button"
                  onClick={() => pdfInputRef.current?.click()}
                  className="rounded-xl bg-[#211F28] hover:bg-[#2A2733] border border-[#312D3D] px-3.5 py-2 text-xs text-[#91B5D2] transition cursor-pointer"
                >
                  Understand a PDF
                </button>
                <button
                  type="button"
                  onClick={() => imageInputRef.current?.click()}
                  className="rounded-xl bg-[#211F28] hover:bg-[#2A2733] border border-[#312D3D] px-3.5 py-2 text-xs text-[#F5F4FA] transition cursor-pointer"
                >
                  Analyse an image
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMode("image_gen");
                    setInput("Generate an animated illustration of a boy holding a book.");
                  }}
                  className="rounded-xl bg-[#211F28] hover:bg-[#2A2733] border border-[#312D3D] px-3.5 py-2 text-xs text-[#A99AE5] transition cursor-pointer"
                >
                  Generate an image
                </button>
                <button
                  type="button"
                  onClick={() => setVoiceOpen(true)}
                  className="rounded-xl bg-[#211F28] hover:bg-[#2A2733] border border-[#312D3D] px-3.5 py-2 text-xs text-[#91B5D2] transition cursor-pointer"
                >
                  Start a voice conversation
                </button>
              </div>
            </div>
          ) : (
            <div className="max-w-3xl mx-auto space-y-5 pb-4">
              {messages.map((msg, idx) => {
                const isUser = msg.role === "user";
                const isLastAssistant =
                  !isUser && idx === messages.length - 1 && !sending;

                return (
                  <div
                    key={msg.id}
                    className={`flex flex-col ${isUser ? "items-end" : "items-start"}`}
                  >
                    <div
                      className={`max-w-[92%] sm:max-w-[82%] rounded-2xl px-3.5 sm:px-4 py-3 text-sm break-words overflow-x-auto ${
                        isUser
                          ? "bg-[#211F28] border border-[#312D3D] text-[#F5F4FA]"
                          : "bg-[#1A1820] border border-[#2B2836] text-[#F5F4FA]"
                      }`}
                    >
                      {/* Attachments (Uploaded / Generated / Edited Images) */}
                      {msg.attachments_json && msg.attachments_json.length > 0 && (
                        <div className="mb-3 space-y-2">
                          {msg.attachments_json.map((att) => (
                            <div key={att.file_id} className="space-y-2">
                              {att.source_url && (
                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                  <div>
                                    <div className="text-[10px] text-[#AAA7B5] mb-1">
                                      Original
                                    </div>
                                    <ProtectedImage
                                      src={att.source_url}
                                      alt="Original"
                                      className="rounded-xl border border-[#312D3D] max-h-52 w-full object-cover"
                                    />
                                  </div>
                                  <div>
                                    <div className="text-[10px] text-[#A99AE5] mb-1">
                                      Edited
                                    </div>
                                    <ProtectedImage
                                      src={att.url}
                                      alt="Edited"
                                      className="rounded-xl border border-[#A99AE5]/40 max-h-52 w-full object-cover"
                                    />
                                  </div>
                                </div>
                              )}
                              {!att.source_url && att.file_kind === "image" && (
                                <ProtectedImage
                                  src={att.url}
                                  alt={att.filename}
                                  className="rounded-xl border border-[#312D3D] max-h-72 object-contain"
                                />
                              )}
                              {!isUser && att.file_kind === "image" && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setEditSourceImage({
                                      file_id: att.file_id,
                                      url: att.url,
                                    });
                                    setMode("image_edit");
                                  }}
                                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#211F28] border border-[#312D3D] px-2.5 py-1 text-xs text-[#91B5D2] hover:border-[#91B5D2] cursor-pointer"
                                >
                                  <Wand2 className="h-3 w-3" />
                                  Edit this image
                                </button>
                              )}
                            </div>
                          ))}
                        </div>
                      )}

                      {/* Message Text */}
                      {isUser ? (
                        <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                      ) : (
                        <div className="prose-assistant">
                          <ReactMarkdown remarkPlugins={[remarkGfm]}>
                            {msg.content || (sending ? "Thinking..." : "")}
                          </ReactMarkdown>
                        </div>
                      )}

                      {/* PDF RAG Page Citations */}
                      {msg.citations_json && msg.citations_json.length > 0 && (
                        <div className="mt-3 pt-2.5 border-t border-[#312D3D] space-y-1.5">
                          <div className="text-[11px] font-medium text-[#91B5D2]">
                            Document Sources
                          </div>
                          <div className="flex flex-wrap gap-1.5">
                            {msg.citations_json.map((c, cIdx) => (
                              <span
                                key={`${c.document_id}-${c.page_number}-${cIdx}`}
                                title={c.excerpt}
                                className="inline-flex items-center gap-1 rounded-lg bg-[#211F28] border border-[#312D3D] px-2 py-1 text-[11px] text-[#AAA7B5]"
                              >
                                <FileText className="h-3 w-3 text-[#91B5D2]" />
                                {c.document_title} · p.{c.page_number}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>

                    {/* Message Timestamp & Assistant Actions */}
                    <div className="flex items-center gap-3 mt-1.5 px-1">
                      <span className="text-[10px] text-[#AAA7B5]/70">
                        {new Date(msg.created_at).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </span>
                      {!isUser && msg.content && (
                        <>
                          <button
                            type="button"
                            onClick={() => handleCopy(msg.id, msg.content)}
                            className="flex items-center gap-1 text-[11px] text-[#AAA7B5] hover:text-[#F5F4FA] cursor-pointer"
                          >
                            {copiedId === msg.id ? (
                              <Check className="h-3 w-3 text-[#A99AE5]" />
                            ) : (
                              <Copy className="h-3 w-3" />
                            )}
                            {copiedId === msg.id ? "Copied" : "Copy"}
                          </button>
                          {isLastAssistant && (
                            <button
                              type="button"
                              onClick={handleRegenerate}
                              className="flex items-center gap-1 text-[11px] text-[#AAA7B5] hover:text-[#F5F4FA] cursor-pointer"
                            >
                              <RefreshCw className="h-3 w-3" />
                              Regenerate
                            </button>
                          )}
                        </>
                      )}
                    </div>
                  </div>
                );
              })}
              {sending && messages[messages.length - 1]?.role === "user" && (
                <div className="flex items-start">
                  <div className="rounded-2xl px-4 py-3 text-sm bg-[#1A1820] border border-[#2B2836] text-[#AAA7B5] flex items-center gap-2">
                    <Loader2 className="h-4 w-4 animate-spin text-[#A99AE5]" />
                    <span>Thinking...</span>
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>
          )}
        </div>

        {/* Bottom Composer */}
        <div className="border-t border-[#312D3D]/80 bg-[#151419] px-3 sm:px-6 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
          <div className="max-w-3xl mx-auto space-y-2">
            {/* Active Mode & Context Pills */}
            <div className="flex flex-wrap items-center gap-2">
              {mode === "pdf_rag" && (
                <div className="flex items-center gap-2 rounded-full bg-[#91B5D2]/15 border border-[#91B5D2]/35 px-3 py-1 text-xs text-[#91B5D2]">
                  <FileText className="h-3.5 w-3.5" />
                  <span>PDF RAG</span>
                  <select
                    value={ragStyle}
                    onChange={(e) => setRagStyle(e.target.value)}
                    className="bg-transparent text-xs text-[#F5F4FA] focus:outline-none cursor-pointer"
                  >
                    <option value="standard" className="bg-[#211F28]">Standard</option>
                    <option value="simple" className="bg-[#211F28]">Simple</option>
                    <option value="exam" className="bg-[#211F28]">Exam Answer</option>
                    <option value="notes" className="bg-[#211F28]">Revision Notes</option>
                    <option value="summary" className="bg-[#211F28]">Chapter Summary</option>
                  </select>
                  <button
                    type="button"
                    onClick={() => {
                      setMode("chat");
                      setSelectedPdfIds([]);
                    }}
                    className="hover:text-white cursor-pointer"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              {mode === "image_gen" && (
                <div className="flex items-center gap-1.5 rounded-full bg-[#A99AE5]/15 border border-[#A99AE5]/40 px-3 py-1 text-xs text-[#A99AE5]">
                  <ImagePlus className="h-3.5 w-3.5" />
                  <span>
                    Image Generation ({allowance?.remaining ?? 3} left today)
                  </span>
                  <button
                    type="button"
                    onClick={() => setMode("chat")}
                    className="hover:text-white cursor-pointer"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              {editSourceImage && mode === "image_edit" && (
                <div className="flex items-center gap-2 rounded-full bg-[#91B5D2]/15 border border-[#91B5D2]/40 px-3 py-1 text-xs text-[#91B5D2]">
                  <Wand2 className="h-3.5 w-3.5" />
                  <span>Editing image</span>
                  <button
                    type="button"
                    onClick={() => {
                      setEditSourceImage(null);
                      setMode("chat");
                    }}
                    className="hover:text-white cursor-pointer"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              {pendingImage && (
                <div className="flex items-center gap-2 rounded-xl bg-[#211F28] border border-[#312D3D] px-2.5 py-1 text-xs text-[#F5F4FA]">
                  <ImageIcon className="h-3.5 w-3.5 text-[#A99AE5]" />
                  <span className="max-w-[160px] truncate">{pendingImage.filename}</span>
                  <button
                    type="button"
                    onClick={() => {
                      setPendingImage(null);
                      setMode("chat");
                    }}
                    className="text-[#AAA7B5] hover:text-white cursor-pointer"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}
            </div>

            {/* Composer Box */}
            <div className="relative flex items-end gap-2 rounded-2xl bg-[#211F28] border border-[#312D3D] px-3 py-2 focus-within:border-[#A99AE5]/70 transition">
              {/* Attachment Menu */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setAttachMenuOpen((v) => !v)}
                  aria-label="Attach file"
                  className="rounded-xl p-2 text-[#AAA7B5] hover:text-[#F5F4FA] hover:bg-[#282532] cursor-pointer"
                >
                  <Paperclip className="h-4 w-4" />
                </button>

                {attachMenuOpen && (
                  <div className="absolute bottom-12 left-0 z-20 w-48 rounded-xl bg-[#211F28] border border-[#312D3D] p-1.5 shadow-xl space-y-1">
                    <button
                      type="button"
                      onClick={() => {
                        setAttachMenuOpen(false);
                        imageInputRef.current?.click();
                      }}
                      className="w-full flex items-center gap-2 rounded-lg px-3 py-2 text-xs text-[#F5F4FA] hover:bg-[#282532] cursor-pointer"
                    >
                      <ImageIcon className="h-4 w-4 text-[#A99AE5]" />
                      Upload Image
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setAttachMenuOpen(false);
                        pdfInputRef.current?.click();
                      }}
                      className="w-full flex items-center gap-2 rounded-lg px-3 py-2 text-xs text-[#F5F4FA] hover:bg-[#282532] cursor-pointer"
                    >
                      <FileText className="h-4 w-4 text-[#91B5D2]" />
                      Upload PDF
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setAttachMenuOpen(false);
                        cameraInputRef.current?.click();
                      }}
                      className="w-full flex items-center gap-2 rounded-lg px-3 py-2 text-xs text-[#F5F4FA] hover:bg-[#282532] cursor-pointer"
                    >
                      <Camera className="h-4 w-4 text-[#91B5D2]" />
                      Camera Capture
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setAttachMenuOpen(false);
                        setMode("image_gen");
                      }}
                      className="w-full flex items-center gap-2 rounded-lg px-3 py-2 text-xs text-[#F5F4FA] hover:bg-[#282532] cursor-pointer"
                    >
                      <Sparkles className="h-4 w-4 text-[#A99AE5]" />
                      Generate Image
                    </button>
                  </div>
                )}
              </div>

              <textarea
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
                placeholder={
                  mode === "image_gen"
                    ? "Describe the image you want to generate..."
                    : mode === "image_edit"
                    ? "Describe how to edit the image..."
                    : mode === "pdf_rag"
                    ? "Ask a question about your uploaded PDF..."
                    : "Message AI Assistant..."
                }
                className="flex-1 resize-none bg-transparent py-2 text-sm text-[#F5F4FA] placeholder-[#AAA7B5]/60 focus:outline-none max-h-36"
              />

              <button
                type="button"
                onClick={() => setVoiceOpen(true)}
                aria-label="Open voice assistant"
                className="rounded-xl p-2 text-[#91B5D2] hover:bg-[#282532] cursor-pointer"
              >
                <Mic className="h-4 w-4" />
              </button>

              <button
                type="button"
                onClick={() => handleSend()}
                disabled={sending || (!input.trim() && !pendingImage)}
                aria-label="Send message"
                className="rounded-xl bg-[#A99AE5] hover:bg-[#9988DC] disabled:opacity-40 p-2 text-[#151419] transition cursor-pointer"
              >
                {sending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Send className="h-4 w-4" />
                )}
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Hidden File Inputs */}
      <input
        ref={pdfInputRef}
        type="file"
        accept="application/pdf,.pdf"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) handlePdfUpload(f);
          e.target.value = "";
        }}
      />
      <input
        ref={imageInputRef}
        type="file"
        accept="image/png,image/jpeg,image/webp,image/gif"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) handleImageUpload(f);
          e.target.value = "";
        }}
      />
      <input
        ref={cameraInputRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) handleImageUpload(f);
          e.target.value = "";
        }}
      />

      {/* Voice Assistant Modal */}
      <VoiceAssistantModal
        open={voiceOpen}
        onClose={() => setVoiceOpen(false)}
        conversationId={activeConvId}
        voiceOutputEnabled={userSettings.voice_output_enabled}
        onVoiceExchange={(transcript, replyText) => {
          setMessages((prev) => [
            ...prev,
            {
              id: `v-u-${Date.now()}`,
              conversation_id: activeConvId || "voice",
              role: "user",
              content: transcript,
              modality: "voice",
              created_at: new Date().toISOString(),
            },
            {
              id: `v-a-${Date.now()}`,
              conversation_id: activeConvId || "voice",
              role: "assistant",
              content: replyText,
              modality: "voice",
              created_at: new Date().toISOString(),
            },
          ]);
        }}
      />

      {/* Settings Modal */}
      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        user={user}
        settings={userSettings}
        onUserUpdated={onUserUpdated}
        onSettingsUpdated={setUserSettings}
        onLogout={onLogout}
        onDataCleared={() => {
          loadInitialData();
          startNewChat();
        }}
      />
    </div>
  );
}
