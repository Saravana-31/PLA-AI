"use client";

import { useId, useState } from "react";
import type { ChangeEvent, CSSProperties, TextareaHTMLAttributes } from "react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";

export interface TextareaProps extends Omit<
  TextareaHTMLAttributes<HTMLTextAreaElement>,
  "value" | "onChange" | "disabled"
> {
  label: string;
  value: string;
  onChange: (event: ChangeEvent<HTMLTextAreaElement>) => void;
  helperText?: string;
  error?: string;
  disabled?: boolean;
}

export function Textarea({
  label,
  value,
  onChange,
  rows = 4,
  helperText,
  error,
  disabled = false,
  id,
  className = "",
  style,
  onFocus,
  onBlur,
  "aria-describedby": describedBy,
  ...textareaProps
}: TextareaProps) {
  const generatedId = useId();
  const textareaId = id ?? generatedId;
  const [focused, setFocused] = useState(false);
  const descriptionId = `${textareaId}-description`;
  const mergedDescribedBy =
    [describedBy, error || helperText ? descriptionId : undefined].filter(Boolean).join(" ") ||
    undefined;

  return (
    <div className="flex flex-col" style={{ gap: spacing.xs }}>
      <label
        className="block"
        htmlFor={textareaId}
        style={{
          color: colors.text,
          fontFamily: typography.fontFamily.web,
          fontSize: typography.caption.fontSize,
          fontWeight: typography.heading3.fontWeight,
        }}
      >
        {label}
      </label>
      <textarea
        {...textareaProps}
        aria-describedby={mergedDescribedBy}
        aria-invalid={Boolean(error)}
        className={`block w-full resize-y border outline-none transition-colors focus-visible:ring-2 disabled:cursor-not-allowed disabled:opacity-50 ${className}`}
        disabled={disabled}
        id={textareaId}
        onBlur={(event) => {
          setFocused(false);
          onBlur?.(event);
        }}
        onChange={onChange}
        onFocus={(event) => {
          setFocused(true);
          onFocus?.(event);
        }}
        rows={rows}
        style={
          {
            backgroundColor: colors.surface,
            borderColor: error ? colors.error : focused ? colors.primary : colors.border,
            borderRadius: radius.md,
            color: colors.text,
            fontFamily: typography.fontFamily.web,
            fontSize: typography.body.fontSize,
            padding: spacing.md,
            "--tw-ring-color": colors.primary,
            ...style,
          } as CSSProperties
        }
        value={value}
      />
      {error || helperText ? (
        <p
          className="text-sm"
          id={descriptionId}
          style={{
            color: error ? colors.error : colors.muted,
            fontFamily: typography.fontFamily.web,
            fontSize: typography.caption.fontSize,
          }}
        >
          {error ?? helperText}
        </p>
      ) : null}
    </div>
  );
}
