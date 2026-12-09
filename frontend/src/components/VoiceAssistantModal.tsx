"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft, Mic, MicOff, RotateCcw, Volume2, X } from "lucide-react";
import { api } from "@/lib/api";

interface VoiceAssistantModalProps {
  open: boolean;
  onClose: () => void;
  conversationId: string | null;
  voiceOutputEnabled: boolean;
  onVoiceExchange?: (transcript: string, reply: string) => void;
}

type VoicePhase = "listening" | "processing" | "speaking" | "idle" | "error";

export default function VoiceAssistantModal({
  open,
  onClose,
  conversationId,
  voiceOutputEnabled,
  onVoiceExchange,
}: VoiceAssistantModalProps) {
  const [phase, setPhase] = useState<VoicePhase>("idle");
  const [audioLevel, setAudioLevel] = useState<number>(0);
  const [transcript, setTranscript] = useState<string>("");
  const [reply, setReply] = useState<string>("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [micMuted, setMicMuted] = useState<boolean>(false);

  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const recognitionRef = useRef<any>(null);

  const stopAudioPipeline = useCallback(() => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // ignore
      }
      recognitionRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setAudioLevel(0);
  }, []);

  const handleVoiceSubmit = useCallback(
    async (spokenText: string) => {
      const cleaned = spokenText.trim();
      if (!cleaned) return;
      setPhase("processing");
      try {
        const res = await api.voiceTurn(cleaned, conversationId);
        setReply(res.response_text);
        onVoiceExchange?.(cleaned, res.response_text);

        if (voiceOutputEnabled && typeof window !== "undefined" && "speechSynthesis" in window) {
          setPhase("speaking");
          const utter = new SpeechSynthesisUtterance(res.response_text);
          utter.onend = () => setPhase("idle");
          utter.onerror = () => setPhase("idle");
          window.speechSynthesis.speak(utter);
        } else {
          setPhase("idle");
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Voice request failed.");
        setPhase("error");
      }
    },
    [conversationId, onVoiceExchange, voiceOutputEnabled]
  );

  const startListening = useCallback(async () => {
    setErrorMsg(null);
    setTranscript("");
    setReply("");
    setMicMuted(false);

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      const ctx = new AudioCtx();
      audioCtxRef.current = ctx;

      const analyser = ctx.createAnalyser();
      analyser.fftSize = 128;
      const source = ctx.createMediaStreamSource(stream);
      source.connect(analyser);

      const dataArray = new Uint8Array(analyser.frequencyBinCount);
      const updateAmplitude = () => {
        analyser.getByteFrequencyData(dataArray);
        let sum = 0;
        for (let i = 0; i < dataArray.length; i++) sum += dataArray[i];
        const avg = sum / dataArray.length;
        // Normalize 0..1
        setAudioLevel(Math.min(1, avg / 90));
        rafRef.current = requestAnimationFrame(updateAmplitude);
      };
      rafRef.current = requestAnimationFrame(updateAmplitude);
      setPhase("listening");

      const SpeechRecognition =
        (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      if (SpeechRecognition) {
        const rec = new SpeechRecognition();
        rec.continuous = false;
        rec.interimResults = true;
        rec.lang = "en-US";
        let finalText = "";
        let latestTranscript = "";

        rec.onresult = (event: any) => {
          let interim = "";
          for (let i = event.resultIndex; i < event.results.length; i++) {
            const txt = event.results[i][0].transcript;
            if (event.results[i].isFinal) finalText += txt + " ";
            else interim += txt;
          }
          latestTranscript = (finalText + interim).trim();
          setTranscript(latestTranscript);
        };

        rec.onend = () => {
          const textToSend = (finalText || latestTranscript).trim();
          if (textToSend) {
            handleVoiceSubmit(textToSend);
          } else {
            setPhase("idle");
          }
        };

        rec.onerror = (e: any) => {
          if (e.error !== "aborted") {
            setErrorMsg(`Speech recognition error: ${e.error}`);
            setPhase("error");
          }
        };

        recognitionRef.current = rec;
        rec.start();
      } else {
        setErrorMsg(
          "Live browser SpeechRecognition is not supported in this browser. Your microphone audio levels are active; please use Chrome/Edge or configure backend Whisper STT."
        );
      }
    } catch {
      setErrorMsg("Microphone permission denied or unavailable.");
      setPhase("error");
    }
  }, [handleVoiceSubmit]);

  useEffect(() => {
    if (open) {
      startListening();
    } else {
      stopAudioPipeline();
    }
    return () => {
      stopAudioPipeline();
    };
  }, [open, startListening, stopAudioPipeline]);

  if (!open) return null;

  const orbScale = 1 + audioLevel * 0.38;
  const glowSpread = 28 + Math.round(audioLevel * 56);

  return (
    <div
      className="fixed inset-0 z-50 flex h-[100dvh] flex-col justify-between bg-[#151419] text-[#F5F4FA] p-4 sm:p-6 pb-[max(1rem,env(safe-area-inset-bottom))]"
      role="dialog"
      aria-modal="true"
      aria-label="Voice Assistant"
    >
      {/* Top Bar */}
      <div className="flex items-center justify-between max-w-3xl w-full mx-auto">
        <button
          type="button"
          onClick={() => {
            stopAudioPipeline();
            onClose();
          }}
          className="flex items-center gap-2 rounded-xl bg-[#211F28] border border-[#312D3D] px-3.5 py-2 text-sm text-[#F5F4FA] hover:bg-[#2A2733] cursor-pointer"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Chat
        </button>

        <span className="text-xs uppercase tracking-widest text-[#AAA7B5]">
          {phase === "listening" && "Listening..."}
          {phase === "processing" && "Thinking..."}
          {phase === "speaking" && "Speaking..."}
          {phase === "idle" && "Ready"}
          {phase === "error" && "Attention"}
        </span>

        <button
          type="button"
          onClick={() => {
            stopAudioPipeline();
            onClose();
          }}
          aria-label="Close voice assistant"
          className="rounded-xl bg-[#211F28] border border-[#312D3D] p-2 text-[#AAA7B5] hover:text-[#F5F4FA] cursor-pointer"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Central Audio-Reactive Orb */}
      <div className="flex flex-col items-center justify-center gap-6 my-auto px-4 text-center">
        <div className="relative flex items-center justify-center w-56 h-56 sm:w-64 sm:h-64">
          {/* Outer reactive aura */}
          <div
            className="absolute rounded-full transition-transform duration-75"
            style={{
              width: "180px",
              height: "180px",
              transform: `scale(${1 + audioLevel * 0.55})`,
              background:
                "radial-gradient(circle, rgba(169,154,229,0.28) 0%, rgba(145,181,210,0.14) 55%, transparent 75%)",
            }}
          />
          {/* Core glowing orb */}
          <div
            className="relative rounded-full transition-transform duration-75 flex items-center justify-center"
            style={{
              width: "128px",
              height: "128px",
              transform: `scale(${orbScale})`,
              background:
                "radial-gradient(circle at 32% 32%, #F5F4FA 0%, #A99AE5 45%, #91B5D2 85%, #211F28 100%)",
              boxShadow: `0 0 ${glowSpread}px rgba(169, 154, 229, 0.55), 0 0 ${
                glowSpread * 1.4
              }px rgba(145, 181, 210, 0.35)`,
            }}
          >
            {phase === "speaking" && <Volume2 className="h-7 w-7 text-[#151419]" />}
          </div>
        </div>

        <div className="max-w-lg space-y-3">
          {transcript && (
            <p className="text-base sm:text-lg font-medium text-[#F5F4FA]">
              “{transcript}”
            </p>
          )}
          {reply && (
            <p className="text-sm sm:text-base text-[#AAA7B5] leading-relaxed">
              {reply}
            </p>
          )}
          {errorMsg && (
            <p className="text-xs sm:text-sm text-red-300 bg-red-500/10 border border-red-500/30 rounded-xl px-4 py-2.5">
              {errorMsg}
            </p>
          )}
          {!transcript && !reply && !errorMsg && (
            <p className="text-sm text-[#AAA7B5]">
              Speak naturally. The orb reacts in real time to your voice.
            </p>
          )}
        </div>
      </div>

      {/* Bottom Controls */}
      <div className="flex items-center justify-center gap-4 pb-4">
        <button
          type="button"
          onClick={() => {
            stopAudioPipeline();
            startListening();
          }}
          aria-label="Retry listening"
          className="flex items-center gap-2 rounded-full bg-[#211F28] border border-[#312D3D] px-4 py-3 text-sm text-[#F5F4FA] hover:bg-[#2A2733] cursor-pointer"
        >
          <RotateCcw className="h-4 w-4" />
          Retry
        </button>

        <button
          type="button"
          onClick={() => {
            if (micMuted) {
              startListening();
            } else {
              setMicMuted(true);
              stopAudioPipeline();
              setPhase("idle");
            }
          }}
          aria-label={micMuted ? "Unmute microphone" : "Mute microphone"}
          className="flex h-14 w-14 items-center justify-center rounded-full bg-[#A99AE5] hover:bg-[#9988DC] text-[#151419] shadow-lg cursor-pointer"
        >
          {micMuted ? <MicOff className="h-6 w-6" /> : <Mic className="h-6 w-6" />}
        </button>

        <button
          type="button"
          onClick={() => {
            stopAudioPipeline();
            onClose();
          }}
          className="flex items-center gap-2 rounded-full bg-[#211F28] border border-[#312D3D] px-4 py-3 text-sm text-[#AAA7B5] hover:text-[#F5F4FA] cursor-pointer"
        >
          Cancel
        </button>
      </div>
    </div>
  );
}
