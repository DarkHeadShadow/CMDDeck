// Vékony API-kliens. Minden adat a helyi szerverről jön (azonos eredet, offline).

import type { Lang } from "./i18n";
import type {
  Category, CategorySheet, CollectionRun, ComposerDefinition, Composition, Dataset, DiffResult, DocChange,
  EquivalentPair, Forensic, ImportPreview, ImportResult, Meta, Platform, Selection, SheetEntry, SourceDocument,
  TldrPreview, VariantSheet, CategoryForm, ExampleForm, ToolForm, UserImportPreview, UserImportResult,
  Guide, GuideSummary, VersionMatrix, OllamaSettings, AiDraft, Explanation, SessionInfo,
} from "./types";

/** API-hiba. A szerver magyar (detail) és angol (detail_en) üzenetet is küld. */
export class ApiError extends Error {
  constructor(public status: number, message: string, public messageEn: string = message) {
    super(message);
  }
}

/** Hibaüzenet a választott nyelven (nem API-hibánál a nyers üzenet). */
export function errorText(error: unknown, lang: Lang): string {
  if (error instanceof ApiError) return lang === "en" ? error.messageEn : error.message;
  return error instanceof Error ? error.message : String(error);
}

let csrfToken = "";
// Szerver módban a lejárt/megszűnt munkamenet (401) a belépőképernyőre visz vissza.
let unauthorizedHandler: (() => void) | null = null;
export function onUnauthorized(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.method && init.method !== "GET") {
    // Módosító kérésnél a CSRF-token kötelező (a szerver összeveti a munkamenettel).
    if (!headers.has("Content-Type")) headers.set("Content-Type", "application/json");
    headers.set("X-CMDDeck-CSRF", csrfToken);
  }
  const response = await fetch(path, { ...init, headers, credentials: "same-origin" });
  if (!response.ok) {
    let detail = response.statusText;
    let detailEn = "";
    try {
      const body = await response.json();
      // A FastAPI érvényesítési hibája (422) lista; azt szövegként adjuk tovább.
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? detail);
      detailEn = typeof body.detail_en === "string" ? body.detail_en : "";
    } catch {
      // Nem JSON hibaválasz: marad a státusz szövege.
    }
    if (response.status === 401 && unauthorizedHandler && path !== "/api/v1/login") unauthorizedHandler();
    throw new ApiError(response.status, detail, detailEn || detail);
  }
  return response.json() as Promise<T>;
}

const query = (params: Record<string, string | undefined>) => {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value) search.set(key, value);
  const text = search.toString();
  return text ? `?${text}` : "";
};

export const api = {
  async startSession(): Promise<SessionInfo> {
    const info = await request<SessionInfo>("/api/v1/session");
    csrfToken = info.csrf_token;
    return info;
  },
  async login(username: string, password: string): Promise<SessionInfo> {
    const info = await request<SessionInfo>("/api/v1/login", { method: "POST", body: JSON.stringify({ username, password }) });
    csrfToken = info.csrf_token;
    return info;
  },
  async logout(): Promise<void> {
    try { await request<{ ok: boolean }>("/api/v1/logout", { method: "POST", body: "{}" }); } finally { csrfToken = ""; }
  },
  meta: () => request<Meta>("/api/v1/meta"),
  categories: () => request<Category[]>("/api/v1/categories"),
  sheet: (id: string, platform?: Platform, forensic?: Forensic) =>
    request<CategorySheet>(`/api/v1/categories/${encodeURIComponent(id)}/sheet${query({ platform, forensic })}`),
  search: (q: string, platform?: Platform, forensic?: Forensic) =>
    request<{ items: SheetEntry[] }>(`/api/v1/tools${query({ q, platform, forensic })}`).then((r) => r.items),
  equivalents: () => request<EquivalentPair[]>("/api/v1/equivalents"),
  variant: (id: string) => request<VariantSheet>(`/api/v1/variants/${encodeURIComponent(id)}`),
  source: (id: number) => request<SourceDocument>(`/api/v1/sources/${id}`),
  diff: (left: number, right: number) => request<DiffResult>(`/api/v1/sources/${left}/diff/${right}`),
  composer: (id: string) => request<ComposerDefinition>(`/api/v1/composers/${encodeURIComponent(id)}`),
  compose: (composerId: string, selection: Selection) =>
    request<Composition>("/api/v1/compose", {
      method: "POST",
      body: JSON.stringify({ composer_id: composerId, selection }),
    }),
  startCollection: () =>
    request<{ run_id: number }>("/api/v1/collections", { method: "POST", body: JSON.stringify({ all: true }) }),
  collection: (id: number) => request<CollectionRun>(`/api/v1/collections/${id}`),
  changes: (pending = false) => request<DocChange[]>(`/api/v1/changes${pending ? "?pending=true" : ""}`),
  acknowledgeChange: (id: number) =>
    request<{ ok: boolean }>(`/api/v1/changes/${id}/acknowledge`, { method: "POST", body: "{}" }),
  /** A csomagot szövegként küldjük; a szerver ellenőrzi, és csak előnézetet ad. */
  importPreview: (bundleText: string) =>
    request<ImportPreview>("/api/v1/imports/preview", { method: "POST", body: bundleText }),
  /** tldr-kiadás zipje bináris törzsként; a szerver csak olvassa és előnézetet ad. */
  tldrPreview: (zip: ArrayBuffer, release?: string) =>
    request<TldrPreview>(`/api/v1/imports/tldr/preview${query({ release })}`, {
      method: "POST", body: zip, headers: { "Content-Type": "application/zip" },
    }),
  importCommit: (importId: string) =>
    request<ImportResult>(`/api/v1/imports/${encodeURIComponent(importId)}/commit`, { method: "POST", body: "{}" }),
  datasets: () => request<Dataset[]>("/api/v1/datasets"),
  deleteDataset: (id: string) =>
    request<{ ok: boolean }>(`/api/v1/datasets/${encodeURIComponent(id)}`, { method: "DELETE" }),
  // ---------------------------------------------------------- verziók, AI-piszkozat (M10)
  versions: (variantId: string) => request<VersionMatrix>(`/api/v1/variants/${encodeURIComponent(variantId)}/versions`),
  ollamaSettings: () => request<OllamaSettings>("/api/v1/settings/ollama"),
  saveOllamaSettings: (settings: OllamaSettings) =>
    request<OllamaSettings>("/api/v1/settings/ollama", { method: "PUT", body: JSON.stringify(settings) }),
  ollamaModels: (url?: string) => request<{ models: string[] }>(`/api/v1/ollama/models${query({ url })}`).then((r) => r.models),
  aiDraft: (variantId: string, tab: Explanation["tab"]) =>
    request<AiDraft>(`/api/v1/variants/${encodeURIComponent(variantId)}/ai-draft`, { method: "POST", body: JSON.stringify({ tab }) }),
  aiApprove: (draft: AiDraft, text: string) =>
    request<{ id: number }>(`/api/v1/variants/${encodeURIComponent(draft.variant_id)}/ai-approve`, {
      method: "POST", body: JSON.stringify({ tab: draft.tab, text, model: draft.model, source_sha256: draft.source_sha256 }),
    }),
  deleteAiText: (id: number) => request<{ ok: boolean }>(`/api/v1/ai-texts/${id}`, { method: "DELETE" }),
  // ---------------------------------------------------------- vezetett folyamatok (M9)
  guides: () => request<GuideSummary[]>("/api/v1/guides"),
  guide: (id: string) => request<Guide>(`/api/v1/guides/${encodeURIComponent(id)}`),
  // ---------------------------------------------------------- saját tartalom (M7)
  favorites: (platform?: Platform, forensic?: Forensic) =>
    request<{ items: SheetEntry[] }>(`/api/v1/favorites${query({ platform, forensic })}`).then((r) => r.items),
  setFavorite: (toolId: string, on: boolean) =>
    request<{ ok: boolean }>(`/api/v1/favorites/${encodeURIComponent(toolId)}`, { method: "PUT", body: JSON.stringify({ on }) }),
  addNote: (toolId: string, text: string) =>
    request<{ uuid: string }>(`/api/v1/tools/${encodeURIComponent(toolId)}/notes`, { method: "POST", body: JSON.stringify({ text }) }),
  updateNote: (uuid: string, text: string) =>
    request<{ ok: boolean }>(`/api/v1/notes/${encodeURIComponent(uuid)}`, { method: "PUT", body: JSON.stringify({ text }) }),
  deleteNote: (uuid: string) =>
    request<{ ok: boolean }>(`/api/v1/notes/${encodeURIComponent(uuid)}`, { method: "DELETE" }),
  createCategory: (form: CategoryForm) =>
    request<{ id: string }>("/api/v1/user/categories", { method: "POST", body: JSON.stringify(form) }),
  updateCategory: (id: string, form: CategoryForm) =>
    request<{ ok: boolean }>(`/api/v1/user/categories/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(form) }),
  deleteCategory: (id: string) =>
    request<{ ok: boolean }>(`/api/v1/user/categories/${encodeURIComponent(id)}`, { method: "DELETE" }),
  linkTool: (categoryId: string, toolId: string, on: boolean) =>
    request<{ ok: boolean }>(`/api/v1/user/categories/${encodeURIComponent(categoryId)}/tools/${encodeURIComponent(toolId)}`,
      { method: "PUT", body: JSON.stringify({ on }) }),
  toolForm: (id: string) => request<ToolForm>(`/api/v1/user/tools/${encodeURIComponent(id)}`),
  saveTool: (form: ToolForm) =>
    request<{ id: string; variant_id: string | null }>(
      form.id ? `/api/v1/user/tools/${encodeURIComponent(form.id)}` : "/api/v1/user/tools",
      { method: form.id ? "PUT" : "POST", body: JSON.stringify(form) }),
  deleteTool: (id: string) =>
    request<{ ok: boolean }>(`/api/v1/user/tools/${encodeURIComponent(id)}`, { method: "DELETE" }),
  addExample: (variantId: string, form: ExampleForm) =>
    request<{ id: number }>(`/api/v1/variants/${encodeURIComponent(variantId)}/examples`, { method: "POST", body: JSON.stringify(form) }),
  updateExample: (id: number, form: ExampleForm) =>
    request<{ ok: boolean }>(`/api/v1/examples/${id}`, { method: "PUT", body: JSON.stringify(form) }),
  deleteExample: (id: number) => request<{ ok: boolean }>(`/api/v1/examples/${id}`, { method: "DELETE" }),
  /** A letöltést a böngésző végzi (azonos eredetű GET, a munkamenet-sütivel). */
  userExportUrl: "/api/v1/user/export",
  userImportPreview: (text: string) =>
    request<UserImportPreview>("/api/v1/user/import/preview", { method: "POST", body: text }),
  userImportCommit: (importId: string) =>
    request<UserImportResult>(`/api/v1/imports/${encodeURIComponent(importId)}/commit`, { method: "POST", body: "{}" }),
  shutdown: () => request<{ ok: boolean }>("/api/v1/shutdown", { method: "POST", body: "{}" }),
};
