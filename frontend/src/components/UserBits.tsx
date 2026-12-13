// Saját tartalom (M7) kis építőelemei: kedvenc-gomb, példaűrlap, kategóriaűrlap, kategórialista.

import { BrandIcon, EFFECT_ICONS } from "../brand";
import { useCanEdit } from "../session";
import { useEffect, useId, useState, type FormEvent } from "react";
import { api, errorText } from "../api";
import { useI18n } from "../i18n";
import { codeLabel, EFFECT_STYLE } from "../labels";
import type { Category, CategoryForm, Effect, ExampleForm, Forensic } from "../types";

export const COLORS = ["green", "blue", "purple", "yellow", "red"] as const;
export const EMPTY_EXAMPLE: ExampleForm = { command: "", desc_hu: "", desc_en: "", effects: ["read"], forensic: null };

/** ☆/★ gomb. Az állapotot a szerver válasza után váltjuk, így hiba esetén nem hazudik. */
export function FavoriteButton({ toolId, name, active, onChanged }: {
  toolId: string; name: string; active: boolean; onChanged?: () => void;
}) {
  const { t, lang } = useI18n();
  const [on, setOn] = useState(active);
  const [error, setError] = useState("");
  const canEdit = useCanEdit();
  useEffect(() => setOn(active), [active]);
  const label = t(on ? "fav.remove" : "fav.add", { name });
  const toggle = async () => {
    setError("");
    try {
      await api.setFavorite(toolId, !on);
      setOn(!on);
      onChanged?.();
    } catch (e) {
      setError(errorText(e, lang));
    }
  };
  // Olvasó szerepnél (szerver mód) csak az állapot látszik, gomb nélkül.
  if (!canEdit) return on ? <span className="fav-on" title={t("fav.title")}>★</span> : null;
  return (
    <>
      <button type="button" className={`btn fav-btn ${on ? "fav-on" : ""}`} aria-pressed={on}
              aria-label={label} title={label} onClick={toggle}>
        <span aria-hidden="true">{on ? "★" : "☆"}</span>
      </button>
      {error && <span role="alert" className="error small">{error}</span>}
    </>
  );
}

/** Egy példa mezői (saját parancs szerkesztőjében és beépített parancs saját példájánál). */
export function ExampleFields({ value, onChange }: { value: ExampleForm; onChange: (next: ExampleForm) => void }) {
  const { t } = useI18n();
  const id = useId();
  const set = (patch: Partial<ExampleForm>) => onChange({ ...value, ...patch });
  const toggleEffect = (effect: Effect) => set({
    effects: value.effects.includes(effect) ? value.effects.filter((e) => e !== effect) : [...value.effects, effect],
  });
  return (
    <div className="user-fields">
      <label className="value-field">{t("ex.command")}
        <input className="mono" value={value.command} maxLength={2000} spellCheck={false}
               onChange={(e) => set({ command: e.target.value })} />
      </label>
      <label className="value-field">{t("ex.descHu")}
        <input value={value.desc_hu} maxLength={1000} lang="hu" onChange={(e) => set({ desc_hu: e.target.value })} />
      </label>
      <label className="value-field">{t("ex.descEn")}
        <input value={value.desc_en} maxLength={1000} lang="en" onChange={(e) => set({ desc_en: e.target.value })} />
      </label>
      <fieldset className="effect-picker">
        <legend>{t("ex.effects")}</legend>
        {(Object.keys(EFFECT_STYLE) as Effect[]).map((effect) => (
          <label key={effect} className="check">
            <input type="checkbox" checked={value.effects.includes(effect)} onChange={() => toggleEffect(effect)} />
            <BrandIcon name={EFFECT_ICONS[effect]} /> {codeLabel(t, "effect", effect)}
          </label>
        ))}
      </fieldset>
      <label className="value-field" htmlFor={`${id}-forensic`}>{t("ex.forensic")}
        <select id={`${id}-forensic`} value={value.forensic ?? ""}
                onChange={(e) => set({ forensic: (e.target.value || null) as Forensic | null })}>
          <option value="">{t("ex.forensicNone")}</option>
          <option value="no_modify">{codeLabel(t, "forensic", "no_modify")}</option>
          <option value="may_modify">{codeLabel(t, "forensic", "may_modify")}</option>
        </select>
      </label>
    </div>
  );
}

export interface FlatCategory { id: string; label: string; depth: number; origin: Category["origin"] }

/** A kategóriafa laposítva, behúzás-mélységgel (választólistákhoz). */
export function flattenCategories(roots: Category[], pick: (hu: string, en: string) => string): FlatCategory[] {
  const out: FlatCategory[] = [];
  const walk = (list: Category[], depth: number) => list.forEach((c) => {
    out.push({ id: c.id, label: `${c.icon} ${pick(c.name_hu, c.name_en)}`, depth, origin: c.origin });
    walk(c.children, depth + 1);
  });
  walk(roots, 0);
  return out;
}

/** Saját kategória létrehozása vagy szerkesztése. */
export function CategoryEditor({ tree, initial, editId, onSaved, onCancel }: {
  tree: Category[]; initial?: CategoryForm; editId?: string;
  onSaved: (id: string) => void; onCancel: () => void;
}) {
  const { t, pick, lang } = useI18n();
  const [form, setForm] = useState<CategoryForm>(initial ?? { name_hu: "", name_en: "", color: "green", icon: "📁", parent_id: null });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<CategoryForm>) => setForm({ ...form, ...patch });
  // Önmaga nem lehet a saját szülője (a mélyebb ciklust a szerver is ellenőrzi).
  const parents = flattenCategories(tree, pick).filter((c) => c.id !== editId);

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      if (editId) { await api.updateCategory(editId, form); onSaved(editId); }
      else onSaved((await api.createCategory(form)).id);
    } catch (e) {
      setError(errorText(e, lang));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="user-form" onSubmit={save} aria-label={t(editId ? "cat.titleEdit" : "cat.titleNew")}>
      <h3>{t(editId ? "cat.titleEdit" : "cat.titleNew")}</h3>
      <label className="value-field">{t("cat.nameHu")}
        <input value={form.name_hu} required maxLength={60} lang="hu" autoFocus onChange={(e) => set({ name_hu: e.target.value })} />
      </label>
      <label className="value-field">{t("cat.nameEn")}
        <input value={form.name_en} maxLength={60} lang="en" onChange={(e) => set({ name_en: e.target.value })} />
      </label>
      <div className="row">
        <label className="value-field">{t("cat.icon")}
          <input value={form.icon} maxLength={8} size={4} onChange={(e) => set({ icon: e.target.value })} />
        </label>
        <label className="value-field">{t("cat.color")}
          <select value={form.color} onChange={(e) => set({ color: e.target.value })}>
            {COLORS.map((c) => <option key={c} value={c}>{codeLabel(t, "color", c)}</option>)}
          </select>
        </label>
      </div>
      <label className="value-field">{t("cat.parent")}
        <select value={form.parent_id ?? ""} onChange={(e) => set({ parent_id: e.target.value || null })}>
          <option value="">{t("cat.noParent")}</option>
          {parents.map((c) => <option key={c.id} value={c.id}>{"  ".repeat(c.depth)}{c.label}</option>)}
        </select>
      </label>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="row">
        <button type="submit" className="btn btn-primary" disabled={busy}>{t(busy ? "common.saving" : "common.save")}</button>
        <button type="button" className="btn" onClick={onCancel}>{t("common.cancel")}</button>
      </div>
    </form>
  );
}
