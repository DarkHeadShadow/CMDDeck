import { CategoryIcon } from "../brand";
import { useI18n } from "../i18n";
import type { Category } from "../types";
import { GUIDES_ID } from "./GuidesView";

/** A Kedvencek nézet álazonosítója (nem valódi kategória, a fa tetején jelenik meg). */
export const FAVORITES_ID = "__favorites";

interface Props {
  roots: Category[];
  selectedId: string | null;
  runningOs: string;
  onSelect: (id: string) => void;
  /** Saját kategória létrehozása (M7). */
  onNewCategory?: () => void;
}

/** Bal oldali kategóriafa: Kedvencek, rendszer → szakasz, saját kategóriák. Ikon és szöveg együtt azonosít. */
export function CategoryTree({ roots, selectedId, runningOs, onSelect, onNewCategory }: Props) {
  const { t } = useI18n();
  return (
    <nav className="tree" aria-label={t("tree.label")}>
      <ul>
        <li className="tree-root color-yellow">
          <button type="button" className="tree-item" aria-current={selectedId === FAVORITES_ID ? "true" : undefined}
                  onClick={() => onSelect(FAVORITES_ID)}>
            <span aria-hidden="true">★</span>
            <span className="tree-label">{t("fav.title")}</span>
          </button>
        </li>
        <li className="tree-root color-yellow">
          <button type="button" className="tree-item" aria-current={selectedId === GUIDES_ID ? "true" : undefined}
                  onClick={() => onSelect(GUIDES_ID)}>
            <span aria-hidden="true">🧭</span>
            <span className="tree-label">{t("guide.title")}</span>
          </button>
        </li>
        {roots.map((root) => (
          <li key={root.id} className={`tree-root color-${root.color}`}>
            <TreeButton category={root} selected={selectedId === root.id} onSelect={onSelect}>
              {root.id === runningOs && <span className="badge badge-host">{t("tree.runningHost")}</span>}
            </TreeButton>
            <SubTree items={root.children} selectedId={selectedId} onSelect={onSelect} />
          </li>
        ))}
      </ul>
      {onNewCategory && (
        <button type="button" className="btn btn-small tree-new" onClick={onNewCategory}>{t("tree.newCategory")}</button>
      )}
    </nav>
  );
}

/** Alkategóriák; saját kategória alá tetszőleges mélységben kerülhet újabb. */
function SubTree({ items, selectedId, onSelect }: { items: Category[]; selectedId: string | null; onSelect: (id: string) => void }) {
  if (!items.length) return null;
  return (
    <ul>
      {items.map((child) => (
        <li key={child.id}>
          <TreeButton category={child} selected={selectedId === child.id} onSelect={onSelect} />
          <SubTree items={child.children} selectedId={selectedId} onSelect={onSelect} />
        </li>
      ))}
    </ul>
  );
}

function TreeButton({ category, selected, onSelect, children }: {
  category: Category; selected: boolean; onSelect: (id: string) => void; children?: React.ReactNode;
}) {
  const { t, pick } = useI18n();
  return (
    <button
      type="button"
      className="tree-item"
      aria-current={selected ? "true" : undefined}
      onClick={() => onSelect(category.id)}
    >
      <CategoryIcon id={category.id} fallback={category.icon} />
      <span className="tree-label">{pick(category.name_hu, category.name_en)}</span>
      {category.origin === "user" && <span className="badge badge-origin-user">{t("tree.userBadge")}</span>}
      {category.entry_count > 0 && <span className="tree-count">{category.entry_count}</span>}
      {children}
    </button>
  );
}
