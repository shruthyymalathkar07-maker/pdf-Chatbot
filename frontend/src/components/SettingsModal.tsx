"use client";

import React, { useEffect, useState } from "react";
import {
  BarChart3,
  Check,
  LogOut,
  Shield,
  Sliders,
  Trash2,
  User as UserIcon,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import type { ImageUsageAllowance, User, UserSettings } from "@/lib/types";

interface SettingsModalProps {
  open: boolean;
  onClose: () => void;
  user: User;
  settings: UserSettings;
  onUserUpdated: (user: User) => void;
  onSettingsUpdated: (settings: UserSettings) => void;
  onLogout: () => void;
  onDataCleared: () => void;
}

type TabKey = "account" | "preferences" | "usage" | "privacy";

export default function SettingsModal({
  open,
  onClose,
  user,
  settings,
  onUserUpdated,
  onSettingsUpdated,
  onLogout,
  onDataCleared,
}: SettingsModalProps) {
  const [tab, setTab] = useState<TabKey>("account");
  const [fullName, setFullName] = useState(user.full_name);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [usage, setUsage] = useState<{
    image_generation: ImageUsageAllowance;
    documents_count: number;
    rag_queries_count: number;
  } | null>(null);
  const [confirmClearChats, setConfirmClearChats] = useState(false);
  const [confirmClearDocs, setConfirmClearDocs] = useState(false);

  useEffect(() => {
    setFullName(user.full_name);
  }, [user.full_name]);

  useEffect(() => {
    if (open && tab === "usage") {
      api.getUsageSummary().then(setUsage).catch(() => {});
    }
  }, [open, tab]);

  if (!open) return null;

  const handleSaveName = async () => {
    if (!fullName.trim()) return;
    setSaving(true);
    try {
      const updated = await api.updateProfile(fullName.trim());
      onUserUpdated(updated);
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 2000);
    } finally {
      setSaving(false);
    }
  };

  const handleToggleSetting = async (patch: Partial<UserSettings>) => {
    const updated = await api.updateSettings(patch);
    onSettingsUpdated(updated);
  };

  const tabs: { key: TabKey; label: string; Icon: any }[] = [
    { key: "account", label: "Account", Icon: UserIcon },
    { key: "preferences", label: "Preferences", Icon: Sliders },
    { key: "usage", label: "Usage", Icon: BarChart3 },
    { key: "privacy", label: "Privacy & Data", Icon: Shield },
  ];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Settings"
    >
      <div className="w-full max-w-2xl max-h-[90dvh] flex flex-col rounded-2xl bg-[#211F28] border border-[#312D3D] overflow-hidden shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#312D3D]">
          <h2 className="text-base font-semibold text-[#F5F4FA]">Settings</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="rounded-lg p-1.5 text-[#AAA7B5] hover:text-[#F5F4FA] hover:bg-[#282532] cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex flex-col sm:flex-row min-h-[380px]">
          {/* Left Tabs */}
          <nav className="flex sm:flex-col gap-1 p-3 border-b sm:border-b-0 sm:border-r border-[#312D3D] sm:w-48 overflow-x-auto">
            {tabs.map(({ key, label, Icon }) => {
              const active = tab === key;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setTab(key)}
                  className={`flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm whitespace-nowrap transition cursor-pointer ${
                    active
                      ? "bg-[#A99AE5]/15 text-[#A99AE5] font-medium"
                      : "text-[#AAA7B5] hover:bg-[#282532] hover:text-[#F5F4FA]"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  {label}
                </button>
              );
            })}
          </nav>

          {/* Content */}
          <div className="flex-1 p-5 space-y-5 overflow-y-auto max-h-[70vh]">
            {tab === "account" && (
              <div className="space-y-4">
                <div>
                  <label className="block text-xs text-[#AAA7B5] mb-1.5">Display Name</label>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      className="flex-1 rounded-xl bg-[#151419] border border-[#312D3D] px-3 py-2 text-sm text-[#F5F4FA] focus:outline-none focus:border-[#A99AE5]"
                    />
                    <button
                      type="button"
                      onClick={handleSaveName}
                      disabled={saving}
                      className="rounded-xl bg-[#A99AE5] hover:bg-[#9988DC] px-3.5 py-2 text-xs font-semibold text-[#151419] cursor-pointer flex items-center gap-1"
                    >
                      {savedNotice ? <Check className="h-3.5 w-3.5" /> : "Save"}
                    </button>
                  </div>
                </div>

                <div>
                  <div className="text-xs text-[#AAA7B5] mb-1">Connected Email</div>
                  <div className="rounded-xl bg-[#151419] border border-[#312D3D] px-3 py-2 text-sm text-[#F5F4FA]">
                    {user.email}
                  </div>
                </div>

                <div>
                  <div className="text-xs text-[#AAA7B5] mb-1.5">Authentication Providers</div>
                  <div className="flex flex-wrap gap-2">
                    {(user.providers.length ? user.providers : ["email"]).map((p) => (
                      <span
                        key={p}
                        className="rounded-full bg-[#91B5D2]/15 border border-[#91B5D2]/30 px-3 py-1 text-xs capitalize text-[#91B5D2]"
                      >
                        {p}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="pt-3 border-t border-[#312D3D] flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={onLogout}
                    className="flex items-center gap-2 rounded-xl bg-[#151419] border border-[#312D3D] hover:border-red-400/50 px-3.5 py-2 text-xs font-medium text-[#F5F4FA] cursor-pointer"
                  >
                    <LogOut className="h-3.5 w-3.5 text-red-400" />
                    Switch Account / Logout
                  </button>
                </div>
              </div>
            )}

            {tab === "preferences" && (
              <div className="space-y-4">
                <div className="flex items-center justify-between rounded-xl bg-[#151419] border border-[#312D3D] p-3.5">
                  <div>
                    <div className="text-sm font-medium text-[#F5F4FA]">Voice Output (TTS)</div>
                    <div className="text-xs text-[#AAA7B5]">
                      Read assistant replies aloud in Voice Assistant mode
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={settings.voice_output_enabled}
                    onChange={(e) =>
                      handleToggleSetting({ voice_output_enabled: e.target.checked })
                    }
                    className="h-4 w-4 accent-[#A99AE5] cursor-pointer"
                  />
                </div>

                <div className="flex items-center justify-between rounded-xl bg-[#151419] border border-[#312D3D] p-3.5">
                  <div>
                    <div className="text-sm font-medium text-[#F5F4FA]">Notifications</div>
                    <div className="text-xs text-[#AAA7B5]">
                      Show status alerts for document indexing and image quotas
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={settings.notifications_enabled}
                    onChange={(e) =>
                      handleToggleSetting({ notifications_enabled: e.target.checked })
                    }
                    className="h-4 w-4 accent-[#A99AE5] cursor-pointer"
                  />
                </div>

                <div>
                  <label className="block text-xs text-[#AAA7B5] mb-1.5">Language</label>
                  <select
                    value={settings.language}
                    onChange={(e) => handleToggleSetting({ language: e.target.value })}
                    className="w-full rounded-xl bg-[#151419] border border-[#312D3D] px-3 py-2 text-sm text-[#F5F4FA] focus:outline-none focus:border-[#A99AE5]"
                  >
                    <option value="en">English (US)</option>
                    <option value="en-GB">English (UK)</option>
                    <option value="es">Spanish</option>
                    <option value="fr">French</option>
                    <option value="de">German</option>
                    <option value="hi">Hindi</option>
                  </select>
                </div>
              </div>
            )}

            {tab === "usage" && (
              <div className="space-y-4">
                <div className="rounded-xl bg-[#151419] border border-[#312D3D] p-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium text-[#F5F4FA]">
                      Image Generation Allowance (24h Rolling)
                    </span>
                    <span className="text-xs font-semibold text-[#A99AE5]">
                      {usage
                        ? `${usage.image_generation.remaining} / ${usage.image_generation.limit} left`
                        : "Loading..."}
                    </span>
                  </div>
                  {usage && (
                    <>
                      <div className="h-2 w-full rounded-full bg-[#211F28] overflow-hidden">
                        <div
                          className="h-full rounded-full bg-[#A99AE5] transition-all"
                          style={{
                            width: `${Math.min(
                              100,
                              (usage.image_generation.used / usage.image_generation.limit) * 100
                            )}%`,
                          }}
                        />
                      </div>
                      <p className="text-xs text-[#AAA7B5]">
                        {usage.image_generation.allowed
                          ? "Failed generations do not count toward your 3-per-24-hour free-tier limit."
                          : `Limit reached. Next generation available at ${
                              usage.image_generation.next_reset_at
                                ? new Date(usage.image_generation.next_reset_at).toLocaleString()
                                : "next window"
                            }.`}
                      </p>
                    </>
                  )}
                </div>

                {usage && (
                  <div className="grid grid-cols-2 gap-3">
                    <div className="rounded-xl bg-[#151419] border border-[#312D3D] p-3.5">
                      <div className="text-xs text-[#AAA7B5]">Uploaded PDFs</div>
                      <div className="text-xl font-semibold text-[#91B5D2] mt-1">
                        {usage.documents_count}
                      </div>
                    </div>
                    <div className="rounded-xl bg-[#151419] border border-[#312D3D] p-3.5">
                      <div className="text-xs text-[#AAA7B5]">PDF RAG Queries</div>
                      <div className="text-xl font-semibold text-[#A99AE5] mt-1">
                        {usage.rag_queries_count}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}

            {tab === "privacy" && (
              <div className="space-y-4">
                <div className="rounded-xl bg-[#151419] border border-[#312D3D] p-4 flex items-center justify-between gap-4">
                  <div>
                    <div className="text-sm font-medium text-[#F5F4FA]">
                      Clear Conversation History
                    </div>
                    <div className="text-xs text-[#AAA7B5]">
                      Permanently delete all your synced conversations and messages
                    </div>
                  </div>
                  {!confirmClearChats ? (
                    <button
                      type="button"
                      onClick={() => setConfirmClearChats(true)}
                      className="rounded-xl border border-red-500/40 px-3 py-1.5 text-xs text-red-300 hover:bg-red-500/10 cursor-pointer shrink-0"
                    >
                      Clear All
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={async () => {
                        await api.clearAllConversations();
                        setConfirmClearChats(false);
                        onDataCleared();
                      }}
                      className="rounded-xl bg-red-500 px-3 py-1.5 text-xs font-semibold text-white cursor-pointer shrink-0 flex items-center gap-1"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Confirm
                    </button>
                  )}
                </div>

                <div className="rounded-xl bg-[#151419] border border-[#312D3D] p-4 flex items-center justify-between gap-4">
                  <div>
                    <div className="text-sm font-medium text-[#F5F4FA]">
                      Delete Uploaded PDFs
                    </div>
                    <div className="text-xs text-[#AAA7B5]">
                      Remove all PDF documents, chunks, and vector embeddings
                    </div>
                  </div>
                  {!confirmClearDocs ? (
                    <button
                      type="button"
                      onClick={() => setConfirmClearDocs(true)}
                      className="rounded-xl border border-red-500/40 px-3 py-1.5 text-xs text-red-300 hover:bg-red-500/10 cursor-pointer shrink-0"
                    >
                      Delete All
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={async () => {
                        await api.clearAllDocuments();
                        setConfirmClearDocs(false);
                        onDataCleared();
                      }}
                      className="rounded-xl bg-red-500 px-3 py-1.5 text-xs font-semibold text-white cursor-pointer shrink-0 flex items-center gap-1"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Confirm
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
