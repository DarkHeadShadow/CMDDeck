// Az API válaszainak típusai (backend/cmddeck/queries.py és api.py szerint).

export type Platform = "linux" | "debian" | "ubuntu" | "kali" | "windows";
export type Effect =
  | "read" | "file_write" | "state_change" | "network_send" | "elevated" | "data_loss" | "sensitive";
export type Forensic = "no_modify" | "may_modify";
export type EntryStatus =
  | "recheck" | "verified_local" | "help_not_updated" | "not_installed" | "not_collectable"
  | "imported" | "catalog" | "user";

export interface CollectionResult {
  collector_id: string;
  variant_id: string;
  runtime: string;
  status: string;
  message: string;
  source_id: number | null;
  change_id: number | null;
}

export interface CollectionRun {
  id: number;
  started_at: string;
  finished_at: string | null;
  running: boolean;
  result: { state: string; counts: Record<string, number> } | null;
  results: CollectionResult[];
}
export type Origin = "catalog" | "sample" | "collected" | "imported" | "user";
/** Program / kategória eredete: beépített (katalógus) vagy saját (M7). */
export type ItemOrigin = "builtin" | "user";

export interface Meta {
  version: string;
  schema_version: number;
  running_os: "linux" | "windows";
  running_distro: string | null;
  /** "server": közös katalógus (LXC), bejelentkezéssel; "local": egyfelhasználós helyi app. */
  mode?: "server" | "local";
}

export type Role = "reader" | "editor";

export interface SessionUser {
  username: string;
  role: Role;
}

export interface SessionInfo {
  csrf_token: string;
  mode: "server" | "local";
  user: SessionUser | null;
}

export interface Category {
  id: string;
  parent_id: string | null;
  name_hu: string;
  name_en: string;
  color: string;
  icon: string;
  /** A sheet tetején megjelenő figyelmeztetés (pl. képalkotás: if=/of= ellenőrzése). */
  warning_hu?: string | null;
  warning_en?: string | null;
  entry_count: number;
  origin: ItemOrigin;
  children: Category[];
}

export interface KeyOption {
  flag: string;
  hu: string;
  /** A kiemelt kapcsoló saját angol magyarázata (katalógus). */
  en?: string;
}

export interface Example {
  /** Adatbázis-azonosító; saját példa szerkesztéséhez és törléséhez. */
  id: number;
  command: string;
  desc_hu: string;
  desc_en: string;
  expected_hu: string;
  expected_en: string;
  /** Üres lista: a hatás nincs besorolva (pl. tldr-ből importált példa). */
  effects: Effect[];
  forensic: Forensic | null;
  review_status: "untested" | "tested" | "recheck";
  /** Hol és mikor próbáltuk ki (csak 'tested' példánál). */
  tested_note_hu?: string | null;
  tested_note_en?: string | null;
  /** Példánkénti licenc; tldr-példánál „CC-BY-4.0”. */
  license: string;
  origin: Origin;
  /** Az adathalmaz címkéje, pl. „tldr 2.3”. */
  origin_label: string;
}

export interface SheetEntry {
  tool_id: string;
  name: string;
  origin: ItemOrigin;
  favorite: boolean;
  summary_hu: string;
  summary_en: string;
  variant_id: string;
  platforms: string[];
  syntax: string;
  /** Angol helyőrzőkkel; üres, ha azonos a magyarral. */
  syntax_en: string;
  key_options: KeyOption[];
  examples: Example[];
  version: string;
  status: EntryStatus;
  /** Importált forrás eredete, pl. „Kali 2026.2”. */
  status_detail?: string | null;
  effects: Effect[];
  /** Összesített forenzikus címke a mutatott példákból. */
  forensic: Forensic | null;
}

export interface CategorySheet {
  category: Category;
  /** Saját gyökérkategóriánál null: vegyes, minden platform látszik. */
  os: "linux" | "windows" | null;
  sections: { category: Category; entries: SheetEntry[] }[];
}

export interface SourceMeta {
  id: number;
  variant_id: string;
  kind: string;
  command: string;
  status: string;
  runtime: string;
  lang: string;
  encoding: string;
  sha256: string;
  size_bytes: number;
  collected_at_utc: string;
  license: string;
  origin: Origin;
  /** Az adathalmaz címkéje, importnál a forrásgép: „Kali 2026.2”. */
  origin_label?: string | null;
  verified_locally: boolean;
  program_version: string | null;
  exit_code: number | null;
  collector_id: string | null;
  /** A forrást létrehozó, még tudomásul nem vett dokumentációváltozás. */
  change: { id: number; old_source_id: number | null; detected_at: string } | null;
}

/** Igazolás: true = a helyi súgóban szerepel; false = van helyi súgó, de nem szerepel;
 *  null = nincs helyi súgó, nem igazolható. */
export type Verified = boolean | null;

export interface OptionRow {
  flag: string;
  hu: string;
  /** A kiemelt kapcsoló katalógusbeli angol magyarázata (az angol felületen). */
  text_en: string;
  /** Az eredeti (angol) súgó szövege. */
  en: string;
  value_type: string | null;
  key: boolean;
  verified: Verified;
  section: string | null;
}

export interface LocalSource {
  id: number;
  kind: string;
  runtime: string;
  command: string;
  program_version: string | null;
  collected_at_utc: string;
}

export interface DocChange {
  id: number;
  old_source_id: number | null;
  new_source_id: number;
  detected_at: string;
  acknowledged_at: string | null;
  variant_id: string;
  kind: string;
  runtime: string;
  program_version: string | null;
  tool_name: string;
  os: "linux" | "windows";
  added: number;
  removed: number;
}

export interface SourceOption {
  short_form: string | null;
  long_form: string | null;
  value_type: string | null;
  desc_en: string;
  desc_hu: string;
  start_line: number;
}

export interface SourceSection {
  name: string;
  ord: number;
  start_line: number;
  text: string;
}

export interface SourceDocument extends SourceMeta {
  display_text: string;
  sections: SourceSection[];
  options: SourceOption[];
}

export interface Explanation {
  id?: number;
  tab: "overview" | "outputs" | "errors";
  author: string;
  review_status: "draft" | "reviewed" | "recheck";
  origin: Origin;
  text: string;
}

export interface Equivalent {
  note_hu: string;
  note_en: string;
  variant_id: string;
  os: "linux" | "windows";
  name: string;
}

export interface VariantSheet {
  tool: { id: string; name: string; aliases: string[]; summary_hu: string; summary_en: string; origin: ItemOrigin };
  favorite: boolean;
  notes: Note[];
  variant: {
    id: string; os: "linux" | "windows"; distro: string | null; shell: string;
    package: string | null; syntax: string; syntax_en: string; module_name: string | null;
  };
  version: string;
  key_options: KeyOption[];
  platforms: string[];
  other_variants: { id: string; os: string; distro: string | null; shell: string }[];
  categories: {
    id: string; name_hu: string; name_en: string; color: string; icon: string;
    origin: ItemOrigin; link_origin: ItemOrigin;
  }[];
  status: EntryStatus;
  status_detail?: string | null;
  sources: SourceMeta[];
  primary_source_id: number | null;
  options_source_id: number | null;
  options: SourceOption[];
  option_rows: OptionRow[];
  source_syntax: { source_id: number; section: string; text: string } | null;
  local_version: string | null;
  verification: { local_sources: LocalSource[] };
  explanations: Partial<Record<Explanation["tab"], Explanation[]>>;
  examples: Example[];
  equivalents: Equivalent[];
  composers: { id: string; title_hu: string; title_en: string }[];
}

export interface DiffResult {
  left_id: number;
  right_id: number;
  changed_lines: number;
  lines: { op: "same" | "added" | "removed"; text: string }[];
}

export interface ComposerChoice {
  value: string;
  label_hu: string;
  label_en?: string;
  default?: boolean;
  available?: boolean;
  reason_hu?: string;
  reason_en?: string;
  verified?: Verified;
}

interface Verifiable { available?: boolean; reason_hu?: string; reason_en?: string; verified?: Verified }
interface Labelled { label_hu: string; label_en?: string }

export type ComposerPart =
  | ({ id: string; type: "literal"; value: string } & Verifiable)
  | ({ id: string; type: "flag"; flag: string; default?: boolean } & Labelled & Verifiable)
  | ({ id: string; type: "list_option"; option: string; choices: ComposerChoice[] } & Labelled)
  | ({ id: string; type: "pipe_select"; cmdlet: string; choices: ComposerChoice[] } & Labelled)
  | ({ id: string; type: "value"; value_type: string; placeholder?: string; required?: boolean;
       option?: string } & Labelled & Verifiable);

export interface ComposerDefinition {
  id: string;
  variant_id: string;
  title_hu: string;
  title_en?: string;
  shell: "bash" | "cmd" | "powershell";
  program: string;
  parts: ComposerPart[];
  verification?: { mode: "local" | "none"; sources: LocalSource[]; note_hu: string; note_en: string };
}

export type Selection = Record<string, string[] | boolean | string>;

export interface Composition {
  command: string;
  effects: Effect[];
  warnings_hu: string[];
  warnings_en: string[];
}

export interface Dataset {
  id: string;
  kind: Origin;
  label: string;
  os: string | null;
  host_fingerprint: string;
  created_at: string;
  source_count: number;
  is_local: boolean;
}

export interface ImportPreview {
  import_id: string;
  label: string;
  dataset_id: string;
  created_at_utc: string;
  bundle_sha256: string;
  machine: { fingerprint: string; os: string; distro: string | null; distro_version: string | null;
             pretty_name: string | null; arch: string | null };
  producer: Record<string, string>;
  counts: Partial<Record<"new" | "changed" | "unchanged", number>>;
  skipped: { variant_id: string; kind: string; reason_hu: string; reason_en: string }[];
  collection_results: Record<string, number>;
  warnings: string[];
  warnings_en: string[];
  items: { variant_id: string; kind: string; runtime: string; program_version: string | null;
           state: "new" | "changed" | "unchanged"; size_bytes: number }[];
}

export interface ImportResult {
  dataset_id: string;
  label: string;
  counts: Record<string, number>;
}

/** Egy Linux ↔ Windows megfeleltetés (a megfeleltetési nézethez). */
export interface EquivalentPair {
  note_hu: string;
  note_en: string;
  linux_variant_id: string;
  linux_name: string;
  linux_summary_hu: string;
  linux_summary_en: string;
  windows_variant_id: string;
  windows_name: string;
  windows_shell: "cmd" | "powershell";
}

export interface TldrPreview {
  import_id: string;
  release: string;
  label: string;
  dataset_id: string;
  pages: number;
  translated_pages: number;
  matched_pages: number;
  variants: number;
  examples: number;
  unmatched_pages: number;
  skipped_files: number;
  license: string;
  attribution: string;
}

// ------------------------------------------------------------ saját tartalom (M7)

export interface Note {
  uuid: string;
  text: string;
  created_at: string;
  updated_at: string;
}

/** Saját példa űrlapja (beépített változathoz is adható). */
export interface ExampleForm {
  command: string;
  desc_hu: string;
  desc_en: string;
  effects: Effect[];
  forensic: Forensic | null;
}

export interface VariantForm {
  os: "linux" | "windows";
  distro: "debian" | "ubuntu" | "kali" | null;
  shell: "bash" | "cmd" | "powershell";
  syntax: string;
  examples: ExampleForm[];
}

/** Saját program: a szerkesztő és az export ugyanezt az alakot használja. */
export interface ToolForm {
  id?: string;
  name: string;
  aliases: string[];
  summary_hu: string;
  summary_en: string;
  overview_hu: string;
  categories: string[];
  variants: VariantForm[];
}

export interface CategoryForm {
  name_hu: string;
  name_en: string;
  color: string;
  icon: string;
  parent_id: string | null;
}

export type UserSection = "categories" | "tools" | "examples" | "category_links" | "notes" | "favorites";

export interface UserImportProblem {
  section: UserSection;
  id: string;
  /** invalid, builtin_id, unknown_parent, unknown_variant, missing_ref, local_newer, id_conflict */
  code: string;
  detail_hu: string;
  detail_en: string;
}

export interface UserImportResult {
  counts: Record<UserSection, { new: number; updated: number; unchanged: number; skipped: number }>;
  problems: UserImportProblem[];
  created_at_utc?: string | null;
  app_version?: string | null;
}

export interface UserImportPreview extends UserImportResult {
  import_id: string;
}

// ------------------------------------------------------------ vezetett folyamatok (M9)

export interface GuideStep {
  title_hu: string; title_en: string; text_hu: string; text_en: string;
  command?: string; variant_id?: string; effects?: Effect[]; forensic?: Forensic;
  expect_hu?: string; expect_en?: string;
}
export interface GuideSummary {
  id: string; icon: string; os: "linux" | "windows"; category?: string;
  title_hu: string; title_en: string; summary_hu: string; summary_en: string;
  warning_hu?: string; warning_en?: string; step_count: number;
}
export interface Guide extends Omit<GuideSummary, "step_count"> { steps: GuideStep[] }

// ------------------------------------------------------------ verziók és AI-piszkozat (M10)

export interface VersionColumn {
  source_id: number; runtime: string; program_version: string | null; collected_at_utc: string;
  origin: Origin; origin_label: string; sha256: string;
}
export interface VersionRow {
  key: string; short_form: string | null; long_form: string | null; desc_en: string;
  present: boolean[]; changed: boolean; differs: boolean;
}
export interface VersionGroup { kind: string; columns: VersionColumn[]; rows: VersionRow[]; differing: number }
export interface VersionMatrix { variant_id: string; groups: VersionGroup[] }
export interface OllamaSettings { enabled: boolean; url: string; model: string }
export interface AiDraft { variant_id: string; tab: Explanation["tab"]; model: string; text: string; source_sha256: string | null }
