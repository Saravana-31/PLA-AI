"use client";

import { useId, useState } from "react";
import type { ChangeEvent, CSSProperties, InputHTMLAttributes, ReactNode } from "react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";

export type InputType = "text" | "password" | "search" | "email";

export interface InputProps extends Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "value" | "onChange" | "disabled" | "type" | "size"
> {
  label: string;
  value: string;
  onChange: (event: ChangeEvent<HTMLInputElement>) => void;
  type?: InputType;
  helperText?: string;
  error?: string;
  disabled?: boolean;
  leadingIcon?: ReactNode;
  trailingIcon?: ReactNode;
}

export function Input({
  label,
  value,
  onChange,
  type = "text",
  helperText,
  error,
  disabled = false,
  leadingIcon,
  trailingIcon,
  id,
  className = "",
  style,
  onFocus,
  onBlur,
  "aria-describedby": describedBy,
  ...inputProps
}: InputProps) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  const [focused, setFocused] = useState(false);
  const descriptionId = `${inputId}-description`;
  const mergedDescribedBy =
    [describedBy, error || helperText ? descriptionId : undefined].filter(Boolean).join(" ") ||
    undefined;
  const frameStyle: CSSProperties = {
    backgroundColor: colors.surface,
    borderColor: error ? colors.error : focused ? colors.primary : colors.border,
    borderRadius: radius.md,
  };

  return (
    <div className="flex flex-col" style={{ gap: spacing.xs }}>
      <label
        className="block"
        htmlFor={inputId}
        style={{
          color: colors.text,
          fontFamily: typography.fontFamily.web,
          fontSize: typography.caption.fontSize,
          fontWeight: typography.heading3.fontWeight,
        }}
      >
        {label}
      </label>
      <div
        className="flex items-center border transition-colors focus-within:ring-2"
        style={
          {
            ...frameStyle,
            gap: spacing.md,
            minHeight: 48,
            paddingInline: spacing.md,
            "--tw-ring-color": colors.primary,
          } as CSSProperties
        }
      >
        {leadingIcon ? <span className="shrink-0">{leadingIcon}</span> : null}
        <input
          {...inputProps}
          aria-describedby={mergedDescribedBy}
          aria-invalid={Boolean(error)}
          className={`min-w-0 flex-1 bg-transparent outline-none placeholder:opacity-60 disabled:cursor-not-allowed ${className}`}
          disabled={disabled}
          id={inputId}
          onBlur={(event) => {
            setFocused(false);
            onBlur?.(event);
          }}
          onChange={onChange}
          onFocus={(event) => {
            setFocused(true);
            onFocus?.(event);
          }}
          style={{
            color: colors.text,
            fontFamily: typography.fontFamily.web,
            fontSize: typography.body.fontSize,
            paddingBlock: spacing.md,
            ...style,
          }}
          type={type}
          value={value}
        />
        {trailingIcon ? <span className="shrink-0">{trailingIcon}</span> : null}
      </div>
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
