import type { CSSProperties } from "react";

// Inline CSS custom properties, like { "--i": 2 }, typed for React's style prop.
export const cssVars = (vars: Record<`--${string}`, string | number>): CSSProperties => vars as CSSProperties;
