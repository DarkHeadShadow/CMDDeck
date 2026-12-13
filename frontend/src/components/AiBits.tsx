// M10: verziókülönbségek táblázata, Ollama-beállítás, AI-piszkozat kérése és jóváhagyása.

import { useCanEdit } from "../session";
import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import { useI18n } from "../i18n";
import { codeLabel } from "../labels";
import type { AiDraft, Explanation, OllamaSettings, VersionMatrix } from "../types";

export const AI_AUTHOR_PREFIX = "ai:";
export const isAiText = (item: Explanation) => item.author.startsWith(AI_AUTHOR_PREFIX);

// ------------------------------------------------------------------ verziók

export function VersionsSection({ variantId }: { variantId: string }) {
  const { t } = useI18n();
  const [matrix, setMatrix] = useState<VersionMatrix | null>(null);
  const [onlyDiff, setOnlyDiff] = useState(true);
  useEffect(() => { api.versions(variantId).then(setMatrix).catch(() => setMatrix({ variant_id: variantId, groups: [] })); }, [variantId]);
  if (!matrix) return null;
  return (
    <section className="versions" aria-labelledby="ver-title">
      <h4 id="ver-title">{t("ver.title")}</h4>
      {!matrix.groups.length ? <p className="muted small">{t("ver.none")}</p> : (
        <>
          <p className="muted small">{t("ver.intro")}</p>
          <label className="small"><input type="checkbox" checked={onlyDiff} onChange={(e) => setOnlyDiff(e.target.checked)} /> {t("ver.onlyDiff")}</label>
          {matrix.groups.map((group) => {
            const rows = onlyDiff ? group.rows.filter((r) => r.differs) : group.rows;
            return (
              <div key={group.kind} className="versions-group">
                <p><strong>{codeLabel(t, "srckind", group.kind)}</strong> · {t("ver.differing", { n: group.differing })}</p>
                <div className="table-scroll">
                  <table className="versions-table">
                    <thead>
                      <tr>
                        <th scope="col">{t("ver.option")}</th>
                        {group.columns.map((c) => (
                          <th scope="col" key={c.source_id}>
                            {c.origin_label}<br />
                            <span className="small">{c.program_version ?? t("ver.noVersion")}{c.runtime ? ` · ${c.runtime}` : ""}</span><br />
                            <span className="muted small">{c.collected_at_utc.slice(0, 10)}</span>
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((row) => (
                        <tr key={row.key} className={row.differs ? "ver-differs" : undefined}>
                          <th scope="row" title={row.desc_en}>
                            <code>{[row.short_form, row.long_form].filter(Boolean).join(", ")}</code>
                            {row.changed && <span className="badge badge-warn"> ≠ {t("ver.changed")}</span>}
                          </th>
                          {row.present.map((present, i) => (
                            <td key={i} className={present ? "ver-yes" : "ver-no"}>
                              {present ? "✔" : "—"}<span className="visually-hidden"> {t(present ? "ver.present" : "ver.missing")}</span>
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          })}
        </>
      )}
    </section>
  );
}

// ------------------------------------------------------------------ beállítások

export function SettingsPanel() {
  const { t, lang } = useI18n();
  const [settings, setSettings] = useState<OllamaSettings | null>(null);
  const [models, setModels] = useState<string[] | null>(null);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  useEffect(() => { api.ollamaSettings().then(setSettings).catch((e) => setMessage({ ok: false, text: errorText(e, lang) })); }, [lang]);
  if (!settings) return message ? <p className="error">{message.text}</p> : <p className="muted">{t("app.loading")}</p>;

  const update = (patch: Partial<OllamaSettings>) => { setSettings({ ...settings, ...patch }); setMessage(null); };
  const save = async () => {
    try {
      setSettings(await api.saveOllamaSettings(settings));
      setMessage({ ok: true, text: t("ai.saved") });
    } catch (error) {
      setMessage({ ok: false, text: errorText(error, lang) });
    }
  };
  const loadModels = async () => {
    try {
      setModels(await api.ollamaModels(settings.url));
      setMessage(null);
    } catch (error) {
      setModels(null);
      setMessage({ ok: false, text: errorText(error, lang) });
    }
  };
  return (
    <section className="settings" aria-labelledby="settings-title">
      <h2 id="settings-title">⚙ {t("settings.title")}</h2>
      <h3>{t("ai.section")}</h3>
      <p className="muted">{t("ai.intro")}</p>
      <label className="row"><input type="checkbox" checked={settings.enabled} onChange={(e) => update({ enabled: e.target.checked })} /> {t("ai.enabled")}</label>
      <label className="value-field">{t("ai.url")}
        <input type="url" value={settings.url} onChange={(e) => update({ url: e.target.value })} />
      </label>
      <div className="row">
        <label className="value-field">{t("ai.model")}
          {models && models.length ? (
            <select value={settings.model} onChange={(e) => update({ model: e.target.value })}>
              <option value="">—</option>
              {models.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          ) : <input type="text" value={settings.model} onChange={(e) => update({ model: e.target.value })} />}
        </label>
        <button type="button" className="btn btn-small" onClick={loadModels}>{t("ai.loadModels")}</button>
      </div>
      {models && !models.length && <p className="muted small">{t("ai.noModels")}</p>}
      <div className="row">
        <button type="button" className="btn" onClick={save}>{t("common.save")}</button>
        {message && <span role="status" className={message.ok ? "ok" : "error"}>{message.text}</span>}
      </div>
    </section>
  );
}

// ------------------------------------------------------------------ piszkozat

/** Fülenként: AI-piszkozat kérése, szerkesztése és jóváhagyása. Kikapcsolt állapotban nem látszik. */
export function AiDraftBox({ variantId, tab, onApproved }: { variantId: string; tab: Explanation["tab"]; onApproved: () => void }) {
  const { t, lang } = useI18n();
  const [enabled, setEnabled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState<AiDraft | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.ollamaSettings().then((s) => setEnabled(s.enabled && !!s.model)).catch(() => setEnabled(false)); }, []);
  useEffect(() => { setDraft(null); setError(null); }, [variantId, tab]);
  if (!enabled) return null;

  const request = async () => {
    setBusy(true); setError(null);
    try {
      const result = await api.aiDraft(variantId, tab);
      setDraft(result); setText(result.text);
    } catch (e) {
      setError(errorText(e, lang));
    } finally {
      setBusy(false);
    }
  };
  const approve = async () => {
    if (!draft) return;
    try {
      await api.aiApprove(draft, text);
      setDraft(null);
      onApproved();
    } catch (e) {
      setError(errorText(e, lang));
    }
  };
  return (
    <div className="ai-box">
      {!draft && (
        <button type="button" className="btn btn-small" disabled={busy} onClick={request}>{t("ai.request")}</button>
      )}
      {busy && <p role="status" className="muted small">{t("ai.working")}</p>}
      {error && <p role="alert" className="error small">{error}</p>}
      {draft && (
        <div className="ai-draft">
          <p><span className="badge badge-warn">{t("ai.draftBadge")}</span> <span className="muted small">{draft.model} · {t("ai.draftHint")}</span></p>
          <textarea value={text} rows={8} onChange={(e) => setText(e.target.value)} aria-label={t("ai.draftBadge")} />
          <div className="row">
            <button type="button" className="btn btn-small" disabled={!text.trim()} onClick={approve}>{t("ai.approve")}</button>
            <button type="button" className="btn btn-small" onClick={() => setDraft(null)}>{t("ai.discard")}</button>
          </div>
        </div>
      )}
    </div>
  );
}

/** Jóváhagyott AI-szöveg jelölése (és törlése) a magyarázatlistában. */
export function AiTextBadge({ item, onChanged }: { item: Explanation; onChanged?: () => void }) {
  const { t } = useI18n();
  const canEdit = useCanEdit();
  return (
    <>
      <span className="badge badge-ai">{t("ai.approvedBadge", { model: item.author.slice(AI_AUTHOR_PREFIX.length) })}</span>
      {item.id !== undefined && onChanged && canEdit && (
        <button type="button" className="btn btn-small btn-danger" onClick={async () => {
          if (!window.confirm(t("ai.confirmDelete"))) return;
          await api.deleteAiText(item.id!);
          onChanged();
        }}>{t("ai.deleteApproved")}</button>
      )}
    </>
  );
}
