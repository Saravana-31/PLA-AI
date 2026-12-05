"use client";

import { useEffect, useState } from "react";
import { colors, typography } from "@pla-ai/design-tokens";

export type AvatarSize = "sm" | "md" | "lg" | "xl";

export interface AvatarProps {
  name: string;
  src?: string;
  initials?: string;
  size?: AvatarSize | number;
  className?: string;
}

const presetSizes: Record<AvatarSize, number> = {
  sm: 32,
  md: 40,
  lg: 48,
  xl: 64,
};

function getInitials(name: string) {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  return parts.length > 1
    ? `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
    : (parts[0]?.slice(0, 2) ?? "?").toUpperCase();
}

export function Avatar({ name, src, initials, size = "md", className = "" }: AvatarProps) {
  const [imageFailed, setImageFailed] = useState(false);
  const dimension = typeof size === "number" ? size : presetSizes[size];

  useEffect(() => {
    setImageFailed(false);
  }, [src]);

  const style = {
    width: dimension,
    height: dimension,
    borderRadius: dimension / 2,
    backgroundColor: colors.elevated,
    borderColor: colors.border,
  };

  return (
    <span
      aria-label={name}
      className={`inline-flex shrink-0 items-center justify-center overflow-hidden border ${className}`}
      role="img"
      style={style}
    >
      {src && !imageFailed ? (
        <img
          alt=""
          className="h-full w-full object-cover"
          onError={() => setImageFailed(true)}
          src={src}
        />
      ) : (
        <span
          aria-hidden="true"
          style={{
            color: colors.secondary,
            fontFamily: typography.fontFamily.web,
            fontSize: dimension * 0.32,
            fontWeight: typography.heading3.fontWeight,
          }}
        >
          {initials ?? getInitials(name)}
        </span>
      )}
    </span>
  );
}
