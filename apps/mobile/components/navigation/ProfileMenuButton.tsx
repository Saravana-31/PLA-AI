import { CircleUserRound } from "lucide-react-native";
import { useRouter } from "expo-router";
import { colors, spacing } from "@pla-ai/design-tokens";
import { IconButton } from "../ui";

export function ProfileMenuButton() {
  const router = useRouter();

  return (
    <IconButton
      accessibilityLabel="Open profile and secondary navigation"
      icon={<CircleUserRound color={colors.secondary} size={20} />}
      onPress={() => router.push("/profile")}
      size="sm"
      style={{ backgroundColor: "transparent", marginRight: spacing.sm }}
    />
  );
}
