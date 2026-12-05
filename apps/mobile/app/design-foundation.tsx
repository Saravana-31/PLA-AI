import { ScrollView, StyleSheet, Text, View } from "react-native";
import { Link } from "expo-router";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";

const palette = Object.entries(colors);
const typeSamples = [
  ["Heading 1", typography.heading1],
  ["Heading 2", typography.heading2],
  ["Heading 3", typography.heading3],
  ["Body", typography.body],
  ["Caption", typography.caption],
] as const;
const spacingSamples = Object.entries(spacing);
const radiusSamples = Object.entries(radius);

export default function DesignFoundationScreen() {
  return (
    <ScrollView contentContainerStyle={styles.page}>
      <Text style={styles.brand}>PLA-AI</Text>
      <Text style={styles.subtitle}>Shared design foundation</Text>
      <Link href="/" style={styles.playgroundLink}>
        Return to PLA-AI home
      </Link>
      <Link href="/design-system" style={styles.playgroundLink}>
        Open the UI component playground
      </Link>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Color palette</Text>
        <View style={styles.palette}>
          {palette.map(([name, value]) => (
            <View key={name} style={styles.swatch}>
              <View style={[styles.color, { backgroundColor: value }]} />
              <Text style={styles.label}>{name}</Text>
              <Text style={styles.value}>{value}</Text>
            </View>
          ))}
        </View>
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Typography</Text>
        <View style={styles.card}>
          {typeSamples.map(([name, style]) => (
            <Text
              key={name}
              style={[
                styles.typeSample,
                {
                  fontSize: style.fontSize,
                  fontWeight: style.fontWeight,
                  fontFamily: typography.fontFamily.native,
                },
              ]}
            >
              {name} sample
            </Text>
          ))}
        </View>
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Spacing</Text>
        <View style={styles.card}>
          {spacingSamples.map(([name, value]) => (
            <View key={name} style={styles.exampleRow}>
              <Text style={styles.label}>
                {name}: {value}
              </Text>
              <View style={[styles.spacingBlock, { width: value * 3 }]} />
            </View>
          ))}
        </View>
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Radius</Text>
        <View style={styles.radiusSamples}>
          {radiusSamples.map(([name, value]) => (
            <View key={name} style={[styles.radiusSample, { borderRadius: value }]}>
              <Text style={styles.label}>
                {name}: {value}
              </Text>
            </View>
          ))}
        </View>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: {
    flexGrow: 1,
    padding: spacing.xl,
    paddingTop: spacing["2xl"] * 2,
    backgroundColor: colors.background,
  },
  brand: {
    color: colors.text,
    fontSize: typography.heading1.fontSize,
    fontWeight: typography.heading1.fontWeight,
    fontFamily: typography.fontFamily.native,
  },
  subtitle: {
    color: colors.muted,
    fontSize: typography.body.fontSize,
    marginTop: spacing.xs,
    marginBottom: spacing["2xl"],
  },
  playgroundLink: {
    color: colors.secondary,
    fontSize: typography.body.fontSize,
    fontFamily: typography.fontFamily.native,
    marginBottom: spacing["2xl"],
    textDecorationLine: "underline",
  },
  section: { marginBottom: spacing.xl },
  sectionTitle: {
    color: colors.secondary,
    fontSize: typography.heading3.fontSize,
    fontWeight: typography.heading3.fontWeight,
    marginBottom: spacing.md,
  },
  palette: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  swatch: {
    width: "31%",
    minWidth: 92,
    padding: spacing.sm,
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
  },
  color: { height: 36, borderRadius: radius.sm, marginBottom: spacing.sm },
  label: { color: colors.text, fontSize: typography.caption.fontSize },
  value: { color: colors.muted, fontSize: typography.caption.fontSize },
  card: {
    padding: spacing.lg,
    gap: spacing.md,
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
  },
  typeSample: { color: colors.text },
  exampleRow: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  spacingBlock: {
    height: spacing.sm,
    backgroundColor: colors.primary,
    borderRadius: radius.sm,
  },
  radiusSamples: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  radiusSample: {
    minWidth: 76,
    padding: spacing.md,
    alignItems: "center",
    backgroundColor: colors.elevated,
    borderWidth: 1,
    borderColor: colors.border,
  },
});
