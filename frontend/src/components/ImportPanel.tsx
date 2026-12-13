import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import { useI18n, type MessageKey } from "../i18n";
import { codeLabel } from "../labels";
import type { Dataset, ImportPreview, ImportResult, TldrPreview } from "../types";
import { UserDataSection } from "./UserDataSection";

const MAX_FILE_BYTES = 64 * 1024 * 1024;
const STATE_KEYS: Record<string, MessageKey> = {
  new: "import.stateNew", changed: "import.stateChanged", unchanged: "import.stateUnchanged",
  skipped: "import.stateSkipped", examples: "import.stateExamples",
};

/** Import (terv 6.2/9 és M5): CMDDeck-csomag (pl. Kaliról) és tldr-pages kiadás.
 *  Mindkettő: fájl kiválasztása → szerveroldali ellenőrzés és előnézet → véglegesítés.
 *  Az importált forrás sosem „helyben ellenőrzött”. Lent az adathalmazok; az
 *  importáltak törölhetők. */
export function ImportPanel({ onImported }: { onImported: () => void }) {
  const { t, lang } = useI18n();
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [tldrPreview, setTldrPreview] = useState<TldrPreview | null>(null);
  const [release, setRelease] = useState("");
  const [result, setResult] = useState<ImportResult | null>(null);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const fail = (e: unknown) => setError(errorText(e, lang));
  const loadDatasets = () => api.datasets().then(setDatasets).catch(fail);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- egyszer, megnyitáskor
  useEffect(() => { loadDatasets(); }, []);

  const countsText = (counts: Record<string, number>) => Object.entries(counts)
    .map(([k, n]) => `${STATE_KEYS[k] ? t(STATE_KEYS[k]) : k}: ${n}`).join(", ");

  /** Közös lépés: fájlellenőrzés, előnézet kérése, hibakezelés. */
  const withFile = async (file: File | undefined, action: (file: File) => Promise<void>) => {
    setError(""); setResult(null); setPreview(null); setTldrPreview(null);
    if (!file) return;
    if (file.size > MAX_FILE_BYTES) { setError(t("import.tooLarge")); return; }
    setBusy(true);
    try { await action(file); } catch (e) { fail(e); } finally { setBusy(false); }
  };

  const commit = async (importId: string) => {
    setBusy(true);
    try {
      setResult(await api.importCommit(importId));
      setPreview(null); setTldrPreview(null);
      await loadDatasets();
      onImported();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (dataset: Dataset) => {
    if (!window.confirm(t("import.confirmDelete", { label: dataset.label, n: dataset.source_count }))) return;
    try {
      await api.deleteDataset(dataset.id);
      await loadDatasets();
      onImported();
    } catch (e) {
      fail(e);
    }
  };

  const cancel = () => { setPreview(null); setTldrPreview(null); };

  return (
    <section aria-labelledby="import-title" className="import">
      <h2 id="import-title">{t("import.title")}</h2>

      <UserDataSection onImported={() => { loadDatasets(); onImported(); }} />

      <h3>{t("import.bundleTitle")}</h3>
      <p className="muted">{t("import.bundleIntro")}</p>
      <label className="value-field">
        {t("import.bundleFile")}
        <input type="file" accept=".json,application/json" disabled={busy}
               onChange={(e) => withFile(e.target.files?.[0], async (f) => setPreview(await api.importPreview(await f.text())))} />
      </label>

      <h3>{t("import.tldrTitle")}</h3>
      <p className="muted">{t("import.tldrIntro")}</p>
      <label className="value-field">
        {t("import.tldrRelease")}
        <input type="text" value={release} maxLength={40} spellCheck={false} autoComplete="off" disabled={busy}
               onChange={(e) => setRelease(e.target.value)} />
      </label>
      <label className="value-field">
        {t("import.tldrFile")}
        <input type="file" accept=".zip,application/zip" disabled={busy}
               onChange={(e) => withFile(e.target.files?.[0],
                 async (f) => setTldrPreview(await api.tldrPreview(await f.arrayBuffer(), release.trim() || undefined)))} />
      </label>

      {busy && <p className="muted" role="status">{t("import.processing")}</p>}
      {error && <p className="error" role="alert">{error}</p>}

      {preview && (
        <section aria-label={t("import.previewLabel")} className="source-item">
          <h3>{preview.label}</h3>
          <p className="muted small">{t("import.machineLine", {
            machine: preview.machine.pretty_name ?? preview.machine.os, arch: preview.machine.arch ?? "?",
            fp: preview.machine.fingerprint, created: preview.created_at_utc,
          })}</p>
          <div className="row">
            {(["new", "changed", "unchanged"] as const).map((state) => (
              <span key={state} className="badge badge-platform">{t(STATE_KEYS[state])}: {preview.counts[state] ?? 0}</span>
            ))}
            {preview.skipped.length > 0 && <span className="badge badge-warn">{t("import.skipped", { n: preview.skipped.length })}</span>}
          </div>
          {Object.keys(preview.collection_results).length > 0 && (
            <p className="small">{t("import.sourceMachine", { counts: Object.entries(preview.collection_results)
              .map(([status, n]) => `${codeLabel(t, "srcstatus", status)}: ${n}`).join(", ") })}</p>
          )}
          {(lang === "en" && preview.warnings_en?.length ? preview.warnings_en : preview.warnings)
            .map((w) => <p key={w} className="warning">⚠ {w}</p>)}
          {preview.skipped.length > 0 && (
            <details><summary>{t("import.skippedSources")}</summary>
              <ul>{preview.skipped.map((s) => (
                <li key={`${s.variant_id}-${s.kind}`}><code>{s.variant_id}</code> – {lang === "en" ? s.reason_en || s.reason_hu : s.reason_hu}</li>
              ))}</ul>
            </details>
          )}
          <PreviewButtons busy={busy} onCommit={() => commit(preview.import_id)} onCancel={cancel} />
        </section>
      )}

      {tldrPreview && (
        <section aria-label={t("import.previewLabel")} className="source-item">
          <h3>{tldrPreview.label}</h3>
          <p>{t("import.tldrSummary", {
            pages: tldrPreview.pages, translated: tldrPreview.translated_pages, matched: tldrPreview.matched_pages,
            variants: tldrPreview.variants, examples: tldrPreview.examples,
          })}</p>
          <p className="muted small">{t("import.tldrUnmatched", { n: tldrPreview.unmatched_pages })} · {tldrPreview.attribution}</p>
          <PreviewButtons busy={busy} onCommit={() => commit(tldrPreview.import_id)} onCancel={cancel} />
        </section>
      )}

      {result && <p role="status">{t("import.done", { label: result.label, counts: countsText(result.counts) })}</p>}

      <h3>{t("import.datasets")}</h3>
      <table className="options-table">
        <thead><tr><th>{t("import.colName")}</th><th>{t("import.colKind")}</th><th>{t("import.colSources")}</th><th></th></tr></thead>
        <tbody>
          {datasets.map((d) => (
            <tr key={d.id}>
              <td>{d.kind === "imported" ? d.label || d.id : codeLabel(t, "dataset", d.kind)}{d.is_local && <span className="badge badge-status-verified_local">{t("import.thisMachine")}</span>}</td>
              <td>{codeLabel(t, "origin", d.kind)}</td>
              <td>{d.source_count}</td>
              <td>{d.kind === "imported" && (
                <button type="button" className="btn btn-danger" onClick={() => remove(d)}>{t("import.delete")}</button>
              )}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function PreviewButtons({ busy, onCommit, onCancel }: { busy: boolean; onCommit: () => void; onCancel: () => void }) {
  const { t } = useI18n();
  return (
    <div className="row">
      <button type="button" className="btn" onClick={onCommit} disabled={busy}>{t("import.commit")}</button>
      <button type="button" className="btn" onClick={onCancel} disabled={busy}>{t("import.cancel")}</button>
    </div>
  );
}
