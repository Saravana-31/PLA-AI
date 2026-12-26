"use client";

import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Brain,
  ChevronDown,
  Files,
  House,
  ListTodo,
  Menu,
  MessagesSquare,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  Wallet,
  X,
} from "lucide-react";
import { colors, radius, typography } from "@pla-ai/design-tokens";
import { Avatar, IconButton } from "../ui";
import { LogoutButton } from "../auth/LogoutButton";

const navigationItems = [
  { label: "Home", href: "/", icon: House },
  { label: "Assistant", href: "/assistant", icon: MessagesSquare },
  { label: "Memory", href: "/memory", icon: Brain },
  { label: "Documents", href: "/documents", icon: Files },
  { label: "Finance", href: "/finance", icon: Wallet },
  { label: "Productivity", href: "/productivity", icon: ListTodo },
  { label: "Settings", href: "/settings", icon: Settings },
] as const;

const pageTitles: Record<string, string> = {
  "/": "Home",
  "/assistant": "Assistant",
  "/memory": "Memory",
  "/documents": "Documents",
  "/finance": "Finance",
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
    <div className="min-h-screen md:flex" style={{ backgroundColor: colors.background }}>
      <aside
        className={`hidden shrink-0 flex-col border-r transition-[width] duration-200 md:flex ${
          sidebarCollapsed ? "w-[76px]" : "w-64"
        }`}
        style={{ backgroundColor: colors.surface, borderColor: colors.border }}
      >
        <div
          className={`flex min-h-16 items-center border-b px-3 ${
            sidebarCollapsed ? "justify-center" : "justify-between gap-2 px-5"
          }`}
          style={{ borderColor: colors.border }}
        >
          <Link
            aria-label="PLA-AI Home"
            className="shrink-0 font-semibold tracking-wide"
            href="/"
            style={{
              color: colors.text,
              fontFamily: typography.fontFamily.web,
              fontSize: sidebarCollapsed
                ? typography.caption.fontSize
                : typography.heading3.fontSize,
            }}
          >
            PLA-AI
          </Link>
          <IconButton
            accessibilityLabel={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            icon={
              sidebarCollapsed ? (
                <PanelLeftOpen aria-hidden="true" size={18} />
              ) : (
                <PanelLeftClose aria-hidden="true" size={18} />
              )
            }
            onPress={() => setSidebarCollapsed((current) => !current)}
            size="sm"
            style={{ backgroundColor: "transparent" }}
            title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          />
        </div>
        <NavigationLinks collapsed={sidebarCollapsed} onNavigate={() => undefined} />
        <div className="mt-auto border-t p-3" style={{ borderColor: colors.border }}>
          <p
            className={sidebarCollapsed ? "sr-only" : "px-2 py-2"}
            style={{ color: colors.muted, fontSize: typography.caption.fontSize }}
          >
            Personal workspace
          </p>
        </div>
      </aside>

      {drawerOpen ? (
        <div className="fixed inset-0 z-50 md:hidden">
          <button
            aria-label="Close navigation drawer"
            className="absolute inset-0 h-full w-full"
            onClick={() => setDrawerOpen(false)}
            style={{ backgroundColor: "rgba(0, 0, 0, 0.68)" }}
            type="button"
          />
          <aside
            aria-label="Mobile navigation"
            className="relative flex h-full w-[min(84vw,20rem)] flex-col border-r"
            style={{ backgroundColor: colors.surface, borderColor: colors.border }}
          >
            <div
              className="flex min-h-16 items-center justify-between border-b px-4"
              style={{ borderColor: colors.border }}
            >
              <span
                style={{
                  color: colors.text,
                  fontSize: typography.heading3.fontSize,
                  fontWeight: typography.heading3.fontWeight,
                }}
              >
                PLA-AI
              </span>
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

      <div className="flex min-h-screen min-w-0 flex-1 flex-col">
        <header
          className="sticky top-0 z-20 flex min-h-16 items-center justify-between gap-3 border-b px-4 sm:px-6"
          style={{ backgroundColor: colors.background, borderColor: colors.border }}
        >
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
                PLA-AI workspace
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <div
              aria-disabled="true"
              aria-label="Global search planned"
              className="hidden min-h-11 items-center gap-2 border px-3 sm:flex"
              style={{
                backgroundColor: colors.surface,
                borderColor: colors.border,
                borderRadius: radius.md,
                color: colors.muted,
                fontSize: typography.caption.fontSize,
              }}
              title="Search is planned for a future milestone"
            >
              <Search aria-hidden="true" size={16} />
              <span>Search (planned)</span>
            </div>

            <div className="relative" ref={profileMenuRef}>
              <button
                aria-controls="profile-menu"
                aria-expanded={profileOpen}
                aria-haspopup="true"
                aria-label={profileOpen ? "Close profile menu" : "Open profile menu"}
                className="inline-flex min-h-11 items-center gap-2 rounded-xl border p-1.5 transition-colors focus-visible:outline focus-visible:outline-2"
                onClick={() => setProfileOpen((current) => !current)}
                style={{
                  backgroundColor: profileOpen ? colors.elevated : colors.surface,
                  borderColor: colors.border,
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
                  className="absolute right-0 top-full z-30 mt-2 w-64 border p-2 shadow-xl"
                  id="profile-menu"
                  style={{
                    backgroundColor: colors.surface,
                    borderColor: colors.border,
                    borderRadius: radius.lg,
                  }}
                >
                  <p className="px-3 py-2 text-sm" style={{ color: colors.muted }}>
                    Your account session is active.
                  </p>
                  <ProfileMenuLink
                    href="/profile"
                    label="Profile"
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
                  <div className="my-2 border-t pt-2" style={{ borderColor: colors.border }}>
                    <LogoutButton />
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </header>

        <main className="w-full flex-1 px-4 py-6 sm:px-6 sm:py-8 lg:px-10">
          <div className="mx-auto w-full max-w-6xl">{children}</div>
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
    <nav aria-label="Primary navigation" className="flex-1 px-3 py-4">
      <ul className="space-y-1">
        {navigationItems.map(({ label, href, icon: Icon }) => {
          const active = pathname === href;
          return (
            <li key={href}>
              <Link
                aria-current={active ? "page" : undefined}
                aria-label={label}
                className={`flex min-h-11 items-center rounded-xl transition-colors hover:brightness-110 focus-visible:outline focus-visible:outline-2 ${
                  collapsed ? "justify-center px-2" : "gap-3 px-3"
                }`}
                href={href}
                onClick={onNavigate}
                style={{
                  backgroundColor: active ? colors.elevated : "transparent",
                  color: active ? colors.secondary : colors.muted,
                  outlineColor: colors.primary,
                }}
                title={collapsed ? label : undefined}
              >
                <Icon aria-hidden="true" size={19} />
                <span className={collapsed ? "sr-only" : ""}>{label}</span>
              </Link>
            </li>
          );
        })}
      </ul>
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
      className="flex min-h-11 items-center rounded-lg px-3 text-sm transition-colors hover:brightness-125 focus-visible:outline focus-visible:outline-2"
      href={href}
      onClick={onClick}
      style={{ color: colors.text, outlineColor: colors.primary }}
    >
      {label}
    </Link>
  );
}
