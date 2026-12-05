# PLA-AI UI component system

The mobile and web applications each maintain platform-native UI components in
`apps/mobile/components/ui/` and `apps/web/components/ui/`. Both component
libraries consume the shared `@pla-ai/design-tokens` package; their APIs are
kept similar where platform conventions allow.

The component playgrounds are available at `/design-system` in each app. The
route demonstrates each component, common variants, controlled form inputs,
disabled/loading states, and interactive controls.

## Icons

Use `lucide-react-native` in mobile components and `lucide-react` in web
components. Pass a Lucide icon element to the reusable icon slots instead of
writing SVG markup:

```tsx
import { Search } from "lucide-react-native";
import { colors } from "@pla-ai/design-tokens";
import { Button, IconButton, Input } from "../components/ui";

const searchIcon = <Search color={colors.muted} size={18} />;

<Input label="Search" value={query} onChangeText={setQuery} leadingIcon={searchIcon} />;
<IconButton accessibilityLabel="Open search" icon={searchIcon} onPress={openSearch} />;
<Button onPress={openSearch} trailingIcon={searchIcon}>
  Search
</Button>;
```

In the web app, use the same component API with icons from `lucide-react` and
standard DOM event props for controlled inputs. Icon-only buttons must always
provide an accessible label.

## Adding a component

Add a platform-specific component file under each `components/ui/` directory,
export the component and its prop types from that platform's `index.ts`, and
demonstrate it in the corresponding playground. Use shared tokens for colors,
typography, spacing, and radii rather than repeating raw design values.
