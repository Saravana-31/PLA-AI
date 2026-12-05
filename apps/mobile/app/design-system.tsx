import { useState } from "react";
import type { ReactNode } from "react";
import { Link } from "expo-router";
import {
  ArrowRight,
  Bell,
  Check,
  Info,
  LockKeyhole,
  Mail,
  Search,
  Sparkles,
  X,
} from "lucide-react-native";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import {
  Avatar,
  Badge,
  Button,
  Card,
  Divider,
  EmptyState,
  IconButton,
  Input,
  LoadingIndicator,
  Textarea,
} from "../components/ui";
import type { BadgeVariant, ButtonVariant, CardVariant } from "../components/ui";

const buttonVariants: ButtonVariant[] = ["primary", "secondary", "outline", "ghost"];
const cardVariants: CardVariant[] = ["default", "elevated", "interactive"];
const badgeVariants: BadgeVariant[] = ["success", "warning", "error", "info", "neutral"];

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <View style={styles.section}>
      <Text style={styles.sectionTitle}>{title}</Text>
      {children}
    </View>
  );
}

export default function DesignSystemScreen() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [search, setSearch] = useState("");
  const [notes, setNotes] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("Try the controls to preview their interaction.");

  return (
    <ScrollView contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled">
      <View style={styles.header}>
        <Text style={styles.title}>UI Component System</Text>
        <Text style={styles.description}>
          PLA-AI reusable mobile components, styled with shared design tokens.
        </Text>
        <Link href="/" style={styles.backLink}>
          Return to design foundation
        </Link>
      </View>

      <Section title="Buttons">
        <View style={styles.row}>
          {buttonVariants.map((variant) => (
            <Button
              key={variant}
              onPress={() => setMessage(`${variant} button pressed`)}
              size="sm"
              variant={variant}
            >
              {variant}
            </Button>
          ))}
        </View>
        <View style={styles.row}>
          <Button
            leadingIcon={<Check color={colors.background} size={16} />}
            onPress={() => setMessage("Leading icon button pressed")}
            trailingIcon={<ArrowRight color={colors.background} size={16} />}
          >
            With icons
          </Button>
          <Button onPress={() => setMessage("Large button pressed")} size="lg" variant="secondary">
            Large
          </Button>
          <Button disabled onPress={() => setMessage("Disabled")} variant="secondary">
            Disabled
          </Button>
        </View>
        <View style={styles.row}>
          <Button loading={loading} onPress={() => setLoading(true)}>
            Loading preview
          </Button>
          <Button onPress={() => setLoading((current) => !current)} variant="outline">
            Toggle loading
          </Button>
        </View>
      </Section>

      <Section title="Cards">
        <View style={styles.stack}>
          {cardVariants.map((variant) => (
            <Card
              key={variant}
              description={`A ${variant} card variant using shared surface and border tokens.`}
              onPress={
                variant === "interactive" ? () => setMessage("Interactive card pressed") : undefined
              }
              title={`${variant[0].toUpperCase()}${variant.slice(1)} card`}
              variant={variant}
            />
          ))}
          <Card
            description="This card remains unavailable to touch and assistive actions."
            disabled
            onPress={() => setMessage("Disabled card")}
            title="Disabled interactive card"
            variant="interactive"
          />
        </View>
      </Section>

      <Section title="Inputs">
        <View style={styles.stack}>
          <Input
            label="Email"
            leadingIcon={<Mail color={colors.muted} size={18} />}
            onChangeText={setEmail}
            placeholder="you@example.com"
            value={email}
            helperText="Controlled text input with helper text."
          />
          <Input
            label="Password"
            leadingIcon={<LockKeyhole color={colors.muted} size={18} />}
            onChangeText={setPassword}
            placeholder="Enter password"
            type="password"
            value={password}
            error="Password must be at least 8 characters."
          />
          <Input
            disabled
            label="Search"
            leadingIcon={<Search color={colors.muted} size={18} />}
            onChangeText={setSearch}
            placeholder="Search your items"
            type="search"
            value={search}
          />
        </View>
      </Section>

      <Section title="Textarea">
        <Textarea
          label="Notes"
          numberOfLines={4}
          onChangeText={setNotes}
          placeholder="Write a short note..."
          value={notes}
          helperText="Controlled multiline input."
        />
        <Textarea
          label="Textarea error"
          onChangeText={setNotes}
          placeholder="Add a note"
          value={notes}
          error="A short note is required."
        />
        <Textarea
          disabled
          label="Disabled textarea"
          onChangeText={setNotes}
          value="This field is disabled."
        />
      </Section>

      <Section title="Badges">
        <View style={styles.row}>
          {badgeVariants.map((variant) => (
            <Badge key={variant} showDot variant={variant}>
              {variant}
            </Badge>
          ))}
        </View>
      </Section>

      <Section title="Avatars">
        <View style={styles.row}>
          <Avatar name="Avery Stone" size="sm" />
          <Avatar initials="PL" name="PLA-AI" size="md" />
          <Avatar name="Morgan Lee" size="lg" />
          <Avatar
            name="Sample profile"
            size="xl"
            source={{ uri: "https://i.pravatar.cc/96?img=12" }}
          />
        </View>
      </Section>

      <Section title="Dividers">
        <Text style={styles.bodyText}>Horizontal divider</Text>
        <Divider />
        <View style={styles.dividerRow}>
          <Text style={styles.bodyText}>Left</Text>
          <Divider orientation="vertical" />
          <Text style={styles.bodyText}>Right</Text>
        </View>
      </Section>

      <Section title="Icon buttons">
        <View style={styles.row}>
          <IconButton
            accessibilityLabel="Open notifications"
            icon={<Bell color={colors.secondary} size={18} />}
            onPress={() => setMessage("Notifications button pressed")}
            size="sm"
          />
          <IconButton
            accessibilityLabel="Show information"
            icon={<Info color={colors.secondary} size={20} />}
            onPress={() => setMessage("Information button pressed")}
          />
          <IconButton
            accessibilityLabel="Disabled close button"
            disabled
            icon={<X color={colors.muted} size={20} />}
            onPress={() => setMessage("Disabled")}
            size="lg"
          />
        </View>
      </Section>

      <Section title="Loading indicators">
        <View style={styles.row}>
          <LoadingIndicator label="Small loading indicator" size="sm" />
          <LoadingIndicator label="Medium loading indicator" size="md" />
          <LoadingIndicator label="Large loading indicator" size="lg" />
        </View>
      </Section>

      <Section title="Empty state">
        <Card>
          <EmptyState
            action={{
              label: "Create a note",
              onPress: () => setMessage("Empty-state action pressed"),
            }}
            description="New items will appear here when you add them."
            icon={<Sparkles color={colors.primary} size={28} />}
            title="Nothing here yet"
          />
        </Card>
      </Section>

      <View style={styles.feedback}>
        <Text accessibilityLiveRegion="polite" style={styles.feedbackText}>
          {message}
        </Text>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: {
    flexGrow: 1,
    gap: spacing.xl,
    padding: spacing.xl,
    paddingTop: spacing["2xl"] * 2,
    backgroundColor: colors.background,
  },
  header: { gap: spacing.sm },
  title: {
    color: colors.text,
    fontSize: typography.heading1.fontSize,
    fontWeight: typography.heading1.fontWeight,
    fontFamily: typography.fontFamily.native,
  },
  description: {
    color: colors.muted,
    fontSize: typography.body.fontSize,
    fontFamily: typography.fontFamily.native,
  },
  backLink: {
    color: colors.secondary,
    fontSize: typography.body.fontSize,
    fontFamily: typography.fontFamily.native,
    textDecorationLine: "underline",
  },
  section: { gap: spacing.md },
  sectionTitle: {
    color: colors.secondary,
    fontSize: typography.heading2.fontSize,
    fontWeight: typography.heading2.fontWeight,
    fontFamily: typography.fontFamily.native,
  },
  row: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: spacing.sm },
  stack: { gap: spacing.md },
  bodyText: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
  },
  dividerRow: {
    minHeight: 48,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-around",
  },
  feedback: {
    padding: spacing.md,
    backgroundColor: colors.surface,
    borderRadius: radius.md,
  },
  feedbackText: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
});
