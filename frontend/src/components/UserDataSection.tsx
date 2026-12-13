// Saját adatok JSON-mentése és visszatöltése (M7), az Import panel része.
// Export: a böngésző tölti le (azonos eredetű GET). Import: fájl → szerveroldali ellenőrzés
// és előnézet (semmi nem változik) → véglegesítés.

import { useState } from "react";
import { api, errorText } from "../api";
import { useI18n, type MessageKey } from "../i18n";
import type { UserImportPreview, UserImportResult, UserSection } from "../types";

const SECTIONS: UserSection[] = ["tools", "categories", "examples", "category_links", "notes", "favorites"];
const COLUMNS = ["new", "updated", "unchanged", "skipped"] as const;
const MAX_FILE_BYTES = 16 * 1024 * 1024;

export function UserDataSection({ onImported }: { onImported: () => void }) {
  const { t, pick, lang } = useI18n();
  const [preview, setPreview] = useState<UserImportPreview | null>(null);
  const [result, setResult] = useState<UserImportResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async (file: File | undefined) => {
    setError(""); setPreview(null); setResult(null);
    if (!file) return;
    if (file.size > MAX_FILE_BYTES) { setError(t("import.tooLarge")); return; }
    setBusy(true);
    try { setPreview(await api.userImportPreview(await file.text())); }
    catch (e) { setError(errorText(e, lang)); }
    finally { setBusy(false); }
  };

  const commit = async () => {
    if (!preview) return;
    setBusy(true);
    try {
      setResult(await api.userImportCommit(preview.import_id));
      setPreview(null);
      onImported();
    } catch (e) {
      setError(errorText(e, lang));
    } finally {
      setBusy(false);
    }
  };

  const shown = preview ?? result;
  return (
    <section aria-labelledby="userdata-title" className="userdata">
      <h3 id="userdata-title">{t("userdata.title")}</h3>
      <p className="muted">{t("userdata.intro")}</p>
      <div className="row">
        <a className="btn" href={api.userExportUrl} download>{t("userdata.export")}</a>
      </div>
      <label className="value-field">
        {t("userdata.importFile")}
        <input type="file" accept=".json,application/json" disabled={busy} onChange={(e) => load(e.target.files?.[0])} />
      </label>
      {error && <p role="alert" className="error">{error}</p>}
      {shown && (
        <>
          <h4>{preview ? t("userdata.previewTitle") : t("userdata.done")}</h4>
          {shown.created_at_utc && (
            <p className="muted small">{t("userdata.from", { date: shown.created_at_utc.slice(0, 16).replace("T", " "),
              version: shown.app_version ?? "?" })}</p>
          )}
          <table className="options-table">
            <thead>
              <tr>
                <th scope="col">{t("userdata.section")}</th>
                {COLUMNS.map((c) => <th key={c} scope="col">{t(`userdata.${c}` as MessageKey)}</th>)}
              </tr>
            </thead>
            <tbody>
              {SECTIONS.map((s) => (
                <tr key={s}>
                  <th scope="row">{t(`userdata.s.${s}` as MessageKey)}</th>
                  {COLUMNS.map((c) => <td key={c}>{shown.counts[s][c]}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
          {shown.problems.length > 0 && (
            <>
              <h4>{t("userdata.problems")}</h4>
              <ul className="problems">
                {shown.problems.map((p, i) => (
                  <li key={i}>
                    {t(`userdata.s.${p.section}` as MessageKey)}: <code>{p.id}</code> –{" "}
                    {t(`userdata.p.${p.code}` as MessageKey)}
                    {(p.detail_hu || p.detail_en) && <> ({pick(p.detail_hu, p.detail_en)})</>}
                  </li>
                ))}
              </ul>
            </>
          )}
          {preview && (
            <div className="row">
              <button type="button" className="btn btn-primary" disabled={busy} onClick={commit}>{t("userdata.commit")}</button>
              <button type="button" className="btn" onClick={() => setPreview(null)}>{t("common.cancel")}</button>
            </div>
          )}
        </>
      )}
    </section>
  );
}
