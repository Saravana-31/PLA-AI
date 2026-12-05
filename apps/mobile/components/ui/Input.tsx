import { useState } from "react";
import type { ReactNode } from "react";
import { StyleSheet, Text, TextInput, View } from "react-native";
import type { TextInputProps } from "react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";

export type InputType = "text" | "password" | "search" | "email";

export interface InputProps extends Omit<
  TextInputProps,
  "value" | "onChangeText" | "secureTextEntry" | "placeholder"
> {
  label: string;
  value: string;
  onChangeText: (value: string) => void;
  placeholder?: string;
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
  onChangeText,
  placeholder,
  type = "text",
  helperText,
  error,
  disabled = false,
  leadingIcon,
  trailingIcon,
  accessibilityLabel,
  accessibilityHint,
  onFocus,
  onBlur,
  editable,
  ...textInputProps
}: InputProps) {
  const [focused, setFocused] = useState(false);
  const inputId = textInputProps.nativeID;
  const unavailable = disabled || editable === false;

  return (
    <View style={styles.field}>
      <Text nativeID={inputId ? `${inputId}-label` : undefined} style={styles.label}>
        {label}
      </Text>
      <View
        style={[
          styles.inputFrame,
          focused && styles.focused,
          error && styles.invalid,
          unavailable && styles.disabled,
        ]}
      >
        {leadingIcon ? <View style={styles.icon}>{leadingIcon}</View> : null}
        <TextInput
          {...textInputProps}
          accessibilityLabel={accessibilityLabel ?? label}
          accessibilityHint={error ?? helperText ?? accessibilityHint}
          accessibilityState={{ disabled: unavailable }}
          autoComplete={
            type === "password"
              ? "password"
              : type === "email"
                ? "email"
                : textInputProps.autoComplete
          }
          autoCapitalize={type === "email" ? "none" : textInputProps.autoCapitalize}
          editable={!unavailable}
          onBlur={(event) => {
            setFocused(false);
            onBlur?.(event);
          }}
          onChangeText={onChangeText}
          onFocus={(event) => {
            setFocused(true);
            onFocus?.(event);
          }}
          placeholder={placeholder}
          placeholderTextColor={colors.muted}
          keyboardType={type === "email" ? "email-address" : textInputProps.keyboardType}
          returnKeyType={type === "search" ? "search" : textInputProps.returnKeyType}
          secureTextEntry={type === "password"}
          style={styles.input}
          value={value}
        />
        {trailingIcon ? <View style={styles.icon}>{trailingIcon}</View> : null}
      </View>
      {error || helperText ? (
        <Text style={[styles.helper, error && styles.errorText]}>{error ?? helperText}</Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  field: { gap: spacing.xs },
  label: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
    fontWeight: "600",
  },
  inputFrame: {
    minHeight: 48,
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm,
    paddingHorizontal: spacing.md,
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.md,
  },
  input: {
    flex: 1,
    minWidth: 0,
    paddingVertical: spacing.md,
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
  },
  icon: { alignItems: "center", justifyContent: "center" },
  focused: { borderColor: colors.primary },
  invalid: { borderColor: colors.error },
  disabled: { opacity: 0.5 },
  helper: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  errorText: { color: colors.error },
});
