// Saját parancs felvétele és szerkesztése (M7). Egy parancsnak több platformváltozata lehet
// (pl. Linux bash és Windows PowerShell), mindegyiknek saját szintaxisa és példái.

import { useEffect, useState, type FormEvent } from "react";
import { api, errorText } from "../api";
import { useI18n } from "../i18n";
import { codeLabel } from "../labels";
import type { Category, ToolForm, VariantForm } from "../types";
import { EMPTY_EXAMPLE, ExampleFields, flattenCategories } from "./UserBits";

const SHELLS: Record<VariantForm["os"], VariantForm["shell"][]> = { linux: ["bash"], windows: ["powershell", "cmd"] };
const DISTROS = ["debian", "ubuntu", "kali"] as const;

export const newVariant = (os: VariantForm["os"] = "linux"): VariantForm =>
  ({ os, distro: null, shell: SHELLS[os][0], syntax: "", examples: [{ ...EMPTY_EXAMPLE }] });

export const emptyTool = (categoryId?: string | null): ToolForm => ({
  name: "", aliases: [], summary_hu: "", summary_en: "", overview_hu: "",
  categories: categoryId ? [categoryId] : [], variants: [newVariant()],
});

interface Props {
  tree: Category[];
  /** Szerkesztésnél a saját program azonosítója; új parancsnál üres. */
  toolId?: string | null;
  /** Új parancsnál előre kijelölt kategória (a megnyitott saját kategória). */
  categoryId?: string | null;
  onSaved: (variantId: string | null) => void;
  onDeleted: () => void;
  onCancel: () => void;
}

export function ToolEditor({ tree, toolId, categoryId, onSaved, onDeleted, onCancel }: Props) {
  const { t, pick, lang } = useI18n();
  const [form, setForm] = useState<ToolForm | null>(toolId ? null : emptyTool(categoryId));
  // Az álneveket szövegként szerkesztjük, mentéskor bontjuk listára.
  const [aliases, setAliases] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!toolId) return;
    api.toolForm(toolId).then((loaded) => { setForm(loaded); setAliases(loaded.aliases.join(", ")); })
      .catch((e: unknown) => setError(errorText(e, lang)));
  }, [toolId, lang]);

  if (!form) return error ? <p role="alert" className="error">{error}</p> : <p className="muted">{t("app.loading")}</p>;

  const set = (patch: Partial<ToolForm>) => setForm({ ...form, ...patch });
  const setVariant = (index: number, patch: Partial<VariantForm>) =>
    set({ variants: form.variants.map((v, i) => (i === index ? { ...v, ...patch } : v)) });
  const categories = flattenCategories(tree, pick);
  const toggleCategory = (id: string) => set({
    categories: form.categories.includes(id) ? form.categories.filter((c) => c !== id) : [...form.categories, id],
  });

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      // Az üresen hagyott példasorokat nem küldjük (a szerver üres parancsot nem fogad el).
      const payload = {
        ...form,
        aliases: aliases.split(",").map((a) => a.trim()).filter(Boolean),
        variants: form.variants.map((v) => ({ ...v, examples: v.examples.filter((x) => x.command.trim()) })),
      };
      onSaved((await api.saveTool(payload)).variant_id);
    } catch (e) {
      setError(errorText(e, lang));
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!form.id || !window.confirm(t("editor.confirmDelete", { name: form.name }))) return;
    try { await api.deleteTool(form.id); onDeleted(); } catch (e) { setError(errorText(e, lang)); }
  };

  return (
    <form className="user-form tool-editor" onSubmit={save} aria-labelledby="editor-title">
      <h2 id="editor-title">{form.id ? t("editor.titleEdit", { name: form.name }) : t("editor.titleNew")}</h2>
      <p className="muted" role="note">{t("editor.noRun")}</p>

      <label className="value-field">{t("editor.name")}
        <input className="mono" value={form.name} required maxLength={80} autoFocus spellCheck={false}
               onChange={(e) => set({ name: e.target.value })} />
      </label>
      <label className="value-field">{t("editor.aliases")}
        <input value={aliases} onChange={(e) => setAliases(e.target.value)} />
      </label>
      <label className="value-field">{t("editor.summaryHu")}
        <input value={form.summary_hu} maxLength={500} lang="hu" onChange={(e) => set({ summary_hu: e.target.value })} />
      </label>
      <label className="value-field">{t("editor.summaryEn")}
        <input value={form.summary_en} maxLength={500} lang="en" onChange={(e) => set({ summary_en: e.target.value })} />
      </label>
      <label className="value-field">{t("editor.overview")}
        <textarea value={form.overview_hu} rows={4} maxLength={20000} onChange={(e) => set({ overview_hu: e.target.value })} />
      </label>

      <fieldset className="category-picker">
        <legend>{t("editor.categories")}</legend>
        {categories.map((c) => (
          <label key={c.id} className="check" style={{ paddingInlineStart: `${c.depth * 1.2}em` }}>
            <input type="checkbox" checked={form.categories.includes(c.id)} onChange={() => toggleCategory(c.id)} />
            {c.label}{c.origin === "user" && <span className="badge badge-origin-user">{t("tree.userBadge")}</span>}
          </label>
        ))}
      </fieldset>

      <h3>{t("editor.platforms")}</h3>
      {form.variants.map((variant, index) => (
        <fieldset key={index} className="variant-editor">
          <legend>{t("editor.platform", { n: index + 1 })}</legend>
          <div className="row">
            <label className="value-field">{t("editor.os")}
              <select value={variant.os} onChange={(e) => {
                const os = e.target.value as VariantForm["os"];
                setVariant(index, { os, shell: SHELLS[os][0], distro: null });
              }}>
                <option value="linux">{codeLabel(t, "platform", "linux")}</option>
                <option value="windows">{codeLabel(t, "platform", "windows")}</option>
              </select>
            </label>
            {variant.os === "linux" && (
              <label className="value-field">{t("editor.distro")}
                <select value={variant.distro ?? ""}
                        onChange={(e) => setVariant(index, { distro: (e.target.value || null) as VariantForm["distro"] })}>
                  <option value="">{t("editor.anyDistro")}</option>
                  {DISTROS.map((d) => <option key={d} value={d}>{codeLabel(t, "platform", d)}</option>)}
                </select>
              </label>
            )}
            <label className="value-field">{t("editor.shell")}
              <select value={variant.shell} onChange={(e) => setVariant(index, { shell: e.target.value as VariantForm["shell"] })}>
                {SHELLS[variant.os].map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </label>
          </div>
          <label className="value-field">{t("editor.syntax")}
            <input className="mono" value={variant.syntax} maxLength={2000} spellCheck={false}
                   onChange={(e) => setVariant(index, { syntax: e.target.value })} />
          </label>
          <h4>{t("editor.examples")}</h4>
          {variant.examples.map((example, exIndex) => (
            <div key={exIndex} className="example-editor" role="group" aria-label={t("editor.example", { n: exIndex + 1 })}>
              <ExampleFields value={example} onChange={(next) => setVariant(index, {
                examples: variant.examples.map((x, i) => (i === exIndex ? next : x)),
              })} />
              <button type="button" className="btn btn-small" onClick={() => setVariant(index, {
                examples: variant.examples.filter((_, i) => i !== exIndex),
              })}>{t("editor.removeExample")}</button>
            </div>
          ))}
          <div className="row">
            <button type="button" className="btn btn-small"
                    onClick={() => setVariant(index, { examples: [...variant.examples, { ...EMPTY_EXAMPLE }] })}>
              {t("editor.addExample")}
            </button>
            {form.variants.length > 1 && (
              <button type="button" className="btn btn-small btn-danger"
                      onClick={() => set({ variants: form.variants.filter((_, i) => i !== index) })}>
                {t("editor.removeVariant")}
              </button>
            )}
          </div>
        </fieldset>
      ))}
      <button type="button" className="btn" onClick={() => set({
        variants: [...form.variants, newVariant(form.variants.some((v) => v.os === "linux") ? "windows" : "linux")],
      })}>{t("editor.addVariant")}</button>

      {error && <p role="alert" className="error">{error}</p>}
      <div className="row editor-actions">
        <button type="submit" className="btn btn-primary" disabled={busy}>{t(busy ? "common.saving" : "common.save")}</button>
        <button type="button" className="btn" onClick={onCancel}>{t("common.cancel")}</button>
        {form.id && <button type="button" className="btn btn-danger" onClick={remove}>{t("editor.deleteTool")}</button>}
      </div>
    </form>
  );
}
