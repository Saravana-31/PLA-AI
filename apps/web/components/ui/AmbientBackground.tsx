"use client";

import { useEffect, useState } from "react";
import { colors } from "@pla-ai/design-tokens";

interface AmbientBackgroundProps {
  intensity?: "subtle" | "hero";
}

export function AmbientBackground({ intensity = "subtle" }: AmbientBackgroundProps) {
  const [pointer, setPointer] = useState({ x: 50, y: 28 });
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const onChange = () => setReducedMotion(mq.matches);
    mq.addEventListener("change", onChange);
    if (mq.matches) {
      return () => mq.removeEventListener("change", onChange);
    }

    let raf = 0;
    const handlePointerMove = (event: PointerEvent) => {
      if (raf) return;
      raf = window.requestAnimationFrame(() => {
        raf = 0;
        const x = Math.round((event.clientX / Math.max(1, window.innerWidth)) * 100);
        const y = Math.round((event.clientY / Math.max(1, window.innerHeight)) * 100);
        setPointer({ x, y });
      });
    };

    window.addEventListener("pointermove", handlePointerMove, { passive: true });
    return () => {
      mq.removeEventListener("change", onChange);
      window.removeEventListener("pointermove", handlePointerMove);
      if (raf) window.cancelAnimationFrame(raf);
    };
  }, []);

  const orbOpacity = intensity === "hero" ? 0.28 : 0.16;

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 overflow-hidden"
      style={{ zIndex: 0 }}
    >
      {/* Subtle architectural grid */}
      <div
        className="absolute inset-0"
        style={{
          backgroundImage:
            "linear-gradient(to right, rgba(255,255,255,0.03) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.03) 1px, transparent 1px)",
          backgroundSize: "64px 64px",
          maskImage: "radial-gradient(ellipse 80% 65% at 50% 25%, #000 40%, transparent 100%)",
        }}
      />

      {/* Ambient electric violet orb */}
      <div
        className="pla-ambient-orb-1 absolute -top-36 left-[12%] h-[420px] w-[420px] rounded-full blur-[110px]"
        style={{
          background: `radial-gradient(circle, ${colors.primaryBright} 0%, ${colors.primary} 45%, transparent 75%)`,
          opacity: orbOpacity,
        }}
      />

      {/* Ambient indigo / cyan orb */}
      <div
        className="pla-ambient-orb-2 absolute bottom-[-140px] right-[8%] h-[460px] w-[460px] rounded-full blur-[120px]"
        style={{
          background: `radial-gradient(circle, ${colors.accent} 0%, ${colors.secondary} 40%, transparent 75%)`,
          opacity: orbOpacity * 0.75,
        }}
      />

      {/* Cursor-responsive spotlight */}
      {!reducedMotion && (
        <div
          className="absolute inset-0 transition-opacity duration-300"
          style={{
            background: `radial-gradient(520px circle at ${pointer.x}% ${pointer.y}%, rgba(139, 92, 246, ${
              intensity === "hero" ? 0.16 : 0.1
            }), transparent 70%)`,
          }}
        />
      )}
    </div>
  );
}
