// Kódértékek (állapot, eredet, hatás …) feliratai a választott nyelven. A szövegek az
// i18n szótárakban vannak; itt csak a kulcsképzés és a nem szöveges jellemzők (ikon,
// veszélyesség) maradtak.

import { hu, type MessageKey } from "./i18n/hu";
import type { Effect, Platform } from "./types";

export const PLATFORMS: Platform[] = ["linux", "debian", "ubuntu", "kali", "windows"];

/** Hatásjelvények: ikon + szöveg (a szín sosem egyedüli jelzés). `danger`: piros. */
export const EFFECT_STYLE: Record<Effect, { icon: string; danger: boolean }> = {
  read: { icon: "👁", danger: false },
  file_write: { icon: "✎", danger: false },
  state_change: { icon: "⚙", danger: true },
  network_send: { icon: "📡", danger: false },
  elevated: { icon: "🛡", danger: true },
  data_loss: { icon: "⚠", danger: true },
  sensitive: { icon: "🔒", danger: true },
};

export type LabelGroup =
  | "platform" | "status" | "origin" | "srcstatus" | "srckind" | "effect" | "forensic" | "review" | "dataset"
  | "color";

/** Szótárkulcs egy kódértékhez; ismeretlen értéknél null (ilyenkor a nyers értéket mutatjuk). */
export function labelKey(group: LabelGroup, value: string): MessageKey | null {
  const key = `${group}.${value}`;
  return key in hu ? (key as MessageKey) : null;
}

/** Felirat a t() függvénnyel; ismeretlen kódértéknél maga az érték. */
export function codeLabel(t: (key: MessageKey) => string, group: LabelGroup, value: string): string {
  const key = labelKey(group, value);
  return key ? t(key) : value;
}
