"use client";

import React, { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import ChatWorkspace from "@/components/ChatWorkspace";
import WelcomeAuthScreen from "@/components/WelcomeAuthScreen";
import { api, setSessionToken } from "@/lib/api";
import type { User } from "@/lib/types";

export default function HomePage() {
  const [user, setUser] = useState<User | null>(null);
  const [checkingSession, setCheckingSession] = useState(true);

  useEffect(() => {
    const restoreSession = async () => {
      try {
        // Handle OAuth redirect callback token if present, then scrub URL
        const params = new URLSearchParams(window.location.search);
        const oauthToken = params.get("auth_token");
        if (oauthToken) {
          setSessionToken(oauthToken);
          window.history.replaceState({}, document.title, window.location.pathname);
        }

        const me = await api.getMe();
        setUser(me);
      } catch {
        setUser(null);
      } finally {
        setCheckingSession(false);
      }
    };

    restoreSession();
  }, []);

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    setSessionToken(null);
    setUser(null);
  };

  if (checkingSession) {
    return (
      <div className="min-h-screen w-full bg-[#151419] flex flex-col items-center justify-center gap-3 text-[#AAA7B5]">
        <Loader2 className="h-6 w-6 animate-spin text-[#A99AE5]" />
        <span className="text-xs tracking-wide">Restoring session...</span>
      </div>
    );
  }

  if (!user) {
    return <WelcomeAuthScreen onAuthenticated={(u) => setUser(u)} />;
  }

  return (
    <ChatWorkspace
      user={user}
      onUserUpdated={(u) => setUser(u)}
      onLogout={handleLogout}
    />
  );
}
