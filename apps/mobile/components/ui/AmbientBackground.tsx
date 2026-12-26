import { StyleSheet, View } from "react-native";
import Svg, { Defs, RadialGradient, Rect, Stop } from "react-native-svg";
import { colors } from "@pla-ai/design-tokens";

export function AmbientBackground() {
  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill}>
      <Svg height="100%" width="100%">
        <Defs>
          <RadialGradient id="violetGlow" cx="18%" cy="12%" rx="55%" ry="42%">
            <Stop offset="0%" stopColor={colors.primaryBright} stopOpacity="0.22" />
            <Stop offset="55%" stopColor={colors.primary} stopOpacity="0.08" />
            <Stop offset="100%" stopColor={colors.background} stopOpacity="0" />
          </RadialGradient>
          <RadialGradient id="cyanGlow" cx="88%" cy="84%" rx="52%" ry="38%">
            <Stop offset="0%" stopColor={colors.accent} stopOpacity="0.14" />
            <Stop offset="60%" stopColor={colors.secondary} stopOpacity="0.05" />
            <Stop offset="100%" stopColor={colors.background} stopOpacity="0" />
          </RadialGradient>
        </Defs>
        <Rect fill="url(#violetGlow)" height="100%" width="100%" x="0" y="0" />
        <Rect fill="url(#cyanGlow)" height="100%" width="100%" x="0" y="0" />
      </Svg>
    </View>
  );
}
