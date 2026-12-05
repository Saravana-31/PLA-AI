"use client";

import { useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowRight, Bell, Check, Info, KeyRound, Mail, Search, Sparkles, X } from "lucide-react";
import { colors, spacing, typography } from "@pla-ai/design-tokens";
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
} from "../../components/ui";
import type { BadgeVariant, ButtonVariant, CardVariant } from "../../components/ui";

const buttonVariants: ButtonVariant[] = ["primary", "secondary", "outline", "ghost"];
const cardVariants: CardVariant[] = ["default", "elevated", "interactive"];
const badgeVariants: BadgeVariant[] = ["success", "warning", "error", "info", "neutral"];

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-4">
      <h2
        style={{
          color: colors.secondary,
          fontSize: typography.heading2.fontSize,
          fontWeight: typography.heading2.fontWeight,
        }}
      >
        {title}
      </h2>
      {children}
    </section>
  );
}

export default function DesignSystemPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [search, setSearch] = useState("");
  const [notes, setNotes] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("Try the controls to preview their interaction.");

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-6xl flex-col gap-10 px-5 py-12 sm:px-8 sm:py-16">
      <header className="space-y-3">
        <h1
          style={{
            color: colors.text,
            fontSize: typography.heading1.fontSize,
            fontWeight: typography.heading1.fontWeight,
          }}
        >
          UI Component System
        </h1>
        <p style={{ color: colors.muted, fontSize: typography.body.fontSize }}>
          PLA-AI reusable web components, styled with shared design tokens.
        </p>
        <Link
          className="inline-flex min-h-11 items-center underline underline-offset-4 focus-visible:outline focus-visible:outline-2"
          href="/"
          style={{ color: colors.secondary, outlineColor: colors.primary }}
        >
          Return to design foundation
        </Link>
      </header>

      <Section title="Buttons">
        <div className="flex flex-wrap items-center gap-3">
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
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button
            leadingIcon={<Check aria-hidden="true" size={16} />}
            onPress={() => setMessage("Leading icon button pressed")}
            trailingIcon={<ArrowRight aria-hidden="true" size={16} />}
          >
            With icons
          </Button>
          <Button onPress={() => setMessage("Large button pressed")} size="lg" variant="secondary">
            Large
          </Button>
          <Button disabled onPress={() => setMessage("Disabled")} variant="secondary">
            Disabled
          </Button>
          <Button loading={loading} onPress={() => setLoading(true)}>
            Loading preview
          </Button>
          <Button onPress={() => setLoading((current) => !current)} variant="outline">
            Toggle loading
          </Button>
        </div>
      </Section>

      <Section title="Cards">
        <div className="grid gap-4 md:grid-cols-3">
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
            description="This card is unavailable to keyboard and pointer actions."
            disabled
            onPress={() => setMessage("Disabled card")}
            title="Disabled interactive card"
            variant="interactive"
          />
        </div>
      </Section>

      <Section title="Inputs">
        <div className="grid gap-5 md:grid-cols-2">
          <Input
            label="Email"
            leadingIcon={<Mail aria-hidden="true" color={colors.muted} size={18} />}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="you@example.com"
            value={email}
            helperText="Controlled text input with helper text."
          />
          <Input
            label="Password"
            leadingIcon={<KeyRound aria-hidden="true" color={colors.muted} size={18} />}
            onChange={(event) => setPassword(event.target.value)}
            placeholder="Enter password"
            type="password"
            value={password}
            error="Password must be at least 8 characters."
          />
          <Input
            disabled
            label="Search"
            leadingIcon={<Search aria-hidden="true" color={colors.muted} size={18} />}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search your items"
            type="search"
            value={search}
          />
        </div>
      </Section>

      <Section title="Textarea">
        <Textarea
          label="Notes"
          onChange={(event) => setNotes(event.target.value)}
          placeholder="Write a short note..."
          rows={4}
          value={notes}
          helperText="Controlled multiline input."
        />
        <Textarea
          label="Textarea error"
          onChange={(event) => setNotes(event.target.value)}
          placeholder="Add a note"
          value={notes}
          error="A short note is required."
        />
        <Textarea
          disabled
          label="Disabled textarea"
          onChange={(event) => setNotes(event.target.value)}
          value="This field is disabled."
        />
      </Section>

      <Section title="Badges">
        <div className="flex flex-wrap items-center gap-3">
          {badgeVariants.map((variant) => (
            <Badge key={variant} showDot variant={variant}>
              {variant}
            </Badge>
          ))}
        </div>
      </Section>

      <Section title="Avatars">
        <div className="flex flex-wrap items-center gap-4">
          <Avatar name="Avery Stone" size="sm" />
          <Avatar initials="PL" name="PLA-AI" size="md" />
          <Avatar name="Morgan Lee" size="lg" />
          <Avatar name="Sample profile" size="xl" src="https://i.pravatar.cc/96?img=12" />
        </div>
      </Section>

      <Section title="Dividers">
        <p style={{ color: colors.text }}>Horizontal divider</p>
        <Divider />
        <div className="flex h-12 items-center justify-around">
          <span style={{ color: colors.text }}>Left</span>
          <Divider orientation="vertical" />
          <span style={{ color: colors.text }}>Right</span>
        </div>
      </Section>

      <Section title="Icon buttons">
        <div className="flex flex-wrap items-center gap-3">
          <IconButton
            accessibilityLabel="Open notifications"
            icon={<Bell aria-hidden="true" size={18} />}
            onPress={() => setMessage("Notifications button pressed")}
            size="sm"
          />
          <IconButton
            accessibilityLabel="Show information"
            icon={<Info aria-hidden="true" size={20} />}
            onPress={() => setMessage("Information button pressed")}
          />
          <IconButton
            accessibilityLabel="Disabled close button"
            disabled
            icon={<X aria-hidden="true" size={20} />}
            onPress={() => setMessage("Disabled")}
            size="lg"
          />
        </div>
      </Section>

      <Section title="Loading indicators">
        <div className="flex items-center gap-5">
          <LoadingIndicator label="Small loading indicator" size="sm" />
          <LoadingIndicator label="Medium loading indicator" size="md" />
          <LoadingIndicator label="Large loading indicator" size="lg" />
        </div>
      </Section>

      <Section title="Empty state">
        <Card>
          <EmptyState
            action={{
              label: "Create a note",
              onPress: () => setMessage("Empty-state action pressed"),
            }}
            description="New items will appear here when you add them."
            icon={<Sparkles aria-hidden="true" color={colors.primary} size={28} />}
            title="Nothing here yet"
          />
        </Card>
      </Section>

      <p
        aria-live="polite"
        className="rounded-xl border p-4"
        role="status"
        style={{
          backgroundColor: colors.surface,
          borderColor: colors.border,
          color: colors.muted,
          fontSize: typography.caption.fontSize,
          padding: spacing.md,
        }}
      >
        {message}
      </p>
    </main>
  );
}
