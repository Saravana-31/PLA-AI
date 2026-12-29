import type { ReactNode } from "react";
import { Tabs } from "expo-router";
import { View } from "react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { ProfileMenuButton } from "../../components/navigation/ProfileMenuButton";
import {
  AssistantIcon,
  FinanceIcon,
  ProductivityIcon,
  WorkspaceIcon,
} from "../../components/ui/ModuleIcons";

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
        tabBarActiveTintColor: colors.text,
        tabBarInactiveTintColor: colors.muted,
        tabBarHideOnKeyboard: true,
        tabBarStyle: {
          position: "absolute",
          bottom: 14,
          left: 14,
          right: 14,
          height: 64,
          borderRadius: 24,
          backgroundColor: "rgba(12, 12, 22, 0.92)",
          borderTopWidth: 1,
          borderWidth: 1,
          borderColor: "rgba(139, 92, 246, 0.35)",
          paddingTop: spacing.xs,
          paddingBottom: spacing.xs,
          elevation: 12,
          shadowColor: colors.primary,
          shadowOpacity: 0.25,
          shadowRadius: 16,
          shadowOffset: { width: 0, height: 8 },
        },
        tabBarLabelStyle: {
          fontFamily: typography.fontFamily.native,
          fontSize: 11,
          fontWeight: "600",
        },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: "Workspace",
          tabBarIcon: ({ color, focused }) => (
            <TabIcon focused={focused}>
              <WorkspaceIcon active={focused} color={color} size={20} />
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
              <AssistantIcon active={focused} color={color} size={20} />
            </TabIcon>
          ),
        }}
      />
      <Tabs.Screen
        name="finance"
        options={{
          title: "Finance",
          tabBarIcon: ({ color, focused }) => (
            <TabIcon focused={focused}>
              <FinanceIcon active={focused} color={color} size={20} />
            </TabIcon>
          ),
        }}
      />
      <Tabs.Screen
        name="productivity"
        options={{
          title: "Productivity",
          tabBarIcon: ({ color, focused }) => (
            <TabIcon focused={focused}>
              <ProductivityIcon active={focused} color={color} size={20} />
            </TabIcon>
          ),
        }}
      />
      <Tabs.Screen
        name="memory"
        options={{
          href: null,
          title: "Memory",
        }}
      />
      <Tabs.Screen
        name="documents"
        options={{
          href: null,
          title: "Documents",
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
        backgroundColor: focused ? "rgba(139, 92, 246, 0.22)" : "transparent",
        borderWidth: focused ? 1 : 0,
        borderColor: focused ? "rgba(168, 85, 247, 0.45)" : "transparent",
        minWidth: 44,
        minHeight: 30,
      }}
    >
      {children}
    </View>
  );
}
