"use client";

import type { SVGProps } from "react";
import { colors } from "@pla-ai/design-tokens";

interface ModuleIconProps extends SVGProps<SVGSVGElement> {
  size?: number;
  active?: boolean;
}

export function PlaBrandMark({ size = 24, ...props }: ModuleIconProps) {
  return (
    <svg fill="none" height={size} viewBox="0 0 32 32" width={size} {...props}>
      <defs>
        <linearGradient id="plaBrandGrad" x1="0" x2="32" y1="0" y2="32" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor={colors.primaryBright} />
          <stop offset="100%" stopColor={colors.accent} />
        </linearGradient>
      </defs>
      <rect fill="url(#plaBrandGrad)" fillOpacity="0.18" height="28" rx="9" stroke="url(#plaBrandGrad)" strokeWidth="1.5" width="28" x="2" y="2" />
      <path d="M16 7L23 14L16 25L9 14L16 7Z" fill="url(#plaBrandGrad)" fillOpacity="0.35" stroke="url(#plaBrandGrad)" strokeLinejoin="round" strokeWidth="1.6" />
      <circle cx="16" cy="14" fill={colors.text} r="2.2" />
    </svg>
  );
}

export function WorkspaceIcon({ size = 20, active = false, ...props }: ModuleIconProps) {
  const stroke = active ? colors.primaryBright : "currentColor";
  return (
    <svg fill="none" height={size} viewBox="0 0 24 24" width={size} {...props}>
      <rect fill={stroke} fillOpacity={active ? "0.24" : "0.1"} height="8" rx="2.5" stroke={stroke} strokeWidth="1.6" width="8" x="3" y="3" />
      <rect fill={colors.accent} fillOpacity={active ? "0.28" : "0.12"} height="8" rx="2.5" stroke={stroke} strokeWidth="1.6" width="8" x="13" y="3" />
      <rect fill={stroke} fillOpacity={active ? "0.2" : "0.08"} height="8" rx="2.5" stroke={stroke} strokeWidth="1.6" width="18" x="3" y="13" />
    </svg>
  );
}

export function AssistantIcon({ size = 20, active = false, ...props }: ModuleIconProps) {
  const stroke = active ? colors.primaryBright : "currentColor";
  return (
    <svg fill="none" height={size} viewBox="0 0 24 24" width={size} {...props}>
      <circle cx="12" cy="12" fill={stroke} fillOpacity={active ? "0.2" : "0.08"} r="9" stroke={stroke} strokeWidth="1.6" />
      <path d="M12 6.5L13.7 10.3L17.5 12L13.7 13.7L12 17.5L10.3 13.7L6.5 12L10.3 10.3L12 6.5Z" fill={colors.accent} fillOpacity="0.4" stroke={stroke} strokeLinejoin="round" strokeWidth="1.4" />
    </svg>
  );
}

export function DocumentsIcon({ size = 20, active = false, ...props }: ModuleIconProps) {
  const stroke = active ? colors.primaryBright : "currentColor";
  return (
    <svg fill="none" height={size} viewBox="0 0 24 24" width={size} {...props}>
      <path d="M7 3H14.5L19 7.5V19.5C19 20.3 18.3 21 17.5 21H7C6.2 21 5.5 20.3 5.5 19.5V4.5C5.5 3.7 6.2 3 7 3Z" fill={stroke} fillOpacity={active ? "0.22" : "0.08"} stroke={stroke} strokeLinejoin="round" strokeWidth="1.6" />
      <path d="M14 3V8H19" stroke={colors.accent} strokeLinejoin="round" strokeWidth="1.5" />
      <path d="M9 12.5H15.5M9 16H13.5" stroke={stroke} strokeLinecap="round" strokeWidth="1.5" />
    </svg>
  );
}

export function MemoryIcon({ size = 20, active = false, ...props }: ModuleIconProps) {
  const stroke = active ? colors.primaryBright : "currentColor";
  return (
    <svg fill="none" height={size} viewBox="0 0 24 24" width={size} {...props}>
      <circle cx="12" cy="5.5" fill={colors.accent} fillOpacity="0.35" r="2.5" stroke={stroke} strokeWidth="1.5" />
      <circle cx="6" cy="17.5" fill={stroke} fillOpacity="0.22" r="2.5" stroke={stroke} strokeWidth="1.5" />
      <circle cx="18" cy="17.5" fill={stroke} fillOpacity="0.22" r="2.5" stroke={stroke} strokeWidth="1.5" />
      <path d="M10.7 7.7L7.3 15.3M13.3 7.7L16.7 15.3M8.5 17.5H15.5" stroke={stroke} strokeLinecap="round" strokeWidth="1.5" />
    </svg>
  );
}

export function FinanceIcon({ size = 20, active = false, ...props }: ModuleIconProps) {
  const stroke = active ? colors.primaryBright : "currentColor";
  return (
    <svg fill="none" height={size} viewBox="0 0 24 24" width={size} {...props}>
      <rect fill={stroke} fillOpacity={active ? "0.22" : "0.08"} height="14" rx="3" stroke={stroke} strokeWidth="1.6" width="18" x="3" y="5" />
      <path d="M3 10H21" stroke={stroke} strokeWidth="1.5" />
      <circle cx="16.5" cy="14.5" fill={colors.accent} fillOpacity="0.55" r="1.8" stroke={stroke} strokeWidth="1.2" />
    </svg>
  );
}

export function ProductivityIcon({ size = 20, active = false, ...props }: ModuleIconProps) {
  const stroke = active ? colors.primaryBright : "currentColor";
  return (
    <svg fill="none" height={size} viewBox="0 0 24 24" width={size} {...props}>
      <rect fill={stroke} fillOpacity={active ? "0.2" : "0.08"} height="18" rx="4" stroke={stroke} strokeWidth="1.6" width="18" x="3" y="3" />
      <path d="M8 12L10.8 14.8L16.2 9.2" stroke={colors.accent} strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8" />
    </svg>
  );
}
