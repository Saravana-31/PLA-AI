import { useState } from "react";
import { StyleSheet, Text, TextInput, View } from "react-native";
import type { TextInputProps } from "react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";

export interface TextareaProps extends Omit<
  TextInputProps,
  "value" | "onChangeText" | "multiline" | "numberOfLines" | "placeholder"
> {
  label: string;
  value: string;
  onChangeText: (value: string) => void;
  placeholder?: string;
  numberOfLines?: number;
  helperText?: string;
  error?: string;
  disabled?: boolean;
}

export function Textarea({
  label,
  value,
  onChangeText,
  placeholder,
  numberOfLines = 4,
  helperText,
  error,
  disabled = false,
  accessibilityLabel,
  accessibilityHint,
  onFocus,
  onBlur,
  editable,
  style: inputStyle,
  ...textInputProps
}: TextareaProps) {
  const [focused, setFocused] = useState(false);
  const unavailable = disabled || editable === false;

  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        {...textInputProps}
        accessibilityLabel={accessibilityLabel ?? label}
        accessibilityHint={error ?? helperText ?? accessibilityHint}
        accessibilityState={{ disabled: unavailable }}
        editable={!unavailable}
        multiline
        numberOfLines={numberOfLines}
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
        style={[
          styles.input,
          { minHeight: Math.max(112, numberOfLines * 24 + spacing.xl) },
          inputStyle,
          focused && styles.focused,
          error && styles.invalid,
          unavailable && styles.disabled,
        ]}
        textAlignVertical="top"
        value={value}
      />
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
  input: {
    padding: spacing.md,
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.md,
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
  },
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
