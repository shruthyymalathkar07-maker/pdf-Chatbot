"use client";

import React, { useState } from "react";
import { ArrowRight, Loader2, Mail } from "lucide-react";
import RobotOrbitHero from "./RobotOrbitHero";
import { api, getApiBase, setSessionToken } from "@/lib/api";
import type { User } from "@/lib/types";

interface WelcomeAuthScreenProps {
  onAuthenticated: (user: User) => void;
}

export default function WelcomeAuthScreen({ onAuthenticated }: WelcomeAuthScreenProps) {
  const [showEmailForm, setShowEmailForm] = useState(false);
  const [isRegister, setIsRegister] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleOAuth = async (provider: "google" | "apple") => {
    setError(null);
    try {
      const status = await api.getAuthProviders();
      if (provider === "google" && !status.google_enabled) {
        setError(
          "Google OAuth is not configured on the backend yet. Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend .env, or continue with Email."
        );
        return;
      }
      if (provider === "apple" && !status.apple_enabled) {
        setError(
          "Apple Sign-In is not configured on the backend yet. Add APPLE_CLIENT_ID and Apple keys in backend .env, or continue with Email."
        );
        return;
      }
      window.location.href = `${getApiBase()}/auth/${provider}/login`;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach authentication server.");
    }
  };

  const handleEmailSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = isRegister
        ? await api.registerEmail(email.trim(), password, fullName.trim())
        : await api.loginEmail(email.trim(), password);
      setSessionToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="min-h-screen w-full bg-[#151419] text-[#F5F4FA] flex flex-col items-center justify-center px-4 py-8">
      <div className="w-full max-w-md flex flex-col items-center text-center gap-6">
        <RobotOrbitHero size="lg" />

        <div className="space-y-2 mt-2">
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-[#F5F4FA]">
            Welcome to Your Deskmate
          </h1>
          <p className="text-sm sm:text-base text-[#AAA7B5] max-w-sm mx-auto leading-relaxed">
            Your Deskmate who helps you understand concepts from your uploads,
            analyse images, and interact with voice.
          </p>
        </div>

        {error && (
          <div className="w-full rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-3 text-xs sm:text-sm text-red-200 text-left">
            {error}
          </div>
        )}

        {!showEmailForm ? (
          <div className="w-full flex flex-col gap-3">
            <button
              type="button"
              onClick={() => handleOAuth("google")}
              className="w-full flex items-center justify-center gap-3 rounded-xl bg-[#211F28] hover:bg-[#2A2733] border border-[#312D3D] px-4 py-3 text-sm font-medium text-[#F5F4FA] transition cursor-pointer"
            >
              <svg className="h-4 w-4" viewBox="0 0 24 24" aria-hidden="true">
                <path
                  fill="#EA4335"
                  d="M12 10.2v3.9h5.5c-.2 1.3-1.5 3.9-5.5 3.9-3.3 0-6-2.7-6-6s2.7-6 6-6c1.9 0 3.1.8 3.8 1.5l2.6-2.5C16.7 3.4 14.6 2.5 12 2.5 6.8 2.5 2.5 6.8 2.5 12s4.3 9.5 9.5 9.5c5.5 0 9.1-3.9 9.1-9.3 0-.6-.1-1.1-.2-1.6H12z"
                />
              </svg>
              Continue with Google
            </button>

            <button
              type="button"
              onClick={() => handleOAuth("apple")}
              className="w-full flex items-center justify-center gap-3 rounded-xl bg-[#211F28] hover:bg-[#2A2733] border border-[#312D3D] px-4 py-3 text-sm font-medium text-[#F5F4FA] transition cursor-pointer"
            >
              <svg className="h-4 w-4 fill-current" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M16.365 1.43c0 1.14-.493 2.27-1.177 3.08-.744.9-1.99 1.57-2.987 1.57-.12 0-.23-.02-.3-.03-.01-.06-.04-.22-.04-.39 0-1.15.572-2.27 1.206-2.98.804-.94 2.142-1.64 3.248-1.68.03.13.05.28.05.43zm4.565 15.71c-.03.07-.463 1.58-1.518 3.12-.945 1.34-1.94 2.71-3.43 2.71-1.517 0-1.9-.88-3.63-.88-1.698 0-2.302.91-3.67.91-1.377 0-2.332-1.26-3.428-2.8-1.287-1.82-2.323-4.63-2.323-7.28 0-4.28 2.797-6.55 5.552-6.55 1.448 0 2.675.95 3.6.95.865 0 2.222-1.01 3.902-1.01.613 0 2.886.06 4.374 2.19-.13.09-2.383 1.37-2.383 4.19 0 3.26 2.854 4.42 2.955 4.45z" />
              </svg>
              Continue with Apple
            </button>

            <button
              type="button"
              onClick={() => setShowEmailForm(true)}
              className="w-full flex items-center justify-center gap-3 rounded-xl bg-[#A99AE5] hover:bg-[#9988DC] px-4 py-3 text-sm font-semibold text-[#151419] transition cursor-pointer"
            >
              <Mail className="h-4 w-4" />
              Continue with Email
            </button>
          </div>
        ) : (
          <form
            onSubmit={handleEmailSubmit}
            className="w-full rounded-2xl bg-[#211F28] border border-[#312D3D] p-5 text-left space-y-4"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-[#F5F4FA]">
                {isRegister ? "Create an account" : "Sign in with Email"}
              </h2>
              <button
                type="button"
                onClick={() => {
                  setShowEmailForm(false);
                  setError(null);
                }}
                className="text-xs text-[#AAA7B5] hover:text-[#F5F4FA] cursor-pointer"
              >
                Back
              </button>
            </div>

            {isRegister && (
              <div>
                <label className="block text-xs text-[#AAA7B5] mb-1.5">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Mercer"
                  className="w-full rounded-xl bg-[#151419] border border-[#312D3D] px-3.5 py-2.5 text-sm text-[#F5F4FA] placeholder-[#AAA7B5]/50 focus:outline-none focus:border-[#A99AE5]"
                />
              </div>
            )}

            <div>
              <label className="block text-xs text-[#AAA7B5] mb-1.5">Email Address</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-xl bg-[#151419] border border-[#312D3D] px-3.5 py-2.5 text-sm text-[#F5F4FA] placeholder-[#AAA7B5]/50 focus:outline-none focus:border-[#A99AE5]"
              />
            </div>

            <div>
              <label className="block text-xs text-[#AAA7B5] mb-1.5">Password</label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 8 characters"
                className="w-full rounded-xl bg-[#151419] border border-[#312D3D] px-3.5 py-2.5 text-sm text-[#F5F4FA] placeholder-[#AAA7B5]/50 focus:outline-none focus:border-[#A99AE5]"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full flex items-center justify-center gap-2 rounded-xl bg-[#A99AE5] hover:bg-[#9988DC] disabled:opacity-60 px-4 py-2.5 text-sm font-semibold text-[#151419] transition cursor-pointer"
            >
              {loading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <>
                  {isRegister ? "Create Account" : "Sign In"}
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>

            <div className="text-center text-xs text-[#AAA7B5]">
              {isRegister ? "Already have an account?" : "New to AI Assistant?"}{" "}
              <button
                type="button"
                onClick={() => {
                  setIsRegister(!isRegister);
                  setError(null);
                }}
                className="text-[#91B5D2] hover:underline font-medium cursor-pointer"
              >
                {isRegister ? "Sign in" : "Create one"}
              </button>
            </div>
          </form>
        )}
      </div>
    </main>
  );
}
