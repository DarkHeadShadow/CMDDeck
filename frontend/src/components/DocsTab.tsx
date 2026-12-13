import { useEffect, useState } from "react";
import { api } from "../api";
import { translate, useI18n, type Lang, type MessageKey } from "../i18n";
import { codeLabel } from "../labels";
import type { DiffResult, SourceDocument, SourceMeta, SourceSection, VariantSheet } from "../types";

/** Szakaszhorgony az eredeti dokumentumban (a magyar szövegből ide lehet ugrani). */
export const sectionAnchor = (name: string) => `orig-${name.replace(/\s+/g, "-")}`;

/** Ugrási cél: szakasznév, és ha megadott, a forrás is (különben a megnyitott). */
export interface DocsFocus {
  section: string | null;
  sourceId: number | null;
}

/** Magyar tartalom egy darabja a párhuzamos nézetben. */
export interface HuItem {
  label: string;
  text: string;
  /** A szöveg tényleges nyelve (a magyarázatok csak magyarul vannak meg). */
  lang?: Lang;
}

export interface AlignedRow {
  section: SourceSection;
  hu: HuItem[];
}

// Melyik magyar rész melyik eredeti szakaszhoz tartozik, elsőbbségi sorrendben
// (man / Get-Help / --help / CMD /? szakasznevek). Az első létező szakasz nyer.
export const HU_TARGETS: Record<string, string[]> = {
  overview: ["DESCRIPTION", "NAME", "PREAMBLE"],
  syntax: ["SYNOPSIS", "SYNTAX", "USAGE", "PREAMBLE"],
  options: ["OPTIONS", "PARAMETERS", "PARAMETER LIST", "PREAMBLE"],
  outputs: ["OUTPUTS", "DESCRIPTION"],
  errors: ["EXIT STATUS", "DIAGNOSTICS", "ERRORS", "NOTES", "REMARKS"],
};


/** Szakaszhoz igazított párosítás: minden eredeti szakasz mellé az oda tartozó magyar
 *  szöveg; amit nem lehet szakaszhoz kötni, az „unmatched” listába kerül, így semmi
 *  sem vész el. Tiszta függvény, a felülettől függetlenül tesztelhető. */
export function alignSections(doc: SourceDocument, sheet: VariantSheet, lang: Lang = "hu"): { rows: AlignedRow[]; unmatched: HuItem[] } {
  const names = new Set(doc.sections.map((s) => s.name));
  const target = (key: string) => HU_TARGETS[key]?.find((name) => names.has(name)) ?? null;
  const bySection = new Map<string, HuItem[]>();
  const unmatched: HuItem[] = [];
  const place = (section: string | null, item: HuItem) => {
    if (section && names.has(section)) bySection.set(section, [...(bySection.get(section) ?? []), item]);
    else unmatched.push(item);
  };

  for (const tab of ["overview", "outputs", "errors"] as const) {
    for (const e of sheet.explanations[tab] ?? []) place(target(tab), { label: translate(lang, `tab.${tab}` as MessageKey), text: e.text, lang: "hu" });
  }
  place(target("syntax"), { label: translate(lang, "ds.syntaxCatalog"), text: lang === "en" ? sheet.variant.syntax_en || sheet.variant.syntax : sheet.variant.syntax });
  // Kiemelt kapcsolók: ha a megnyitott dokumentum a kapcsolóforrás, a kapcsoló saját
  // szakaszához kerülnek; különben az általános kapcsolószakaszhoz.
  const ownSource = doc.id === sheet.options_source_id;
  for (const row of sheet.option_rows.filter((r) => r.key)) {
    place(ownSource && row.section ? row.section : target("options"), {
      label: row.flag,
      text: lang === "en" ? row.text_en || row.hu : row.hu || row.text_en,
      lang: lang === "en" && !row.text_en ? "hu" : lang,
    });
  }
  return { rows: doc.sections.map((section) => ({ section, hu: bySection.get(section.name) ?? [] })), unmatched };
}

/** Dokumentáció fül: az eredeti súgó változatlanul, forrásonként, a magyar
 *  magyarázattal szakaszonként egymás mellett; két forrás soronként összevethető. */
export function DocsTab({ sheet, focus }: { sheet: VariantSheet; focus: DocsFocus | null }) {
  const { t, lang } = useI18n();
  const [sourceId, setSourceId] = useState<number | null>(focus?.sourceId ?? sheet.primary_source_id);
  const [compareId, setCompareId] = useState<number | null>(null);
  const [doc, setDoc] = useState<SourceDocument | null>(null);
  const [diff, setDiff] = useState<DiffResult | null>(null);

  useEffect(() => {
    if (focus?.sourceId) { setSourceId(focus.sourceId); setCompareId(null); }
  }, [focus]);

  useEffect(() => {
    if (sourceId === null) return;
    api.source(sourceId).then(setDoc);
  }, [sourceId]);

  useEffect(() => {
    if (sourceId === null || compareId === null) { setDiff(null); return; }
    api.diff(sourceId, compareId).then(setDiff);
  }, [sourceId, compareId]);

  // Ugrás a kért eredeti szakaszra, amint a megfelelő dokumentum betöltődött.
  useEffect(() => {
    if (doc && focus?.section && (!focus.sourceId || focus.sourceId === doc.id)) {
      document.getElementById(sectionAnchor(focus.section))?.scrollIntoView?.({ block: "start" });
    }
  }, [doc, focus]);

  if (!sheet.sources.length) {
    return <p className="muted">{t("docs.none")}</p>;
  }
  const aligned = doc ? alignSections(doc, sheet, lang) : null;

  return (
    <div className="docs">
      <ul className="source-list">
        {sheet.sources.map((source) => (
          <SourceItem key={source.id} source={source} selected={source.id === sourceId}
                      comparing={source.id === compareId}
                      onOpen={() => { setSourceId(source.id); setCompareId(null); }}
                      onCompare={source.id !== sourceId ? () => setCompareId(source.id) : undefined}
                      onShowChange={source.change?.old_source_id
                        ? () => { setSourceId(source.change!.old_source_id); setCompareId(source.id); }
                        : undefined} />
        ))}
      </ul>
      {diff ? (
        <DiffView diff={diff} />
      ) : aligned && doc && (
        <div className="aligned" lang={doc.lang}>
          <div className="aligned-head" aria-hidden="true">
            <span>{t("docs.huColumn")}</span>
            <span>{t("docs.origColumn", { kind: codeLabel(t, "srckind", doc.kind) })}</span>
          </div>
          {aligned.unmatched.length > 0 && (
            <section className="aligned-row" aria-label={t("docs.unmatched")}>
              <div className="aligned-hu" lang={lang}><HuList items={aligned.unmatched} /></div>
              <div className="aligned-orig muted small">{t("docs.noOrigSection")}</div>
            </section>
          )}
          {aligned.rows.map(({ section, hu }) => (
            <section key={section.ord} id={sectionAnchor(section.name)} className="aligned-row"
                     aria-label={t("docs.section", { name: section.name })}>
              <div className="aligned-hu" lang={lang}>
                {hu.length ? <HuList items={hu} /> : <span className="muted small">–</span>}
              </div>
              <div className="aligned-orig">
                <h5>{section.name === "PREAMBLE" ? t("docs.preamble") : section.name}</h5>
                {/* Szöveg-csomópontként jelenik meg: a súgóban lévő HTML nem értelmeződik. */}
                <pre className="source-text">{section.text}</pre>
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}

function HuList({ items }: { items: HuItem[] }) {
  const { t } = useI18n();
  return (
    <dl className="hu-list">
      {items.map((item, i) => (
        <div key={i}>
          <dt>{item.label}</dt>
          <dd lang={item.lang}>{item.text || <span className="muted">{t("common.noHuText")}</span>}</dd>
        </div>
      ))}
    </dl>
  );
}

function SourceItem({ source, selected, comparing, onOpen, onCompare, onShowChange }: {
  source: SourceMeta; selected: boolean; comparing: boolean; onOpen: () => void;
  onCompare?: () => void; onShowChange?: () => void;
}) {
  const { t } = useI18n();
  return (
    <li className="source-item" aria-current={selected ? "true" : undefined}>
      <div className="row">
        <strong>{codeLabel(t, "srckind", source.kind)}</strong>
        <span className={`badge badge-origin-${source.origin}`}>
          {codeLabel(t, "origin", source.origin)}{source.origin === "imported" && source.origin_label ? ` · ${source.origin_label}` : ""}
        </span>
        {source.verified_locally && <span className="badge badge-status-verified_local">{t("docs.verifiedLocal")}</span>}
        <span className={`badge ${source.status === "ok" ? "badge-effect" : "badge-warn"}`}>
          {codeLabel(t, "srcstatus", source.status)}
        </span>
        {source.runtime && <span className="badge badge-platform">{source.runtime}</span>}
        {source.program_version && <span className="badge badge-platform">v{source.program_version}</span>}
        {source.change && (
          <span className="badge badge-status-recheck">{t("docs.changedOn", { date: source.change.detected_at.slice(0, 10) })}</span>
        )}
      </div>
      <p className="muted small">
        <code>{source.command}</code> · {t("docs.meta", {
          collected: source.collected_at_utc, encoding: source.encoding, size: source.size_bytes,
          sha: source.sha256.slice(0, 12), license: source.license,
        })}
      </p>
      <div className="row">
        <button type="button" className="btn" aria-pressed={selected && !comparing} onClick={onOpen}>{t("docs.open")}</button>
        {onCompare && (
          <button type="button" className="btn" aria-pressed={comparing} onClick={onCompare}>{t("docs.compare")}</button>
        )}
        {onShowChange && <button type="button" className="btn" onClick={onShowChange}>{t("docs.whatChanged")}</button>}
      </div>
    </li>
  );
}

export function DiffView({ diff }: { diff: DiffResult }) {
  const { t } = useI18n();
  const prefix = { same: "  ", added: "+ ", removed: "- " } as const;
  return (
    <section aria-label={t("docs.diffLabel")}>
      <p className="muted">
        {diff.changed_lines ? t("docs.diffLines", { n: diff.changed_lines }) : t("docs.diffSame")}
      </p>
      <pre className="source-text diff">
        {diff.lines.map((line, i) => <div key={i} className={`diff-${line.op}`}>{prefix[line.op] + line.text}</div>)}
      </pre>
    </section>
  );
}
