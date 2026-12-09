"use client";

import React from "react";
import {
  FileUp,
  ImagePlus,
  Laptop,
  Mic,
  Sparkles,
  UserCheck,
  Wand2,
} from "lucide-react";

interface RobotOrbitHeroProps {
  size?: "lg" | "md";
}

const ORBIT_ITEMS = [
  { label: "Image generation", Icon: ImagePlus, color: "#A99AE5", angle: 0 },
  { label: "Image editing", Icon: Wand2, color: "#91B5D2", angle: 60 },
  { label: "PDF upload", Icon: FileUp, color: "#A99AE5", angle: 120 },
  { label: "User interaction", Icon: UserCheck, color: "#91B5D2", angle: 180 },
  { label: "Computer assistant", Icon: Laptop, color: "#A99AE5", angle: 240 },
  { label: "Voice assistant", Icon: Mic, color: "#91B5D2", angle: 300 },
];

export default function RobotOrbitHero({ size = "lg" }: RobotOrbitHeroProps) {
  const isLarge = size === "lg";
  // Container & orbit dimensions tuned so icons maintain clear distance from robot across phones & desktops
  const containerClass = isLarge
    ? "w-[250px] h-[250px] sm:w-[320px] sm:h-[320px] [--orbit-r:100px] sm:[--orbit-r:128px]"
    : "w-[210px] h-[210px] sm:w-[250px] sm:h-[250px] [--orbit-r:84px] sm:[--orbit-r:100px]";
  const robotSizeClass = isLarge
    ? "w-[122px] h-[122px] sm:w-[162px] sm:h-[162px]"
    : "w-[100px] h-[100px] sm:w-[126px] sm:h-[126px]";

  return (
    <div
      className={`relative mx-auto flex items-center justify-center select-none ${containerClass}`}
      aria-label="Futuristic AI robot surrounded by six orbiting multimodal capability icons"
    >
      {/* Subtle outer orbital track */}
      <div
        className="absolute inset-4 rounded-full border border-[#A99AE5]/20"
        style={{
          boxShadow:
            "0 0 40px rgba(169, 154, 229, 0.12), inset 0 0 30px rgba(145, 181, 210, 0.08)",
        }}
      />

      {/* Rotating ring of 6 capability icons */}
      <div className="orbit-ring absolute inset-0 flex items-center justify-center pointer-events-none">
        {ORBIT_ITEMS.map(({ label, Icon, color, angle }) => {
          const rad = (angle * Math.PI) / 180;
          const cos = Math.cos(rad).toFixed(4);
          const sin = Math.sin(rad).toFixed(4);

          return (
            <div
              key={label}
              title={label}
              style={{
                transform: `translate(calc(var(--orbit-r) * ${cos}), calc(var(--orbit-r) * ${sin}))`,
              }}
              className="absolute flex items-center justify-center"
            >
              <div
                className="orbit-icon-upright flex h-9 w-9 sm:h-10 sm:w-10 items-center justify-center rounded-full bg-[#211F28] border border-[#312D3D]"
                style={{
                  boxShadow: `0 0 14px ${color}40`,
                }}
              >
                <Icon className="h-4 w-4 sm:h-[18px] sm:w-[18px]" style={{ color }} />
              </div>
            </div>
          );
        })}
      </div>

      {/* Fixed central realistic 3D AI robot */}
      <div
        className={`relative z-10 overflow-hidden rounded-full border border-[#A99AE5]/40 bg-[#151419] ${robotSizeClass}`}
        style={{
          boxShadow:
            "0 0 36px rgba(169, 154, 229, 0.28), 0 0 60px rgba(145, 181, 210, 0.14)",
        }}
      >
        <img
          src="/images/ai-robot.jpg"
          alt="Realistic 3D AI Assistant Robot"
          className="h-full w-full object-cover object-center"
        />
        <div className="pointer-events-none absolute inset-0 rounded-full ring-1 ring-inset ring-white/10" />
      </div>

      {/* Tiny subtle status spark */}
      <div className="sr-only">
        <Sparkles className="h-3 w-3" />
      </div>
    </div>
  );
}
