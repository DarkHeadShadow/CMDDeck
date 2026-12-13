import { Localized, useI18n } from "../i18n";
import type { SheetEntry } from "../types";
import { EffectBadges, ForensicBadge, PlatformBadge, StatusBadge } from "./Badges";
import { CommandLine } from "./CopyButton";
import { FavoriteButton } from "./UserBits";

type OpenHandler = (variantId: string, opener: HTMLElement) => void;

/** Egy sheet-bejegyzés kártyája: név, platformok, egysoros leírás, szintaxis,
 *  kiemelt kapcsolók, 1–3 példa hatás- és forenzikus jelvénnyel, verzió és állapot. */
export function EntryCard({ entry, onOpen, onChanged }: { entry: SheetEntry; onOpen: OpenHandler; onChanged?: () => void }) {
  const { t, pick } = useI18n();
  const dangerous = entry.effects.some((e) => ["state_change", "elevated", "data_loss", "sensitive"].includes(e));
  return (
    <article className={`entry ${dangerous ? "entry-danger" : ""}`} aria-labelledby={`entry-${entry.variant_id}`}>
      <header className="entry-head">
        <h3 id={`entry-${entry.variant_id}`}>
          <button type="button" className="entry-open" onClick={(e) => onOpen(entry.variant_id, e.currentTarget)}>
            {entry.name}
          </button>
          <FavoriteButton toolId={entry.tool_id} name={entry.name} active={entry.favorite} onChanged={onChanged} />
        </h3>
        <div className="row">
          {entry.platforms.map((p) => <PlatformBadge key={p} platform={p} />)}
          <StatusBadge status={entry.status} detail={entry.status_detail} />
          <ForensicBadge value={entry.forensic} />
        </div>
      </header>
      <Localized as="p" className="entry-summary" hu={entry.summary_hu} en={entry.summary_en} />
      <code className="syntax">{pick(entry.syntax, entry.syntax_en)}</code>
      {entry.key_options.length > 0 && (
        <table className="key-options">
          <caption className="visually-hidden">{t("entry.keyOptions")}</caption>
          <tbody>
            {entry.key_options.slice(0, 8).map((option) => (
              <tr key={option.flag}>
                <th scope="row"><code>{option.flag}</code></th>
                <Localized as="td" hu={option.hu} en={option.en} />
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {entry.examples.map((example) => (
        <div key={example.command} className="entry-example">
          <CommandLine command={example.command} />
          <div className="row">
            <Localized className="muted" hu={example.desc_hu} en={example.desc_en} />
            <EffectBadges effects={example.effects} />
          </div>
        </div>
      ))}
      {entry.version && <p className="muted small">{t("entry.version", { version: entry.version })}</p>}
    </article>
  );
}

export function EntryGrid({ entries, onOpen, onChanged }: { entries: SheetEntry[]; onOpen: OpenHandler; onChanged?: () => void }) {
  return (
    <div className="entries">
      {entries.map((entry) => <EntryCard key={entry.variant_id} entry={entry} onOpen={onOpen} onChanged={onChanged} />)}
    </div>
  );
}
