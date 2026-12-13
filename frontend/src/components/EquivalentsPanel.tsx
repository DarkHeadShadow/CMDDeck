import { useEffect, useMemo, useState } from "react";
import { api, errorText } from "../api";
import { Localized, useI18n } from "../i18n";
import type { EquivalentPair } from "../types";

interface Group {
  linuxId: string;
  linuxName: string;
  summaryHu: string;
  summaryEn: string;
  pairs: EquivalentPair[];
}

/** Windows–Linux megfeleltetés kétoszlopos nézetben (terv 4. fejezet: „az Áttekintés
 *  fülön és kétoszlopos nézetben”). Linux-parancsonként csoportosít; egy Linux-parancsnak
 *  több Windows-megfelelője is lehet (pl. ls ↔ Get-ChildItem és dir). */
export function EquivalentsPanel({ onOpenVariant }: { onOpenVariant: (variantId: string, from?: HTMLElement) => void }) {
  const { t, pick, lang } = useI18n();
  const [pairs, setPairs] = useState<EquivalentPair[] | null>(null);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api.equivalents().then(setPairs).catch((e) => setError(errorText(e, lang)));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- egyszer, megnyitáskor
  }, []);

  const groups = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    const matches = (p: EquivalentPair) => !needle || [p.linux_name, p.windows_name, pick(p.note_hu, p.note_en),
      pick(p.linux_summary_hu, p.linux_summary_en)].some((text) => text.toLowerCase().includes(needle));
    const byLinux = new Map<string, Group>();
    for (const pair of (pairs ?? []).filter(matches)) {
      const group = byLinux.get(pair.linux_variant_id) ?? {
        linuxId: pair.linux_variant_id, linuxName: pair.linux_name,
        summaryHu: pair.linux_summary_hu, summaryEn: pair.linux_summary_en, pairs: [],
      };
      group.pairs.push(pair);
      byLinux.set(pair.linux_variant_id, group);
    }
    return [...byLinux.values()];
  }, [pairs, filter, pick]);

  return (
    <section aria-labelledby="eq-title" className="equivalents">
      <h2 id="eq-title">{t("eq.title")}</h2>
      <p className="muted">{t("eq.intro")}</p>
      <label className="value-field">
        {t("eq.filter")}
        <input type="search" value={filter} onChange={(e) => setFilter(e.target.value)} spellCheck={false} />
      </label>
      {error && <p className="error" role="alert">{error}</p>}
      {pairs && (
        <p className="muted small" role="status">{t("eq.count", { n: groups.reduce((n, g) => n + g.pairs.length, 0) })}</p>
      )}
      {pairs && !groups.length && <p className="muted">{t("eq.none")}</p>}
      {groups.length > 0 && (
        <table className="options-table eq-table">
          <thead><tr><th scope="col">{t("eq.colLinux")}</th><th scope="col">{t("eq.colWindows")}</th><th scope="col">{t("eq.colNote")}</th></tr></thead>
          <tbody>
            {groups.map((group) => group.pairs.map((pair, index) => (
              <tr key={`${pair.linux_variant_id}-${pair.windows_variant_id}`}>
                {index === 0 && (
                  <th scope="rowgroup" rowSpan={group.pairs.length}>
                    <button type="button" className="link" onClick={(e) => onOpenVariant(group.linuxId, e.currentTarget)}>
                      <code>{group.linuxName}</code>
                    </button>
                    <Localized as="p" className="muted small" hu={group.summaryHu} en={group.summaryEn} />
                  </th>
                )}
                <td>
                  <button type="button" className="link" onClick={(e) => onOpenVariant(pair.windows_variant_id, e.currentTarget)}>
                    <code>{pair.windows_name}</code>
                  </button>{" "}
                  <span className="badge badge-platform">{pair.windows_shell === "cmd" ? "CMD" : "PowerShell"}</span>
                </td>
                <td><Localized hu={pair.note_hu} en={pair.note_en} /></td>
              </tr>
            )))}
          </tbody>
        </table>
      )}
    </section>
  );
}
