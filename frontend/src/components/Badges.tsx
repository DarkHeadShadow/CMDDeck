import { BrandIcon, EFFECT_ICONS } from "../brand";
import { useI18n } from "../i18n";
import { codeLabel, EFFECT_STYLE } from "../labels";
import type { Effect, EntryStatus, Forensic, Verified } from "../types";

export function EffectBadge({ effect }: { effect: Effect }) {
  const { t } = useI18n();
  const style = EFFECT_STYLE[effect];
  return (
    <span className={`badge ${style.danger ? "badge-danger" : "badge-effect"}`}>
      <BrandIcon name={EFFECT_ICONS[effect]} /> {codeLabel(t, "effect", effect)}
    </span>
  );
}

/** Hatásjelvények. Üres lista = a hatás nincs besorolva (pl. tldr-ből importált példa):
 *  ezt külön jelezzük, hogy ne tűnjön ártalmatlannak. */
export function EffectBadges({ effects }: { effects: Effect[] }) {
  const { t } = useI18n();
  if (!effects.length) {
    return <span className="badge badge-warn" title={t("badge.effectsUnknownTitle")}>? {t("badge.effectsUnknown")}</span>;
  }
  return <>{effects.map((effect) => <EffectBadge key={effect} effect={effect} />)}</>;
}

// Ikon + szöveg: az állapot színtévesztéssel is felismerhető.
const STATUS_ICONS: Record<EntryStatus, string> = {
  recheck: "↻",
  verified_local: "✔",
  help_not_updated: "◐",
  not_installed: "∅",
  not_collectable: "⊘",
  imported: "⇣",
  user: "✎",
  catalog: "▣",
};

export function StatusBadge({ status, detail }: { status: EntryStatus; detail?: string | null }) {
  const { t } = useI18n();
  return (
    <span className={`badge badge-status-${status}`}>
      <span aria-hidden="true">{STATUS_ICONS[status]}</span> {codeLabel(t, "status", status)}
      {/* Importált forrásnál a forrásgép és verzió (terv: „importált (Kali, verzió)”). */}
      {status === "imported" && detail ? ` (${detail})` : ""}
    </span>
  );
}

export function PlatformBadge({ platform }: { platform: string }) {
  const { t } = useI18n();
  return <span className={`badge badge-platform badge-platform-${platform}`}>{codeLabel(t, "platform", platform)}</span>;
}

export function ForensicBadge({ value }: { value: Forensic | null }) {
  const { t } = useI18n();
  if (!value) return null;
  return (
    <span className={`badge ${value === "may_modify" ? "badge-danger" : "badge-forensic"}`}>
      <span aria-hidden="true">🔍</span> {codeLabel(t, "forensic", value)}
    </span>
  );
}

/** Helyi igazolás jelvénye: ikon + szöveg, a szín nem egyedüli jelzés. */
export function VerifiedBadge({ verified }: { verified: Verified | undefined }) {
  const { t } = useI18n();
  if (verified === true) return <span className="badge badge-status-verified_local">{t("badge.verified")}</span>;
  if (verified === false) return <span className="badge badge-warn">{t("badge.notInLocal")}</span>;
  return <span className="badge badge-status-catalog" title={t("badge.unverifiedTitle")}>{t("badge.unverified")}</span>;
}
