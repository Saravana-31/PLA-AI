import { Image, type ColorValue } from "react-native";
import Svg, { Circle, Path, Rect } from "react-native-svg";
import plaIcon from "../../assets/icon.png";
import { colors } from "@pla-ai/design-tokens";

interface MobileIconProps {
  size?: number;
  color?: ColorValue;
  active?: boolean;
}

export function PlaBrandMark({ size = 28 }: MobileIconProps) {
  return (
    <Image
      accessibilityLabel="PLA-AI logo"
      resizeMode="cover"
      source={plaIcon}
      style={{
        width: size,
        height: size,
        borderRadius: Math.max(6, Math.round(size * 0.24)),
      }}
    />
  );
}

export function WorkspaceIcon({ size = 20, color = colors.muted, active = false }: MobileIconProps) {
  const stroke = active ? colors.primaryBright : color;
  return (
    <Svg fill="none" height={size} viewBox="0 0 24 24" width={size}>
      <Rect fill={stroke} fillOpacity={active ? "0.24" : "0.08"} height="8" rx="2.5" stroke={stroke} strokeWidth="1.6" width="8" x="3" y="3" />
      <Rect fill={colors.accent} fillOpacity={active ? "0.28" : "0.1"} height="8" rx="2.5" stroke={stroke} strokeWidth="1.6" width="8" x="13" y="3" />
      <Rect fill={stroke} fillOpacity={active ? "0.2" : "0.08"} height="8" rx="2.5" stroke={stroke} strokeWidth="1.6" width="18" x="3" y="13" />
    </Svg>
  );
}

export function AssistantIcon({ size = 20, color = colors.muted, active = false }: MobileIconProps) {
  const stroke = active ? colors.primaryBright : color;
  return (
    <Svg fill="none" height={size} viewBox="0 0 24 24" width={size}>
      <Circle cx="12" cy="12" fill={stroke} fillOpacity={active ? "0.2" : "0.08"} r="9" stroke={stroke} strokeWidth="1.6" />
      <Path d="M12 6.5L13.7 10.3L17.5 12L13.7 13.7L12 17.5L10.3 13.7L6.5 12L10.3 10.3L12 6.5Z" fill={colors.accent} fillOpacity="0.4" stroke={stroke} strokeWidth="1.4" />
    </Svg>
  );
}

export function DocumentsIcon({ size = 20, color = colors.muted, active = false }: MobileIconProps) {
  const stroke = active ? colors.primaryBright : color;
  return (
    <Svg fill="none" height={size} viewBox="0 0 24 24" width={size}>
      <Path d="M7 3H14.5L19 7.5V19.5C19 20.3 18.3 21 17.5 21H7C6.2 21 5.5 20.3 5.5 19.5V4.5C5.5 3.7 6.2 3 7 3Z" fill={stroke} fillOpacity={active ? "0.22" : "0.08"} stroke={stroke} strokeWidth="1.6" />
      <Path d="M14 3V8H19" stroke={colors.accent} strokeWidth="1.5" />
      <Path d="M9 12.5H15.5M9 16H13.5" stroke={stroke} strokeLinecap="round" strokeWidth="1.5" />
    </Svg>
  );
}

export function MemoryIcon({ size = 20, color = colors.muted, active = false }: MobileIconProps) {
  const stroke = active ? colors.primaryBright : color;
  return (
    <Svg fill="none" height={size} viewBox="0 0 24 24" width={size}>
      <Circle cx="12" cy="5.5" fill={colors.accent} fillOpacity="0.35" r="2.5" stroke={stroke} strokeWidth="1.5" />
      <Circle cx="6" cy="17.5" fill={stroke} fillOpacity="0.22" r="2.5" stroke={stroke} strokeWidth="1.5" />
      <Circle cx="18" cy="17.5" fill={stroke} fillOpacity="0.22" r="2.5" stroke={stroke} strokeWidth="1.5" />
      <Path d="M10.7 7.7L7.3 15.3M13.3 7.7L16.7 15.3M8.5 17.5H15.5" stroke={stroke} strokeLinecap="round" strokeWidth="1.5" />
    </Svg>
  );
}

export function FinanceIcon({ size = 20, color = colors.muted, active = false }: MobileIconProps) {
  const stroke = active ? colors.primaryBright : color;
  return (
    <Svg fill="none" height={size} viewBox="0 0 24 24" width={size}>
      <Rect fill={stroke} fillOpacity={active ? "0.22" : "0.08"} height="14" rx="3" stroke={stroke} strokeWidth="1.6" width="18" x="3" y="5" />
      <Path d="M3 10H21" stroke={stroke} strokeWidth="1.5" />
      <Circle cx="16.5" cy="14.5" fill={colors.accent} fillOpacity="0.55" r="1.8" stroke={stroke} strokeWidth="1.2" />
    </Svg>
  );
}

export function ProductivityIcon({ size = 20, color = colors.muted, active = false }: MobileIconProps) {
  const stroke = active ? colors.primaryBright : color;
  return (
    <Svg fill="none" height={size} viewBox="0 0 24 24" width={size}>
      <Rect fill={stroke} fillOpacity={active ? "0.2" : "0.08"} height="18" rx="4" stroke={stroke} strokeWidth="1.6" width="18" x="3" y="3" />
      <Path d="M7.5 10L9.5 12L13 8.5" stroke={colors.accent} strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.7" />
      <Path d="M14.5 10.5H17M7.5 15.5H16.5" stroke={stroke} strokeLinecap="round" strokeWidth="1.5" />
    </Svg>
  );
}
