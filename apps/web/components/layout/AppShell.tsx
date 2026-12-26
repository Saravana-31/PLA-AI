"use client";

import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ChevronDown,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  Sparkles,
  X,
} from "lucide-react";
import { colors, radius, typography } from "@pla-ai/design-tokens";
import { AmbientBackground, Avatar, IconButton } from "../ui";
import {
  AssistantIcon,
  DocumentsIcon,
  FinanceIcon,
  MemoryIcon,
  PlaBrandMark,
  ProductivityIcon,
  WorkspaceIcon,
} from "../ui/ModuleIcons";
import { LogoutButton } from "../auth/LogoutButton";

const navigationGroups = [
  {
    group: "Core",
    items: [
      { label: "Home", href: "/", icon: WorkspaceIcon },
      { label: "Assistant", href: "/assistant", icon: AssistantIcon },
    ],
  },
  {
    group: "Knowledge",
    items: [
      { label: "Documents", href: "/documents", icon: DocumentsIcon },
      { label: "Memory", href: "/memory", icon: MemoryIcon },
    ],
  },
  {
    group: "Operations",
    items: [
      { label: "Finance", href: "/finance", icon: FinanceIcon },
      { label: "Productivity", href: "/productivity", icon: ProductivityIcon },
    ],
  },
] as const;

const pageTitles: Record<string, string> = {
  "/": "Workspace",
  "/assistant": "AI Assistant",
  "/memory": "Personal Memory",
  "/documents": "Document Intelligence",
  "/finance": "Personal Finance",
  "/productivity": "Productivity",
  "/settings": "Settings",
  "/profile": "Profile",
};

interface AppShellProps {
  children: ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  const pathname = usePathname();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const profileMenuRef = useRef<HTMLDivElement>(null);
  const title = pageTitles[pathname] ?? "PLA-AI";

  useEffect(() => {
    setDrawerOpen(false);
    setProfileOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!profileOpen && !drawerOpen) {
      return;
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setProfileOpen(false);
        setDrawerOpen(false);
      }
    };
    const handlePointerDown = (event: PointerEvent) => {
      if (profileMenuRef.current && !profileMenuRef.current.contains(event.target as Node)) {
        setProfileOpen(false);
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    document.addEventListener("pointerdown", handlePointerDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("pointerdown", handlePointerDown);
    };
  }, [profileOpen, drawerOpen]);

  return (
    <div className="relative min-h-screen md:flex" style={{ backgroundColor: colors.background }}>
      <AmbientBackground intensity="subtle" />

      {/* Floating Frosted Glass Sidebar */}
      <aside
        className={`glass-floating relative z-20 m-3 hidden shrink-0 flex-col rounded-2xl transition-[width] duration-200 md:sticky md:top-3 md:flex md:h-[calc(100vh-1.5rem)] ${
          sidebarCollapsed ? "w-[82px]" : "w-64"
        }`}
      >
        <div
          className={`flex min-h-16 items-center border-b px-3 ${
            sidebarCollapsed ? "justify-center" : "justify-between gap-2 px-4"
          }`}
          style={{ borderColor: "rgba(255, 255, 255, 0.08)" }}
        >
          <Link
            aria-label="PLA-AI Home"
            className="flex shrink-0 items-center gap-2.5 font-semibold tracking-wide"
            href="/"
            style={{
              color: colors.text,
              fontFamily: typography.fontFamily.web,
              fontSize: typography.heading3.fontSize,
            }}
          >
            <PlaBrandMark size={28} />
            {!sidebarCollapsed && <span>PLA-AI</span>}
          </Link>
          {!sidebarCollapsed && (
            <IconButton
              accessibilityLabel="Collapse sidebar"
              icon={<PanelLeftClose aria-hidden="true" size={17} />}
              onPress={() => setSidebarCollapsed(true)}
              size="sm"
              style={{ backgroundColor: "transparent" }}
              title="Collapse sidebar"
            />
          )}
        </div>

        {sidebarCollapsed && (
          <div className="flex justify-center pt-3">
            <IconButton
              accessibilityLabel="Expand sidebar"
              icon={<PanelLeftOpen aria-hidden="true" size={17} />}
              onPress={() => setSidebarCollapsed(false)}
              size="sm"
              style={{ backgroundColor: "transparent" }}
              title="Expand sidebar"
            />
          </div>
        )}

        <NavigationLinks collapsed={sidebarCollapsed} onNavigate={() => undefined} />

        <div
          className="mt-auto border-t p-3"
          style={{ borderColor: "rgba(255, 255, 255, 0.08)" }}
        >
          <Link
            className={`flex min-h-11 items-center rounded-xl transition-all hover:brightness-110 ${
              sidebarCollapsed ? "justify-center px-2" : "gap-3 px-3"
            }`}
            href="/settings"
            style={{
              backgroundColor: pathname === "/settings" ? "rgba(139, 92, 246, 0.18)" : "transparent",
              color: pathname === "/settings" ? colors.text : colors.muted,
            }}
          >
            <Settings aria-hidden="true" size={18} />
            <span className={sidebarCollapsed ? "sr-only" : "text-sm font-medium"}>Settings</span>
          </Link>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {drawerOpen ? (
        <div className="fixed inset-0 z-50 md:hidden">
          <button
            aria-label="Close navigation drawer"
            className="absolute inset-0 h-full w-full backdrop-blur-sm"
            onClick={() => setDrawerOpen(false)}
            style={{ backgroundColor: "rgba(4, 4, 10, 0.72)" }}
            type="button"
          />
          <aside
            aria-label="Mobile navigation"
            className="glass-floating relative m-3 flex h-[calc(100%-1.5rem)] w-[min(84vw,20rem)] flex-col rounded-2xl"
          >
            <div
              className="flex min-h-16 items-center justify-between border-b px-4"
              style={{ borderColor: "rgba(255, 255, 255, 0.08)" }}
            >
              <div className="flex items-center gap-2.5">
                <PlaBrandMark size={26} />
                <span
                  style={{
                    color: colors.text,
                    fontSize: typography.heading3.fontSize,
                    fontWeight: typography.heading3.fontWeight,
                  }}
                >
                  PLA-AI
                </span>
              </div>
              <IconButton
                accessibilityLabel="Close navigation drawer"
                icon={<X aria-hidden="true" size={18} />}
                onPress={() => setDrawerOpen(false)}
                size="sm"
              />
            </div>
            <NavigationLinks collapsed={false} onNavigate={() => setDrawerOpen(false)} />
          </aside>
        </div>
      ) : null}

      <div className="relative z-10 flex min-h-screen min-w-0 flex-1 flex-col">
        {/* Floating Glass Topbar */}
        <header className="glass-floating sticky top-3 z-20 mx-3 mt-3 flex min-h-16 items-center justify-between gap-3 rounded-2xl px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <IconButton
              accessibilityLabel="Open navigation drawer"
              className="md:hidden"
              icon={<Menu aria-hidden="true" size={20} />}
              onPress={() => setDrawerOpen(true)}
              size="sm"
            />
            <div className="min-w-0">
              <p
                className="truncate"
                style={{
                  color: colors.text,
                  fontFamily: typography.fontFamily.web,
                  fontSize: typography.heading3.fontSize,
                  fontWeight: typography.heading3.fontWeight,
                }}
              >
                {title}
              </p>
              <p className="hidden text-xs sm:block" style={{ color: colors.muted }}>
                PLA-AI Intelligence Workspace
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2.5">
            <Link
              className="glass-secondary hidden min-h-10 items-center gap-2 rounded-xl px-3 text-xs font-medium transition-all hover:brightness-110 sm:inline-flex"
              href="/assistant"
              style={{ color: colors.secondary }}
            >
              <Sparkles aria-hidden="true" color={colors.primaryBright} size={14} />
              <span>Ask Assistant</span>
            </Link>

            <div className="relative" ref={profileMenuRef}>
              <button
                aria-controls="profile-menu"
                aria-expanded={profileOpen}
                aria-haspopup="true"
                aria-label={profileOpen ? "Close profile menu" : "Open profile menu"}
                className="glass-secondary inline-flex min-h-11 items-center gap-2 rounded-xl p-1.5 transition-all hover:brightness-110 focus-visible:outline focus-visible:outline-2"
                onClick={() => setProfileOpen((current) => !current)}
                style={{
                  color: colors.text,
                  outlineColor: colors.primary,
                }}
                type="button"
              >
                <Avatar initials="PL" name="PLA-AI" size="sm" />
                <ChevronDown aria-hidden="true" className="hidden sm:block" size={16} />
              </button>
              {profileOpen ? (
                <div
                  aria-label="Profile and secondary navigation"
                  className="glass-floating absolute right-0 top-full z-30 mt-2 w-64 rounded-2xl p-2"
                  id="profile-menu"
                >
                  <p className="px-3 py-2 text-xs" style={{ color: colors.muted }}>
                    Authenticated Supabase Session
                  </p>
                  <ProfileMenuLink
                    href="/profile"
                    label="Profile"
                    onClick={() => setProfileOpen(false)}
                  />
                  <ProfileMenuLink
                    href="/finance"
                    label="Personal Finance"
                    onClick={() => setProfileOpen(false)}
                  />
                  <ProfileMenuLink
                    href="/productivity"
                    label="Productivity"
                    onClick={() => setProfileOpen(false)}
                  />
                  <ProfileMenuLink
                    href="/settings"
                    label="Settings"
                    onClick={() => setProfileOpen(false)}
                  />
                  <div
                    className="my-2 border-t pt-2"
                    style={{ borderColor: "rgba(255, 255, 255, 0.08)" }}
                  >
                    <LogoutButton />
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </header>

        <main className="w-full flex-1 px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
          <div className="pla-page-enter mx-auto w-full max-w-6xl">{children}</div>
        </main>
      </div>
    </div>
  );
}

function NavigationLinks({
  collapsed,
  onNavigate,
}: {
  collapsed: boolean;
  onNavigate: () => void;
}) {
  const pathname = usePathname();

  return (
    <nav aria-label="Primary navigation" className="flex-1 space-y-4 overflow-y-auto px-3 py-4">
      {navigationGroups.map((group) => (
        <div key={group.group} className="space-y-1">
          {!collapsed && (
            <p
              className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-widest"
              style={{ color: colors.muted }}
            >
              {group.group}
            </p>
          )}
          <ul className="space-y-1">
            {group.items.map(({ label, href, icon: Icon }) => {
              const active = pathname === href;
              return (
                <li key={href}>
                  <Link
                    aria-current={active ? "page" : undefined}
                    aria-label={label}
                    className={`flex min-h-11 items-center rounded-xl transition-all hover:brightness-110 focus-visible:outline focus-visible:outline-2 ${
                      collapsed ? "justify-center px-2" : "gap-3 px-3"
                    }`}
                    href={href}
                    onClick={onNavigate}
                    style={{
                      background: active
                        ? "linear-gradient(90deg, rgba(139, 92, 246, 0.22) 0%, rgba(34, 211, 238, 0.08) 100%)"
                        : "transparent",
                      border: active
                        ? "1px solid rgba(168, 85, 247, 0.38)"
                        : "1px solid transparent",
                      color: active ? colors.text : colors.muted,
                      outlineColor: colors.primary,
                    }}
                    title={collapsed ? label : undefined}
                  >
                    <Icon active={active} aria-hidden="true" size={19} />
                    <span className={collapsed ? "sr-only" : "text-sm font-medium"}>{label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function ProfileMenuLink({
  href,
  label,
  onClick,
}: {
  href: string;
  label: string;
  onClick: () => void;
}) {
  return (
    <Link
      className="flex min-h-10 items-center rounded-xl px-3 text-sm transition-colors hover:bg-white/5 focus-visible:outline focus-visible:outline-2"
      href={href}
      onClick={onClick}
      style={{ color: colors.text, borderRadius: radius.md, outlineColor: colors.primary }}
    >
      {label}
    </Link>
  );
}
