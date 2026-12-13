import { useCanEdit } from "../session";
import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import { useI18n } from "../i18n";
import { codeLabel } from "../labels";
import type { DiffResult, DocChange } from "../types";
import { DiffView } from "./DocsTab";

/** Dokumentációváltozások (terv 6.2/6): a gyűjtés által észlelt súgóváltozások listája.
 *  A tudomásulvétel csak jelölés; a diff és mindkét pillanatkép megmarad. */
export function ChangesPanel({ onOpenVariant, onChanged, refreshKey }: {
  onOpenVariant: (variantId: string) => void;
  onChanged: () => void;
  refreshKey: number;
}) {
  const { t, lang } = useI18n();
  const [pendingOnly, setPendingOnly] = useState(true);
  const [items, setItems] = useState<DocChange[] | null>(null);
  const [openDiff, setOpenDiff] = useState<{ id: number; diff: DiffResult } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.changes(pendingOnly).then(setItems).catch((e: Error) => setError(errorText(e, lang)));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nyelvváltáskor nem töltünk újra
  }, [pendingOnly, refreshKey]);

  const showDiff = (change: DocChange) => {
    if (openDiff?.id === change.id) { setOpenDiff(null); return; }
    if (change.old_source_id === null) return;
    api.diff(change.old_source_id, change.new_source_id).then((diff) => setOpenDiff({ id: change.id, diff }));
  };

  const canEdit = useCanEdit();
  const acknowledge = (change: DocChange) => {
    api.acknowledgeChange(change.id).then(() => {
      setItems((list) => pendingOnly ? (list ?? []).filter((c) => c.id !== change.id)
        : (list ?? []).map((c) => c.id === change.id ? { ...c, acknowledged_at: "most" } : c));
      onChanged();
    }).catch((e: Error) => setError(errorText(e, lang)));
  };

  return (
    <section aria-labelledby="changes-title" className="changes">
      <h2 id="changes-title">{t("changes.title")}</h2>
      <label className="check">
        <input type="checkbox" checked={pendingOnly} onChange={(e) => setPendingOnly(e.target.checked)} />
        {t("changes.pendingOnly")}
      </label>
      {error && <p className="error">{error}</p>}
      {items && !items.length && <p className="muted">{t(pendingOnly ? "changes.nonePending" : "changes.none")}</p>}
      <ul className="change-list">
        {items?.map((change) => (
          <li key={change.id} className="source-item">
            <div className="row">
              <strong>{change.tool_name}</strong>
              <span className="badge badge-platform">{codeLabel(t, "srckind", change.kind)}</span>
              {change.runtime && <span className="badge badge-platform">{change.runtime}</span>}
              <span className="diff-added">+{change.added}</span> <span className="diff-removed">−{change.removed}</span>
              <span className="muted small">{change.detected_at.replace("T", " ").slice(0, 19)} UTC</span>
              {change.acknowledged_at && <span className="badge badge-effect">{t("changes.acknowledged")}</span>}
            </div>
            <div className="row">
              <button type="button" className="btn" onClick={() => onOpenVariant(change.variant_id)}>{t("changes.datasheet")}</button>
              <button type="button" className="btn" aria-expanded={openDiff?.id === change.id}
                      onClick={() => showDiff(change)}>{t("changes.diff")}</button>
              {!change.acknowledged_at && canEdit && (
                <button type="button" className="btn" onClick={() => acknowledge(change)}>{t("changes.acknowledge")}</button>
              )}
            </div>
            {openDiff?.id === change.id && <DiffView diff={openDiff.diff} />}
          </li>
        ))}
      </ul>
    </section>
  );
}
