"use client";

import { useEffect, useState } from "react";
import UseAnimations, { type Animation, type Interaction } from "react-useanimations";
import alertTriangle from "react-useanimations/lib/alertTriangle";
import checkmark from "react-useanimations/lib/checkmark";
import chevronDown from "react-useanimations/lib/chevronDown";
import copy from "react-useanimations/lib/copy";
import download from "react-useanimations/lib/download";
import loading from "react-useanimations/lib/loading";
import menu2 from "react-useanimations/lib/menu2";
import notification3 from "react-useanimations/lib/notification3";
import refresh from "react-useanimations/lib/refresh";
import trash2 from "react-useanimations/lib/trash2";

export type AnimatedIconName =
  | "menu"
  | "notification"
  | "chevronDown"
  | "loading"
  | "download"
  | "trash"
  | "copy"
  | "checkmark"
  | "alert"
  | "refresh";

const ICON_MAP: Record<AnimatedIconName, Animation> = {
  menu: menu2,
  notification: notification3,
  chevronDown,
  loading,
  download,
  trash: trash2,
  copy,
  checkmark,
  alert: alertTriangle,
  refresh,
};

const DEFAULT_HOVER_ICONS = new Set<AnimatedIconName>([
  "download",
  "trash",
  "copy",
  "refresh",
  "chevronDown",
  "notification",
]);

type Props = {
  name: AnimatedIconName;
  size?: number;
  reverse?: boolean;
  loop?: boolean;
  autoplay?: boolean;
  interaction?: Interaction;
  playOnHover?: boolean;
  rotated?: boolean;
  className?: string;
  strokeColor?: string;
};

/** SSR-safe wrapper around react-useanimations with theme colors and reliable hover/loop playback. */
export function AnimatedIcon({
  name,
  size = 16,
  reverse,
  loop = false,
  autoplay,
  interaction,
  playOnHover,
  rotated = false,
  className = "",
  strokeColor = "currentColor",
}: Props) {
  const [mounted, setMounted] = useState(false);
  const [playCount, setPlayCount] = useState(0);

  useEffect(() => {
    setMounted(true);
  }, []);

  const classes = [
    "animated-icon",
    rotated ? "rotated" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  if (!mounted) {
    return <span className={classes} style={{ width: size, height: size }} aria-hidden="true" />;
  }

  const effectiveLoop = loop || name === "loading";
  const effectiveAutoplay = autoplay ?? effectiveLoop;
  const hoverEnabled = !effectiveLoop && (playOnHover ?? DEFAULT_HOVER_ICONS.has(name));
  const resolvedInteraction: Interaction | undefined =
    interaction ??
    (effectiveLoop
      ? "loop"
      : reverse !== undefined
        ? "click-toggle"
        : hoverEnabled
          ? "hover-replay"
          : undefined);

  return (
    <span
      className={classes}
      aria-hidden="true"
      onMouseEnter={hoverEnabled ? () => setPlayCount(c => c + 1) : undefined}
    >
      <UseAnimations
        key={hoverEnabled ? `${name}-${playCount}` : name}
        animation={ICON_MAP[name]}
        size={size}
        active={reverse}
        loop={effectiveLoop}
        autoplay={effectiveAutoplay || playCount > 0}
        interaction={resolvedInteraction}
        strokeColor={strokeColor}
        fillColor={strokeColor}
        style={{ display: "inline-flex", alignItems: "center", justifyContent: "center" }}
      />
    </span>
  );
}
