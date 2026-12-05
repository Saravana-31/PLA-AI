import { useEffect, useState } from "react";
import { Image, StyleSheet, Text, View } from "react-native";
import type { ImageSourcePropType } from "react-native";
import { colors, typography } from "@pla-ai/design-tokens";

export type AvatarSize = "sm" | "md" | "lg" | "xl";

export interface AvatarProps {
  name: string;
  source?: ImageSourcePropType;
  initials?: string;
  size?: AvatarSize | number;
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

export function Avatar({ name, source, initials, size = "md" }: AvatarProps) {
  const [imageFailed, setImageFailed] = useState(false);
  const dimension = typeof size === "number" ? size : presetSizes[size];

  useEffect(() => {
    setImageFailed(false);
  }, [source]);

  return (
    <View
      accessible
      accessibilityLabel={name}
      accessibilityRole="image"
      style={[styles.avatar, { width: dimension, height: dimension, borderRadius: dimension / 2 }]}
    >
      {source && !imageFailed ? (
        <Image
          accessible={false}
          onError={() => setImageFailed(true)}
          resizeMode="cover"
          source={source}
          style={StyleSheet.absoluteFill}
        />
      ) : (
        <Text accessible={false} style={[styles.initials, { fontSize: dimension * 0.32 }]}>
          {initials ?? getInitials(name)}
        </Text>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  avatar: {
    overflow: "hidden",
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.elevated,
    borderWidth: 1,
    borderColor: colors.border,
  },
  initials: {
    color: colors.secondary,
    fontFamily: typography.fontFamily.native,
    fontWeight: typography.heading3.fontWeight,
  },
});
