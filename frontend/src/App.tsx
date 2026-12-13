import { BrandIcon, CategoryIcon, LOGO } from "./brand";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, errorText, onUnauthorized } from "./api";
import { SettingsPanel } from "./components/AiBits";
import { CategoryTree, FAVORITES_ID } from "./components/CategoryTree";
import { ChangesPanel } from "./components/ChangesPanel";
import { CollectButton } from "./components/CollectButton";
import { Datasheet } from "./components/Datasheet";
import { EquivalentsPanel } from "./components/EquivalentsPanel";
import { ImportPanel } from "./components/ImportPanel";
import { LoginScreen } from "./components/LoginScreen";
import { GUIDES_ID, GuidesView } from "./components/GuidesView";
import { EntryGrid } from "./components/SheetView";
import { ToolEditor } from "./components/ToolEditor";
import { CategoryEditor } from "./components/UserBits";
import { Localized, translate, useI18n, type Lang } from "./i18n";
import { codeLabel, PLATFORMS } from "./labels";
import { CanEditContext } from "./session";
import type { Category, CategoryForm, CategorySheet, Forensic, GuideSummary, Meta, Platform, SessionInfo, SheetEntry, VariantSheet } from "./types";

type Phase = { kind: "loading" } | { kind: "ready" } | { kind: "error"; error: unknown } | { kind: "closed" }
  | { kind: "login"; expired: boolean };
type Panel = "sheet" | "changes" | "import" | "equivalents" | "editor" | "category" | "settings";

/** A Kedvencek nézet álkategóriája (a sheet-megjelenítés így közös a valódi kategóriákkal). */
const favoritesCategory = (count: number): Category => ({
  id: FAVORITES_ID, parent_id: null, name_hu: translate("hu", "fav.title"), name_en: translate("en", "fav.title"),
  color: "yellow", icon: "★", entry_count: count, origin: "builtin", children: [],
});

export function App() {
  const { t, pick, lang, setLang } = useI18n();
  const [phase, setPhase] = useState<Phase>({ kind: "loading" });
  const [meta, setMeta] = useState<Meta | null>(null);
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [tree, setTree] = useState<Category[]>([]);
  const [categoryId, setCategoryId] = useState<string | null>(null);
  const [platform, setPlatform] = useState<Platform | "">("");
  // Forenzikus szűrő (terv 4.: „szűrhető minden kategóriában”): a sheetre és a keresésre is hat.
  const [forensic, setForensic] = useState<Forensic | "">("");
  const [query, setQuery] = useState("");
  const [sheet, setSheet] = useState<CategorySheet | null>(null);
  const [results, setResults] = useState<SheetEntry[] | null>(null);
  const [datasheet, setDatasheet] = useState<VariantSheet | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  // A középső terület nézete: sheet / találatok (alap), változások, import, megfeleltetés.
  const [panel, setPanel] = useState<Panel>("sheet");
  const togglePanel = (next: Exclude<Panel, "sheet">) => setPanel((current) => (current === next ? "sheet" : next));
  const [pendingChanges, setPendingChanges] = useState(0);
  // Saját parancs szerkesztője: null = új parancs; saját kategória űrlapja: editId nélkül új.
  const [editorToolId, setEditorToolId] = useState<string | null>(null);
  const [categoryEdit, setCategoryEdit] = useState<{ editId?: string; initial?: CategoryForm } | null>(null);
  const opener = useRef<HTMLElement | null>(null);
  // Vezetett folyamatok (M9): a kiválasztott folyamat és a lista (a sheetek kapcsolódó linkjeihez).
  const [guideId, setGuideId] = useState<string | null>(null);
  const [guides, setGuides] = useState<GuideSummary[]>([]);

  // Az adatok betöltése (indításkor, illetve szerver módban sikeres belépés után).
  const loadAll = useCallback(async (info: SessionInfo) => {
    setSession(info);
    if (info.mode === "server" && !info.user) { setPhase({ kind: "login", expired: false }); return; }
    const [m, categories] = await Promise.all([api.meta(), api.categories()]);
      setMeta(m);
      setTree(categories);
      // Alapból a futtató rendszer kategóriája nyílik meg.
      setCategoryId(categories.find((c) => c.id === m.running_os)?.id ?? categories[0]?.id ?? null);
      setPhase({ kind: "ready" });
      api.guides().then(setGuides).catch(() => setGuides([]));
  }, []);

  useEffect(() => {
    api.startSession().then(loadAll).catch((error: unknown) => setPhase({ kind: "error", error }));
  }, [loadAll]);

  // Szerver módban a menet közbeni 401 (lejárt, letiltott fiók) a belépőképernyőre visz.
  const serverMode = session?.mode === "server";
  useEffect(() => {
    if (!serverMode) return;
    onUnauthorized(() => { setDatasheet(null); setPhase({ kind: "login", expired: true }); });
    return () => onUnauthorized(null);
  }, [serverMode]);
  const logout = () => {
    api.logout().catch(() => undefined).finally(() => {
      setDatasheet(null);
      setSession({ csrf_token: "", mode: "server", user: null });
      setPhase({ kind: "login", expired: false });
    });
  };

  useEffect(() => {
    if (phase.kind !== "ready" || !categoryId) return;
    if (categoryId === GUIDES_ID) { setSheet(null); return; }
    if (categoryId === FAVORITES_ID) {
      api.favorites(platform || undefined, forensic || undefined).then((entries) => {
        const category = favoritesCategory(entries.length);
        setSheet({ category, os: null, sections: [{ category, entries }] });
      });
      return;
    }
    api.sheet(categoryId, platform || undefined, forensic || undefined).then(setSheet)
      // Törölt saját kategória: vissza a futtató rendszer kategóriájára.
      .catch(() => setCategoryId(meta?.running_os ?? null));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- a meta csak tartalékhoz kell
  }, [phase.kind, categoryId, platform, forensic, refreshKey]);

  useEffect(() => {
    if (phase.kind !== "ready") return;
    if (!query.trim()) { setResults(null); return; }
    const timer = setTimeout(() => api.search(query, platform || undefined, forensic || undefined).then(setResults), 150);
    return () => clearTimeout(timer);
  }, [phase.kind, query, platform, forensic, refreshKey]);

  const openVariant = useCallback(async (variantId: string, from?: HTMLElement) => {
    if (from) opener.current = from;
    setDatasheet(await api.variant(variantId));
  }, []);

  // Gyűjtés, import vagy saját tartalom változása után a sheet, a fa (darabszámok) és a
  // nyitott adatlap is frissül.
  const refreshAfterCollection = useCallback(() => {
    setRefreshKey((k) => k + 1);
    api.categories().then(setTree).catch(() => undefined);
  }, []);
  // A szerkesztő a középső területen nyílik; a nyitott adatlapot bezárjuk, mert keskeny
  // kijelzőn az adatlap teljes képernyős réteg, és eltakarná. Mentés után újra megnyílik.
  const openEditor = (toolId: string | null) => { setDatasheet(null); setEditorToolId(toolId); setPanel("editor"); };
  const deleteCategory = async (category: Category) => {
    if (!window.confirm(t("cat.confirmDelete", { name: pick(category.name_hu, category.name_en) }))) return;
    await api.deleteCategory(category.id);
    setCategoryId(meta?.running_os ?? null);
    refreshAfterCollection();
  };

  // Függő dokumentációváltozások száma a fejléc gombjához (gyűjtés és tudomásulvétel után frissül).
  useEffect(() => {
    if (phase.kind !== "ready") return;
    api.changes(true).then((list) => setPendingChanges(list.length)).catch(() => setPendingChanges(0));
  }, [phase.kind, refreshKey]);
  const openVariantId = datasheet?.variant.id;
  useEffect(() => {
    // Ha közben törölték (saját parancs), az adatlap bezárul.
    if (refreshKey && openVariantId) api.variant(openVariantId).then(setDatasheet).catch(() => setDatasheet(null));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- csak gyűjtés után töltünk újra
  }, [refreshKey]);

  const closeDatasheet = () => {
    setDatasheet(null);
    opener.current?.focus(); // bezáráskor a fókusz visszakerül a megnyitó gombra
  };

  if (phase.kind === "login") {
    return <LoginScreen expired={phase.expired} onLoggedIn={(info) => {
      setPhase({ kind: "loading" });
      loadAll(info).catch((error: unknown) => setPhase({ kind: "error", error }));
    }} />;
  }
  if (phase.kind === "closed") return <main className="center"><p>{t("app.closed")}</p></main>;
  if (phase.kind === "error") {
    const message = phase.error instanceof ApiError && phase.error.status === 401
      ? t("app.noSession") : t("app.unreachable", { error: errorText(phase.error, lang) });
    return <main className="center"><p className="error">{message}</p></main>;
  }
  if (phase.kind === "loading" || !meta) return <main className="center"><p className="muted">{t("app.loading")}</p></main>;

  const noEntries = t(forensic ? "sheet.noEntriesForensic" : "sheet.noEntries");
  const user = session?.user ?? null;
  // Helyi módban minden szerkeszthető; szerver módban csak a szerkesztő szerep módosíthat.
  const canEdit = !serverMode || user?.role === "editor";
  return (
    <CanEditContext.Provider value={canEdit}>
    <div className="app">
      <header className="topbar">
        <h1 className="logo"><img src={LOGO.horizontal} alt="CMDDeck 2.0" className="logo-img" /></h1>
        <label className="search">
          <span className="visually-hidden">{t("header.search")}</span>
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)}
                 placeholder={t("header.searchPlaceholder")} />
        </label>
        <label className="platform-filter">
          <span className="visually-hidden">{t("header.platform")}</span>
          <select value={platform} onChange={(e) => setPlatform(e.target.value as Platform | "")}>
            <option value="">{t("header.allPlatforms")}</option>
            {PLATFORMS.map((p) => <option key={p} value={p}>{codeLabel(t, "platform", p)}</option>)}
          </select>
        </label>
        <label className="platform-filter">
          <span className="visually-hidden">{t("header.forensic")}</span>
          <select value={forensic} onChange={(e) => setForensic(e.target.value as Forensic | "")}>
            <option value="">{t("header.forensicAll")}</option>
            <option value="no_modify">{t("header.forensicNoModify")}</option>
            <option value="may_modify">{t("header.forensicMayModify")}</option>
          </select>
        </label>
        <span className="lang" role="group" aria-label={t("header.language")}>
          {(["hu", "en"] as Lang[]).map((code) => (
            <button key={code} type="button" className="btn" lang={code} aria-pressed={lang === code}
                    onClick={() => setLang(code)}>{code.toUpperCase()}</button>
          ))}
        </span>
        <span className="badge badge-host" title={t("header.runningOnTitle")}>
          {t("header.runningOn", { os: codeLabel(t, "platform", meta.running_os) })}
          {meta.running_distro ? ` (${meta.running_distro})` : ""}
        </span>
        {canEdit && <CollectButton onFinished={refreshAfterCollection} />}
        {canEdit && <button type="button" className="btn" aria-pressed={panel === "editor" && !editorToolId}
                onClick={() => openEditor(null)}>{t("header.newTool")}</button>}
        <button type="button" className="btn" aria-pressed={panel === "equivalents"}
                onClick={() => togglePanel("equivalents")}>{t("header.equivalents")}</button>
        {canEdit && <button type="button" className="btn" aria-pressed={panel === "import"} onClick={() => togglePanel("import")}>
          {t("header.import")}
        </button>}
        <button type="button" className="btn" aria-pressed={panel === "changes"} onClick={() => togglePanel("changes")}>
          {t("header.changes")}{pendingChanges > 0 && <span className="badge badge-status-recheck"> {pendingChanges}</span>}
        </button>
        {canEdit && <button type="button" className="btn" aria-pressed={panel === "settings"} onClick={() => togglePanel("settings")}>
          ⚙ {t("settings.title")}
        </button>}
        <button type="button" className="btn" onClick={() => window.print()}>{t("header.print")}</button>
        {serverMode ? (
          <>
            {user && (
              <span className="badge badge-user" title={t("header.userTitle", { user: user.username, role: t(`role.${user.role}`) })}>
                👤 {user.username} · {t(`role.${user.role}`)}
              </span>
            )}
            <button type="button" className="btn" onClick={logout}>{t("header.logout")}</button>
          </>
        ) : (
          <button type="button" className="btn btn-danger"
                  onClick={() => api.shutdown().finally(() => setPhase({ kind: "closed" }))}>{t("header.quit")}</button>
        )}
      </header>

      <div className="layout">
        <CategoryTree roots={tree} selectedId={categoryId} runningOs={meta.running_os}
                      onSelect={(id) => { setCategoryId(id); setGuideId(null); setQuery(""); setPanel("sheet"); }}
                      onNewCategory={canEdit ? () => { setCategoryEdit({}); setPanel("category"); } : undefined} />
        <main className="sheet" aria-live="polite">
          {panel === "editor" ? (
            <ToolEditor key={editorToolId ?? "new"} tree={tree} toolId={editorToolId}
                        categoryId={sheet?.category.origin === "user" ? sheet.category.id : null}
                        onCancel={() => setPanel("sheet")}
                        onDeleted={() => { setDatasheet(null); setPanel("sheet"); refreshAfterCollection(); }}
                        onSaved={(variantId) => {
                          setPanel("sheet");
                          refreshAfterCollection();
                          if (variantId) openVariant(variantId);
                        }} />
          ) : panel === "category" && categoryEdit ? (
            <CategoryEditor key={categoryEdit.editId ?? "new"} tree={tree} editId={categoryEdit.editId}
                            initial={categoryEdit.initial}
                            onCancel={() => setPanel("sheet")}
                            onSaved={(id) => { setCategoryId(id); setPanel("sheet"); refreshAfterCollection(); }} />
          ) : panel === "settings" ? (
            <SettingsPanel />
          ) : panel === "import" ? (
            <ImportPanel onImported={refreshAfterCollection} />
          ) : panel === "changes" ? (
            <ChangesPanel refreshKey={refreshKey} onChanged={refreshAfterCollection}
                          onOpenVariant={(id) => openVariant(id)} />
          ) : panel === "equivalents" ? (
            <EquivalentsPanel onOpenVariant={openVariant} />
          ) : (
            <>
              {forensic && (
                <p className="sheet-filter" role="note">
                  🔍 {t("sheet.forensicActive", { label: codeLabel(t, "forensic", forensic) })}
                </p>
              )}
              {results ? (
                <>
                  <h2>{t("sheet.results", { n: results.length })}</h2>
                  {results.length
                    ? <EntryGrid entries={results} onOpen={openVariant} onChanged={refreshAfterCollection} />
                    : <p className="muted">{t("sheet.noResults")}</p>}
                </>
              ) : categoryId === GUIDES_ID ? (
                <GuidesView guideId={guideId} platform={platform} onSelect={setGuideId} onOpenVariant={openVariant} />
              ) : sheet && (
                <>
                  <h2 className={`color-${sheet.category.color}`}><CategoryIcon id={sheet.category.id} fallback={sheet.category.icon} /> {pick(sheet.category.name_hu, sheet.category.name_en)}</h2>
                  {sheet.category.origin === "user" && canEdit && (
                    <div className="row sheet-tools">
                      {sheet.os === null && <p className="muted small">{t("cat.mixed")}</p>}
                      <button type="button" className="btn btn-small" onClick={() => openEditor(null)}>{t("header.newTool")}</button>
                      <button type="button" className="btn btn-small" onClick={() => {
                        const c = sheet.category;
                        setCategoryEdit({ editId: c.id, initial: { name_hu: c.name_hu, name_en: c.name_en, color: c.color,
                          icon: c.icon, parent_id: c.parent_id } });
                        setPanel("category");
                      }}>{t("common.edit")}</button>
                      <button type="button" className="btn btn-small btn-danger" onClick={() => deleteCategory(sheet.category)}>
                        {t("common.delete")}
                      </button>
                    </div>
                  )}
                  {sheet.category.id === FAVORITES_ID && !sheet.sections[0]?.entries.length && (
                    <p className="muted">{t("fav.empty")}</p>
                  )}
                  {sheet.category.warning_hu && (
                    <p className="sheet-warning" role="note"><BrandIcon name="warning" /> <Localized hu={sheet.category.warning_hu} en={sheet.category.warning_en} /></p>
                  )}
                  {(() => {
                    const ids = new Set([sheet.category.id, ...sheet.sections.map((s) => s.category.id)]);
                    const related = guides.filter((g) => g.category && ids.has(g.category));
                    return related.length > 0 && (
                      <p className="row guide-related">
                        <span>🧭 {t("guide.related")}</span>
                        {related.map((g) => (
                          <button key={g.id} type="button" className="btn btn-small"
                                  onClick={() => { setCategoryId(GUIDES_ID); setGuideId(g.id); }}>
                            {g.icon} {pick(g.title_hu, g.title_en)}
                          </button>
                        ))}
                      </p>
                    );
                  })()}
                  {sheet.sections.map((section) => (
                    <section key={section.category.id} className="sheet-section" aria-labelledby={`sec-${section.category.id}`}>
                      <h3 id={`sec-${section.category.id}`}><CategoryIcon id={section.category.id} fallback={section.category.icon} /> {pick(section.category.name_hu, section.category.name_en)}</h3>
                      {section.category.warning_hu && section.category.id !== sheet.category.id && (
                        <p className="sheet-warning" role="note"><BrandIcon name="warning" /> <Localized hu={section.category.warning_hu} en={section.category.warning_en} /></p>
                      )}
                      {section.entries.length
                        ? <EntryGrid entries={section.entries} onOpen={openVariant} onChanged={refreshAfterCollection} />
                        : sheet.category.id !== FAVORITES_ID && <p className="muted">{noEntries}</p>}
                    </section>
                  ))}
                </>
              )}
            </>
          )}
        </main>
        {datasheet && (
          <aside className="datasheet-panel">
            <Datasheet sheet={datasheet} onOpenVariant={(id) => openVariant(id)} onClose={closeDatasheet}
                       tree={tree} onChanged={refreshAfterCollection} onEdit={(id) => openEditor(id)} />
          </aside>
        )}
      </div>
    </div>
    </CanEditContext.Provider>
  );
}
