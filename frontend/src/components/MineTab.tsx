// Az adatlap „Saját” füle (M7): jegyzetek és a saját kategóriákba sorolás.
// Bármely parancshoz (beépítetthez is) használható; a katalógus újratöltése nem érinti.

import { useState } from "react";
import { api, errorText } from "../api";
import { useI18n } from "../i18n";
import type { Category, Note, VariantSheet } from "../types";
import { flattenCategories } from "./UserBits";
import { useCanEdit } from "../session";

interface Props {
  sheet: VariantSheet;
  tree: Category[];
  onChanged: () => void;
}

export function MineTab({ sheet, tree, onChanged }: Props) {
  const { t, pick, lang } = useI18n();
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const canEdit = useCanEdit();
  const run = async (action: () => Promise<unknown>) => {
    setError("");
    try { await action(); onChanged(); } catch (e) { setError(errorText(e, lang)); }
  };

  const userCategories = flattenCategories(tree, pick).filter((c) => c.origin === "user");
  // Saját programnál a besorolás a szerkesztőben van; itt csak a beépítettekhez kapcsolunk.
  const linked = new Set(sheet.categories.filter((c) => c.origin === "user").map((c) => c.id));

  return (
    <div className="mine">
      <h3>{t("mine.notes")}</h3>
      <p className="muted small">{t("mine.privacy")}</p>
      {sheet.notes.length === 0 && <p className="muted">{t("mine.noNotes")}</p>}
      {sheet.notes.map((note) => (
        <NoteItem key={note.uuid} note={note} canEdit={canEdit}
                  onSave={(text) => run(() => api.updateNote(note.uuid, text))}
                  onDelete={() => window.confirm(t("mine.confirmDeleteNote")) && run(() => api.deleteNote(note.uuid))} />
      ))}
      {canEdit && <form className="user-form" onSubmit={(e) => {
        e.preventDefault();
        if (draft.trim()) run(() => api.addNote(sheet.tool.id, draft)).then(() => setDraft(""));
      }}>
        <label className="value-field">{t("mine.newNote")}
          <textarea value={draft} rows={3} maxLength={20000} onChange={(e) => setDraft(e.target.value)} />
        </label>
        <button type="submit" className="btn btn-primary" disabled={!draft.trim()}>{t("mine.addNote")}</button>
      </form>}

      {sheet.tool.origin === "builtin" && (
        <>
          <h3>{t("mine.categories")}</h3>
          {userCategories.length === 0 ? <p className="muted">{t("mine.noUserCategories")}</p> : (
            <div className="category-picker">
              {userCategories.map((c) => (
                <label key={c.id} className="check" style={{ paddingInlineStart: `${c.depth * 1.2}em` }}>
                  <input type="checkbox" checked={linked.has(c.id)} disabled={!canEdit}
                         onChange={() => run(() => api.linkTool(c.id, sheet.tool.id, !linked.has(c.id)))} />
                  {c.label}
                </label>
              ))}
            </div>
          )}
        </>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </div>
  );
}

function NoteItem({ note, canEdit, onSave, onDelete }: { note: Note; canEdit: boolean; onSave: (text: string) => Promise<void>; onDelete: () => void }) {
  const { t } = useI18n();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(note.text);
  if (editing) {
    return (
      <form className="note note-edit" onSubmit={(e) => { e.preventDefault(); onSave(text).then(() => setEditing(false)); }}>
        <textarea value={text} rows={4} maxLength={20000} aria-label={t("common.edit")} autoFocus
                  onChange={(e) => setText(e.target.value)} />
        <div className="row">
          <button type="submit" className="btn btn-primary btn-small" disabled={!text.trim()}>{t("common.save")}</button>
          <button type="button" className="btn btn-small" onClick={() => { setText(note.text); setEditing(false); }}>
            {t("common.cancel")}
          </button>
        </div>
      </form>
    );
  }
  return (
    <article className="note">
      {/* A jegyzet a felhasználó saját szövege: nyelvét nem tudjuk, ezért nem jelöljük. */}
      <p className="note-text">{note.text}</p>
      <div className="row">
        <span className="muted small">{t("mine.updated", { date: note.updated_at.slice(0, 16).replace("T", " ") })}</span>
        {canEdit && <>
          <button type="button" className="btn btn-small" onClick={() => setEditing(true)}>{t("common.edit")}</button>
          <button type="button" className="btn btn-small btn-danger" onClick={onDelete}>{t("common.delete")}</button>
        </>}
      </div>
    </article>
  );
}
