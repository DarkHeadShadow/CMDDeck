import { CategoryIcon } from "../brand";
import { useCanEdit } from "../session";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { api, errorText } from "../api";
import { Localized, useI18n, type MessageKey } from "../i18n";
import { codeLabel } from "../labels";
import type { Category, Example, ExampleForm, Explanation, SourceDocument, VariantSheet } from "../types";
import { EffectBadges, ForensicBadge, PlatformBadge, StatusBadge, VerifiedBadge } from "./Badges";
import { Composer } from "./Composer";
import { CommandLine } from "./CopyButton";
import { AiDraftBox, AiTextBadge, isAiText, VersionsSection } from "./AiBits";
import { DocsTab, type DocsFocus } from "./DocsTab";
import { MineTab } from "./MineTab";
import { EMPTY_EXAMPLE, ExampleFields, FavoriteButton } from "./UserBits";

export const TABS = [
  { id: "overview", icon: "🟢", color: "green" },
  { id: "syntax", icon: "🔵", color: "blue" },
  { id: "options", icon: "🟡", color: "yellow" },
  { id: "examples", icon: "🟣", color: "purple" },
  { id: "outputs", icon: "🟠", color: "orange" },
  { id: "errors", icon: "🔴", color: "red" },
  { id: "docs", icon: "⚪", color: "white" },
  { id: "notes", icon: "⭐", color: "white" },
] as const;
export type TabId = (typeof TABS)[number]["id"];
export const tabLabelKey = (id: TabId) => `tab.${id}` as MessageKey;

// A magyar szakaszhoz tartozó eredeti szakaszcímek, az ugráshoz (man / --help / Get-Help).
const ORIGINAL_SECTIONS: Record<string, string[]> = {
  syntax: ["SYNOPSIS", "SYNTAX", "PREAMBLE"],
  outputs: ["OUTPUTS", "DESCRIPTION"],
  errors: ["EXIT STATUS", "DIAGNOSTICS", "REMARKS"],
  overview: ["DESCRIPTION", "NAME"],
};

interface Props {
  sheet: VariantSheet;
  onOpenVariant: (variantId: string) => void;
  onClose: () => void;
  /** A kategóriafa (a saját kategóriába soroláshoz). */
  tree?: Category[];
  /** Saját tartalom változott (kedvenc, jegyzet, példa): az adatlap és a sheet frissül. */
  onChanged?: () => void;
  /** Saját program szerkesztése. */
  onEdit?: (toolId: string) => void;
}

/** Egységes, 8 fülű programadatlap (terv 4. fejezet). */
export function Datasheet({ sheet, onOpenVariant, onClose, tree = [], onChanged = () => {}, onEdit }: Props) {
  const canEdit = useCanEdit();
  const { t } = useI18n();
  const [tab, setTab] = useState<TabId>("overview");
  const [focus, setFocus] = useState<DocsFocus | null>(null);
  const [primary, setPrimary] = useState<SourceDocument | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  // Másik parancs megnyitásakor alaphelyzet. Ugyanannak a frissítésekor (pl. jegyzet vagy
  // saját példa mentése után) a választott fül és a fókusz marad.
  useEffect(() => {
    setTab("overview");
    headingRef.current?.focus(); // megnyitáskor a fókusz az adatlapra kerül
  }, [sheet.variant.id]);
  useEffect(() => {
    if (sheet.primary_source_id !== null) api.source(sheet.primary_source_id).then(setPrimary);
    else setPrimary(null);
  }, [sheet.primary_source_id]);

  const jumpToOriginal = (section: string) => {
    const names = ORIGINAL_SECTIONS[section] ?? [];
    setFocus({ section: primary?.sections.find((s) => names.includes(s.name))?.name ?? null, sourceId: null });
    setTab("docs");
  };
  // Pontos ugrás: adott forrás adott szakaszára (pl. a kapcsoló sorához tartozó szakasz).
  const jumpTo = (target: DocsFocus) => { setFocus(target); setTab("docs"); };

  // Billentyűzetes fülváltás (WAI-ARIA tabs minta): nyilak, Home, End.
  const onTabKey = (event: KeyboardEvent) => {
    const index = TABS.findIndex((x) => x.id === tab);
    const next = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: TABS.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const target = TABS[(next + TABS.length) % TABS.length];
    setTab(target.id);
    tabRefs.current[target.id]?.focus();
  };

  return (
    <section className="datasheet" aria-labelledby="datasheet-title"
             onKeyDown={(e) => { if (e.key === "Escape") onClose(); }}>
      <header className="datasheet-head">
        <h2 id="datasheet-title" ref={headingRef} tabIndex={-1}>{sheet.tool.name}</h2>
        <FavoriteButton toolId={sheet.tool.id} name={sheet.tool.name} active={sheet.favorite} onChanged={onChanged} />
        {sheet.tool.origin === "user" && onEdit && canEdit && (
          <button type="button" className="btn" onClick={() => onEdit(sheet.tool.id)}>{t("ds.editTool")}</button>
        )}
        <button type="button" className="btn" onClick={onClose} aria-label={t("sheet.close")}>✕</button>
      </header>
      <div className="row">
        {sheet.platforms.map((p) => <PlatformBadge key={p} platform={p} />)}
        <StatusBadge status={sheet.status} detail={sheet.status_detail} />
        {sheet.version && <span className="badge badge-platform" title={t("ds.catalogVersion")}>{sheet.version}</span>}
        {sheet.local_version && (
          <span className="badge badge-status-verified_local" title={t("ds.localVersionTitle")}>
            {t("ds.localVersion", { version: sheet.local_version })}
          </span>
        )}
        <span className="badge badge-platform">{sheet.variant.shell}</span>
      </div>

      <div role="tablist" aria-label={t("sheet.tabs")} className="tabs" onKeyDown={onTabKey}>
        {TABS.map((x) => (
          <button key={x.id} type="button" role="tab" id={`tab-${x.id}`} aria-controls="tabpanel"
                  aria-selected={tab === x.id} tabIndex={tab === x.id ? 0 : -1}
                  className={`tab tab-${x.color}`} ref={(el) => { tabRefs.current[x.id] = el; }}
                  onClick={() => setTab(x.id)}>
            <span aria-hidden="true">{x.icon}</span> {t(tabLabelKey(x.id))}
          </button>
        ))}
      </div>

      <div role="tabpanel" id="tabpanel" aria-labelledby={`tab-${tab}`} className={`tabpanel tabpanel-${tab}`}>
        {tab === "overview" && <Overview sheet={sheet} onOpenVariant={onOpenVariant} onJump={jumpToOriginal} onChanged={onChanged} />}
        {tab === "syntax" && <Syntax sheet={sheet} primary={primary} onJump={jumpToOriginal} />}
        {tab === "options" && <Options sheet={sheet} onJump={jumpTo} />}
        {tab === "examples" && <Examples sheet={sheet} onChanged={onChanged} />}
        {tab === "outputs" && <ExplanationList items={sheet.explanations.outputs} onJump={() => jumpToOriginal("outputs")} onChanged={onChanged} />}
        {tab === "errors" && <Errors sheet={sheet} onJump={() => jumpToOriginal("errors")} onChanged={onChanged} />}
        {canEdit && (tab === "overview" || tab === "outputs" || tab === "errors") && (
          <AiDraftBox variantId={sheet.variant.id} tab={tab} onApproved={onChanged} />
        )}
        {tab === "docs" && <><DocsTab sheet={sheet} focus={focus} /><VersionsSection variantId={sheet.variant.id} /></>}
        {tab === "notes" && <MineTab sheet={sheet} tree={tree} onChanged={onChanged} />}
      </div>
    </section>
  );
}

function Overview({ sheet, onOpenVariant, onJump, onChanged }: { sheet: VariantSheet; onOpenVariant: (id: string) => void; onJump: (s: string) => void; onChanged?: () => void }) {
  const { t, pick } = useI18n();
  return (
    <>
      <Localized as="p" className="lead" hu={sheet.tool.summary_hu} en={sheet.tool.summary_en} />
      <ExplanationList items={sheet.explanations.overview} onJump={() => onJump("overview")} onChanged={onChanged} />
      <dl className="facts">
        <dt>{t("ds.category")}</dt>
        <dd>{sheet.categories.map((c) => (
          <span key={c.id} className={`badge color-${c.color}`}><CategoryIcon id={c.id} fallback={c.icon} /> {pick(c.name_hu, c.name_en)}</span>
        ))}</dd>
        {sheet.variant.package && (<><dt>{t("ds.package")}</dt><dd><code>{sheet.variant.package}</code></dd></>)}
        {sheet.variant.module_name && (<><dt>{t("ds.module")}</dt><dd><code>{sheet.variant.module_name}</code></dd></>)}
        {/* Az álnevek főleg magyar keresőszavak: angol felületen így is jelöljük őket. */}
        {sheet.tool.aliases.length > 0 && (<><dt>{t("ds.aliasesHu")}</dt><dd lang="hu">{sheet.tool.aliases.join(", ")}</dd></>)}
      </dl>
      <Versions sheet={sheet} />
      {sheet.equivalents.length > 0 && (
        <>
          <h4>{t(sheet.variant.os === "linux" ? "ds.windowsEquivalent" : "ds.linuxEquivalent")}</h4>
          <ul className="links">
            {sheet.equivalents.map((eq) => (
              <li key={eq.variant_id}>
                <button type="button" className="link" onClick={() => onOpenVariant(eq.variant_id)}>{eq.name}</button>
                {(eq.note_hu || eq.note_en) && <> – <Localized className="muted" hu={eq.note_hu} en={eq.note_en} /></>}
              </li>
            ))}
          </ul>
        </>
      )}
      {sheet.other_variants.length > 0 && (
        <p className="muted">{t("ds.otherPlatforms")} {sheet.other_variants.map((v) => (
          <button key={v.id} type="button" className="link" onClick={() => onOpenVariant(v.id)}>
            {codeLabel(t, "platform", v.distro ?? v.os)}
          </button>
        ))}</p>
      )}
    </>
  );
}

function Syntax({ sheet, primary, onJump }: { sheet: VariantSheet; primary: SourceDocument | null; onJump: (s: string) => void }) {
  const { t, pick } = useI18n();
  // Elsőként a forrásból kinyert szintaxis (SYNOPSIS / SYNTAX / Usage / CMD fejsor);
  // ha az elemző nem talál ilyet, a régi szakasznév szerinti tartalék.
  const extracted = sheet.source_syntax;
  const fallback = primary?.sections.find((s) => ORIGINAL_SECTIONS.syntax.includes(s.name));
  const shown = extracted ? { section: extracted.section, text: extracted.text }
    : fallback ? { section: fallback.name, text: fallback.text } : null;
  return (
    <>
      <h4>{t("ds.syntaxCatalog")}</h4>
      <CommandLine command={pick(sheet.variant.syntax, sheet.variant.syntax_en)} />
      {shown && (
        <>
          {/* Az eredeti dokumentum mindig a saját nyelvén jelenik meg. */}
          <h4>{t("ds.original", { section: shown.section === "PREAMBLE" ? "Usage" : shown.section })}</h4>
          <pre className="source-text" lang="en">{shown.text}</pre>
          <button type="button" className="btn" onClick={() => onJump("syntax")}>{t("ds.jumpOriginal")}</button>
        </>
      )}
    </>
  );
}

/** Verziók és források: melyik súgó, milyen futtatókörnyezetben és programverzióval. */
function Versions({ sheet }: { sheet: VariantSheet }) {
  const { t } = useI18n();
  if (!sheet.sources.length) return null;
  return (
    <>
      <h4>{t("ds.versions")}</h4>
      <table className="options-table versions-table">
        <thead><tr>
          <th>{t("ds.colSource")}</th><th>{t("ds.colRuntime")}</th><th>{t("ds.colProgramVersion")}</th>
          <th>{t("ds.colOrigin")}</th><th>{t("ds.colCollected")}</th>
        </tr></thead>
        <tbody>
          {sheet.sources.map((s) => (
            <tr key={s.id}>
              <td>{codeLabel(t, "srckind", s.kind)}{s.change && <span className="badge badge-warn"> {t("ds.changed")}</span>}</td>
              <td>{s.runtime || "–"}</td>
              <td>{s.program_version ?? "–"}</td>
              <td>{codeLabel(t, "origin", s.origin)}{s.origin === "imported" && s.origin_label ? ` · ${s.origin_label}` : ""}
                {s.verified_locally ? t("ds.local") : ""}</td>
              <td>{s.collected_at_utc.replace("T", " ").slice(0, 19)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

/** Kapcsolók: magyarázat (a választott nyelven) és mellette az eredeti angol leírás, a
 *  helyi igazolással. A párosítást és az igazolást a szerver végzi (kis- és nagybetű-
 *  érzékenyen Linuxon, érzéketlenül CMD-ben és PowerShellben). */
function Options({ sheet, onJump }: { sheet: VariantSheet; onJump: (target: DocsFocus) => void }) {
  const { t } = useI18n();
  if (!sheet.option_rows.length) return <p className="muted">{t("ds.noOptions")}</p>;
  return (
    <>
      <p className="muted small">
        {sheet.verification.local_sources.length
          ? t("ds.verifiedFrom", { n: sheet.verification.local_sources.length })
          : t("ds.notVerified")}
      </p>
      <table className="options-table">
        <thead><tr>
          <th>{t("ds.colOption")}</th><th>{t("ds.colExplanation")}</th>
          <th>{t("ds.colOriginalEn")}</th><th>{t("ds.colLocal")}</th>
        </tr></thead>
        <tbody>
          {sheet.option_rows.map((row) => (
            <tr key={`${row.key ? "k" : "s"}-${row.flag}`} className={row.key ? "option-key" : undefined}>
              <td><code>{row.flag}</code>{!row.key && row.value_type && <> <i>{row.value_type}</i></>}</td>
              {row.hu || row.text_en
                ? <Localized as="td" hu={row.hu} en={row.text_en} />
                : <td className="muted">{t("common.noHuText")}</td>}
              <td lang="en">
                {row.en}
                {row.section && sheet.options_source_id !== null && (
                  <> <button type="button" className="link small"
                             onClick={() => onJump({ section: row.section, sourceId: sheet.options_source_id })}>
                    {t("ds.originalLink")}</button></>
                )}
              </td>
              <td><VerifiedBadge verified={row.verified} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function Examples({ sheet, onChanged }: { sheet: VariantSheet; onChanged: () => void }) {
  const { t, pick, lang } = useI18n();
  // Saját példa szerkesztése: null = nincs nyitott űrlap, "new" = új, szám = a példa azonosítója.
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const canEdit = useCanEdit();
  const [form, setForm] = useState<ExampleForm>(EMPTY_EXAMPLE);
  const [error, setError] = useState("");
  // tldr-forrásmegjelölés adathalmazonként egyszer, a példák alatt (CC BY 4.0).
  const tldrLabels = [...new Set(sheet.examples.filter(isTldr).map((e) => e.origin_label))];
  const open = (target: number | "new", initial: ExampleForm) => { setForm(initial); setEditing(target); setError(""); };
  const run = async (action: () => Promise<unknown>) => {
    setError("");
    try { await action(); setEditing(null); onChanged(); } catch (e) { setError(errorText(e, lang)); }
  };
  const editor = (
    <form className="user-form" aria-label={t("ex.ownTitle")} onSubmit={(e) => {
      e.preventDefault();
      run(() => (editing === "new" ? api.addExample(sheet.variant.id, form) : api.updateExample(editing as number, form)));
    }}>
      <h4>{t("ex.ownTitle")}</h4>
      <ExampleFields value={form} onChange={setForm} />
      {error && <p role="alert" className="error">{error}</p>}
      <div className="row">
        <button type="submit" className="btn btn-primary btn-small" disabled={!form.command.trim()}>{t("common.save")}</button>
        <button type="button" className="btn btn-small" onClick={() => setEditing(null)}>{t("common.cancel")}</button>
      </div>
    </form>
  );
  return (
    <>
      {!sheet.examples.length && !sheet.composers.length && <p className="muted">{t("ds.noExamples")}</p>}
      {sheet.examples.map((example) => editing === example.id ? <div key={example.id}>{editor}</div> : (
        <div key={`${example.origin_label}-${example.id}`} className={`example ${example.origin === "user" ? "example-user" : ""}`}>
          <Localized as="p" hu={example.desc_hu} en={example.desc_en} />
          <CommandLine command={example.command} />
          <div className="row">
            <EffectBadges effects={example.effects} />
            <ForensicBadge value={example.forensic} />
            <span className={`badge ${example.review_status === "tested" ? "badge-effect" : "badge-warn"}`}
                  title={pick(example.tested_note_hu, example.tested_note_en) || undefined}>
              {codeLabel(t, "review", example.review_status)}
            </span>
            {isTldr(example) && <span className="badge badge-origin-imported">tldr · CC BY 4.0</span>}
            {example.origin === "user" && (
              <>
                <span className="badge badge-origin-user">{codeLabel(t, "origin", "user")}</span>
                {canEdit && <>
                <button type="button" className="btn btn-small" onClick={() => open(example.id, {
                  command: example.command, desc_hu: example.desc_hu, desc_en: example.desc_en ?? "",
                  effects: example.effects, forensic: example.forensic,
                })}>{t("common.edit")}</button>
                <button type="button" className="btn btn-small btn-danger" onClick={() =>
                  window.confirm(t("ex.confirmDelete")) && run(() => api.deleteExample(example.id))}>
                  {t("common.delete")}
                </button>
                </>}
              </>
            )}
          </div>
          {(example.tested_note_hu || example.tested_note_en) && (
            <p className="muted small">{t("ds.testedOn", { note: pick(example.tested_note_hu, example.tested_note_en) })}</p>
          )}
          {(example.expected_hu || example.expected_en) && (
            <p className="muted small">{t("ds.expected", { text: pick(example.expected_hu, example.expected_en) })}</p>
          )}
        </div>
      ))}
      {!canEdit ? null : editing === "new" ? editor : (
        <button type="button" className="btn" onClick={() => open("new", { ...EMPTY_EXAMPLE })}>{t("ex.addOwn")}</button>
      )}
      {tldrLabels.map((label) => <p key={label} className="muted small">{t("ds.tldrAttribution", { label })}</p>)}
      {sheet.composers.map((c) => <Composer key={c.id} composerId={c.id} />)}
    </>
  );
}

const isTldr = (example: Example) => example.license === "CC-BY-4.0";
// A katalógus által írt magyarázatok szerzője az adatbázisban (catalog.py).
const CATALOG_AUTHOR = "CMDDeck katalógus";

function Errors({ sheet, onJump, onChanged }: { sheet: VariantSheet; onJump: () => void; onChanged?: () => void }) {
  const { t } = useI18n();
  const problems = sheet.sources.filter((s) => s.status !== "ok");
  return (
    <>
      <ExplanationList items={sheet.explanations.errors} onJump={onJump} onChanged={onChanged} />
      {problems.length > 0 && (
        <>
          <h4>{t("ds.sourceStates")}</h4>
          <ul>{problems.map((s) => (
            <li key={s.id}><code>{s.command}</code> – {codeLabel(t, "srcstatus", s.status)}</li>
          ))}</ul>
        </>
      )}
    </>
  );
}

/** Magyar magyarázatok (a katalógusban csak magyarul vannak; angol felületen „HU” jellel). */
function ExplanationList({ items, onJump, onChanged }: { items?: Explanation[]; onJump: () => void; onChanged?: () => void }) {
  const { t } = useI18n();
  if (!items?.length) return <p className="muted">{t("ds.noExplanation")}</p>;
  return (
    <>
      {items.map((item, i) => (
        <div key={i} className="explanation">
          <Localized as="p" hu={item.text} en={null} />
          <div className="row">
            {isAiText(item) ? <AiTextBadge item={item} onChanged={onChanged} /> : (
              <>
                <span className="badge badge-warn">{codeLabel(t, "review", item.review_status)}</span>
                <span className="muted small">{item.author === CATALOG_AUTHOR ? t("ds.authorCatalog") : item.author}</span>
              </>
            )}
            <button type="button" className="link small" onClick={onJump}>{t("ds.originalSection")}</button>
          </div>
        </div>
      ))}
    </>
  );
}
