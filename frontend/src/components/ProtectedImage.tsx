"use client";

import React, { useEffect, useState } from "react";
import { getProtectedFileUrl, getSessionToken } from "@/lib/api";

interface ProtectedImageProps {
  src: string;
  alt: string;
  className?: string;
}

export default function ProtectedImage({ src, alt, className }: ProtectedImageProps) {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;

    const load = async () => {
      setFailed(false);
      try {
        const token = getSessionToken();
        const headers: Record<string, string> = {};
        if (token) headers["Authorization"] = `Bearer ${token}`;

        const resp = await fetch(getProtectedFileUrl(src), {
          headers,
          credentials: "include",
        });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const blob = await resp.blob();
        objectUrl = URL.createObjectURL(blob);
        if (active) setBlobUrl(objectUrl);
      } catch {
        if (active) setFailed(true);
      }
    };

    load();
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [src]);

  if (failed) {
    return (
      <div className="rounded-xl border border-[#312D3D] bg-[#151419] px-3 py-4 text-xs text-[#AAA7B5]">
        Image could not be loaded.
      </div>
    );
  }

  if (!blobUrl) {
    return (
      <div className="h-44 w-56 animate-pulse rounded-xl border border-[#312D3D] bg-[#211F28]" />
    );
  }

  return <img src={blobUrl} alt={alt} className={className} />;
}
