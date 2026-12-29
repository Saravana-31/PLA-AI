import { useCallback, useState } from "react";
import { useFocusEffect, useRouter } from "expo-router";
import { AlertTriangle, ArrowRight, ShieldCheck, Sparkles, Upload } from "lucide-react-native";
import { StyleSheet, Text, View } from "react-native";
import { colors, spacing, typography } from "@pla-ai/design-tokens";
import { useAuth } from "../../contexts/AuthContext";
import { getFinanceAlerts, type FinanceAlertRecord } from "../../lib/finance-api";
import { Badge, Button, Card, GlassPanel } from "../../components/ui";
import { PageContainer } from "../../components/layout/PageContainer";
import {
  AssistantIcon,
  DocumentsIcon,
  FinanceIcon,
  MemoryIcon,
  PlaBrandMark,
} from "../../components/ui/ModuleIcons";

export default function HomeScreen() {
  const router = useRouter();
  const { session } = useAuth();
  const [alerts, setAlerts] = useState<FinanceAlertRecord[]>([]);

  useFocusEffect(
    useCallback(() => {
      let active = true;
      if (!session?.access_token) return undefined;
      getFinanceAlerts(session.access_token)
        .then((res) => {
          if (active) setAlerts(res.items);
        })
        .catch(() => undefined);
      return () => {
        active = false;
      };
    }, [session?.access_token]),
  );

  return (
    <PageContainer>
      {alerts.length > 0 ? (
        <Card
          accessibilityLabel="Review budget and savings alerts"
          onPress={() => router.push("/finance")}
          variant="interactive"
        >
          <View style={styles.bentoTop}>
            <View style={styles.brandRow}>
              <AlertTriangle color={colors.warning} size={18} />
              <Text style={styles.cardTitle}>Budget & Savings Alerts ({alerts.length})</Text>
            </View>
            <Badge variant={alerts[0].severity === "critical" ? "error" : "warning"}>
              {alerts[0].category_name}
            </Badge>
          </View>
          <Text style={styles.cardDesc}>{alerts[0].message}</Text>
        </Card>
      ) : null}
      {/* Featured Hero Glass Panel */}
      <GlassPanel variant="highlight">
        <View style={styles.heroHeader}>
          <View style={styles.brandRow}>
            <PlaBrandMark size={28} />
            <Badge showDot variant="info">
              PLA-AI Workspace
            </Badge>
          </View>
          <AssistantIcon active size={24} />
        </View>
        <Text style={styles.heroTitle}>
          One intelligent workspace.{"\n"}
          <Text style={styles.heroAccent}>Infinite possibilities.</Text>
        </Text>
        <Text style={styles.heroSubtitle}>
          Private document intelligence, cited AI chat, structured personal memory, and personal
          finance—secured by Supabase RLS.
        </Text>
        <View style={styles.heroActions}>
          <Button
            leadingIcon={<Sparkles color={colors.text} size={16} />}
            onPress={() => router.push("/assistant")}
            trailingIcon={<ArrowRight color={colors.text} size={16} />}
          >
            Open Assistant
          </Button>
          <Button
            leadingIcon={<Upload color={colors.secondary} size={16} />}
            onPress={() => router.push("/documents")}
            variant="secondary"
          >
            Upload Document
          </Button>
        </View>
      </GlassPanel>

      {/* Asymmetric Bento Row: Finance + Documents */}
      <View style={styles.bentoRow}>
        <Card
          accessibilityLabel="Open Personal Finance"
          onPress={() => router.push("/finance")}
          style={styles.bentoCard}
          variant="interactive"
        >
          <View style={styles.bentoTop}>
            <FinanceIcon active size={22} />
            <Badge variant="success">Active</Badge>
          </View>
          <Text style={styles.cardTitle}>Personal Finance</Text>
          <Text style={styles.cardDesc}>Balances, budgets, goals & bill parsing.</Text>
        </Card>

        <Card
          accessibilityLabel="Open Documents"
          onPress={() => router.push("/documents")}
          style={styles.bentoCard}
          variant="interactive"
        >
          <View style={styles.bentoTop}>
            <DocumentsIcon active size={22} />
            <Badge variant="success">Active</Badge>
          </View>
          <Text style={styles.cardTitle}>Documents</Text>
          <Text style={styles.cardDesc}>PDF & TXT ingestion with citations.</Text>
        </Card>
      </View>

      {/* Full-Width Memory Bento Tile */}
      <Card
        accessibilityLabel="Open Personal Memory"
        onPress={() => router.push("/memory")}
        variant="interactive"
      >
        <View style={styles.bentoTop}>
          <View style={styles.brandRow}>
            <MemoryIcon active size={22} />
            <Text style={styles.cardTitle}>Structured Personal Memory</Text>
          </View>
          <Badge variant="success">Active</Badge>
        </View>
        <Text style={styles.cardDesc}>
          Review entity-grouped facts, verify source excerpts, and control what the assistant
          remembers.
        </Text>
      </Card>

      {/* Security Footer Glass Panel */}
      <GlassPanel variant="secondary">
        <View style={styles.securityRow}>
          <ShieldCheck color={colors.success} size={20} />
          <View style={{ flex: 1 }}>
            <Text style={styles.cardTitle}>Zero-Trust Row Level Security</Text>
            <Text style={styles.cardDesc}>
              All personal data is scoped to your verified Supabase identity.
            </Text>
          </View>
        </View>
      </GlassPanel>
    </PageContainer>
  );
}

const styles = StyleSheet.create({
  heroHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: spacing.sm,
  },
  brandRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm,
  },
  heroTitle: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: 28,
    fontWeight: "800",
    lineHeight: 34,
    letterSpacing: -0.5,
  },
  heroAccent: {
    color: colors.primaryBright,
  },
  heroSubtitle: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
    lineHeight: 20,
    marginTop: spacing.xs,
  },
  heroActions: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: spacing.sm,
    marginTop: spacing.md,
  },
  bentoRow: {
    flexDirection: "row",
    gap: spacing.md,
  },
  bentoCard: {
    flex: 1,
    gap: spacing.xs,
  },
  bentoTop: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: spacing.xs,
  },
  cardTitle: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.heading3.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
  cardDesc: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
    lineHeight: 17,
  },
  securityRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.md,
  },
});
