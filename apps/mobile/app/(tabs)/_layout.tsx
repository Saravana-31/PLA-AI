import type { ReactNode } from "react";
import { Tabs } from "expo-router";
import { Brain, Files, House, MessagesSquare } from "lucide-react-native";
import { View } from "react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { ProfileMenuButton } from "../../components/navigation/ProfileMenuButton";

export default function TabLayout() {
  return (
    <Tabs
      backBehavior="history"
      screenOptions={{
        sceneStyle: { backgroundColor: colors.background },
        headerRight: () => <ProfileMenuButton />,
        headerStyle: { backgroundColor: colors.background },
        headerTitleStyle: {
          color: colors.text,
          fontFamily: typography.fontFamily.native,
          fontSize: typography.heading3.fontSize,
          fontWeight: typography.heading3.fontWeight,
        },
        headerTintColor: colors.text,
        headerShadowVisible: false,
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.muted,
        tabBarHideOnKeyboard: true,
        tabBarStyle: {
          backgroundColor: colors.surface,
          borderTopColor: colors.border,
          paddingTop: spacing.xs,
        },
        tabBarLabelStyle: {
          fontFamily: typography.fontFamily.native,
          fontSize: typography.caption.fontSize,
        },
        tabBarItemStyle: { paddingVertical: spacing.xs },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: "Home",
          tabBarIcon: ({ color, focused }) => (
            <TabIcon focused={focused}>
              <House color={color} size={20} />
            </TabIcon>
          ),
        }}
      />
      <Tabs.Screen
        name="assistant"
        options={{
          title: "Assistant",
          tabBarIcon: ({ color, focused }) => (
            <TabIcon focused={focused}>
              <MessagesSquare color={color} size={20} />
            </TabIcon>
          ),
        }}
      />
      <Tabs.Screen
        name="memory"
        options={{
          title: "Memory",
          tabBarIcon: ({ color, focused }) => (
            <TabIcon focused={focused}>
              <Brain color={color} size={20} />
            </TabIcon>
          ),
        }}
      />
      <Tabs.Screen
        name="documents"
        options={{
          title: "Documents",
          tabBarIcon: ({ color, focused }) => (
            <TabIcon focused={focused}>
              <Files color={color} size={20} />
            </TabIcon>
          ),
        }}
      />
    </Tabs>
  );
}

function TabIcon({ children, focused }: { children: ReactNode; focused: boolean }) {
  return (
    <View
      style={{
        alignItems: "center",
        justifyContent: "center",
        borderRadius: radius.md,
        backgroundColor: focused ? colors.elevated : "transparent",
        minWidth: 42,
        minHeight: 28,
      }}
    >
      {children}
    </View>
  );
}
