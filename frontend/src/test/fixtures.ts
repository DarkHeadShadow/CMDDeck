// Tesztadatok az API válaszainak alakjában (a valódi katalógus rövidített mása).

import type { Category, CategorySheet, ComposerDefinition, SheetEntry, SourceDocument, VariantSheet } from "../types";

export const lsblkEntry: SheetEntry = {
  tool_id: "lsblk",
  name: "lsblk",
  origin: "builtin",
  favorite: false,
  summary_hu: "Blokkeszközök listázása.",
  summary_en: "List block devices.",
  variant_id: "lsblk@linux",
  platforms: ["linux"],
  syntax: "lsblk [kapcsolók] [eszköz…]",
  syntax_en: "lsblk [options] [device…]",
  key_options: [
    { flag: "-f, --fs", hu: "Fájlrendszer-adatok", en: "File system data" },
    { flag: "-o, --output", hu: "Oszlopok megadása", en: "Choose columns" },
  ],
  examples: [{
    id: 11, command: "lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE", desc_hu: "Lemezek fő adatai", desc_en: "Main disk data",
    expected_hu: "", expected_en: "", effects: ["read"], forensic: "no_modify", review_status: "untested",
    license: "", origin: "catalog", origin_label: "Beépített katalógus",
  }],
  version: "util-linux 2.38",
  status: "catalog",
  effects: ["read"],
  forensic: "no_modify",
};

export const rmEntry: SheetEntry = {
  ...lsblkEntry, tool_id: "rm", name: "rm", variant_id: "rm@linux", summary_hu: "Törlés.",
  examples: [{ ...lsblkEntry.examples[0], command: "rm -i a.log", effects: ["file_write", "data_loss"] }],
  effects: ["data_loss", "file_write"],
};

export const categories: Category[] = [
  { id: "linux", parent_id: null, name_hu: "Linux", name_en: "Linux", color: "green", icon: "🐧", entry_count: 0,
    origin: "builtin",
    children: [{ id: "linux-disks", parent_id: "linux", name_hu: "Lemezek", name_en: "Disks", color: "green",
      icon: "💽", entry_count: 1, origin: "builtin", children: [] }] },
  { id: "windows", parent_id: null, name_hu: "Windows", name_en: "Windows", color: "blue", icon: "🪟", entry_count: 0,
    origin: "builtin", children: [] },
];

export const linuxSheet: CategorySheet = {
  category: categories[0],
  os: "linux",
  sections: [{ category: categories[0].children[0], entries: [lsblkEntry] }],
};

export const lsblkSheet: VariantSheet = {
  tool: { id: "lsblk", name: "lsblk", aliases: ["lemezek"], summary_hu: "Blokkeszközök listázása.", summary_en: "",
    origin: "builtin" },
  favorite: false,
  notes: [],
  variant: { id: "lsblk@linux", os: "linux", distro: null, shell: "bash", package: "util-linux",
    syntax: "lsblk [kapcsolók] [eszköz…]", syntax_en: "lsblk [options] [device…]", module_name: null },
  version: "util-linux 2.38",
  key_options: lsblkEntry.key_options,
  platforms: ["linux"],
  other_variants: [],
  categories: [{ id: "linux-disks", name_hu: "Lemezek", name_en: "Disks", color: "green", icon: "💽",
    origin: "builtin", link_origin: "builtin" }],
  status: "catalog",
  sources: [
    { id: 1, variant_id: "lsblk@linux", kind: "man", command: "man 8 lsblk", status: "ok", runtime: "", lang: "en",
      encoding: "utf-8", sha256: "a".repeat(64), size_bytes: 100, collected_at_utc: "2026-12-12T00:00:00+00:00",
      license: "own", origin: "sample", verified_locally: false,
      program_version: null, exit_code: null, collector_id: null, change: null },
    { id: 2, variant_id: "lsblk@linux", kind: "program_help", command: "lsblk --help", status: "ok", runtime: "",
      lang: "en", encoding: "utf-8", sha256: "b".repeat(64), size_bytes: 80,
      collected_at_utc: "2026-12-12T00:00:00+00:00", license: "own", origin: "sample", verified_locally: false,
      program_version: null, exit_code: null, collector_id: null, change: null },
  ],
  primary_source_id: 1,
  options_source_id: 1,
  options: [
    { short_form: "-f", long_form: "--fs", value_type: null, desc_en: "Output info about filesystems.", desc_hu: "", start_line: 3 },
    { short_form: "-J", long_form: "--json", value_type: null, desc_en: "Use JSON output format.", desc_hu: "", start_line: 5 },
  ],
  option_rows: [
    { flag: "-f, --fs", hu: "Fájlrendszer-adatok", text_en: "File system data", en: "Output info about filesystems.", value_type: null,
      key: true, verified: true, section: "DESCRIPTION" },
    { flag: "-x, --sort", hu: "Rendezés oszlop szerint", text_en: "", en: "", value_type: null, key: true, verified: false, section: null },
    { flag: "-J, --json", hu: "", text_en: "", en: "Use JSON output format.", value_type: null, key: false, verified: null, section: "DESCRIPTION" },
  ],
  source_syntax: { source_id: 1, section: "SYNOPSIS", text: "lsblk [options] [device...]" },
  local_version: null,
  verification: { local_sources: [] },
  explanations: {
    overview: [{ tab: "overview", author: "CMDDeck katalógus", review_status: "draft", origin: "catalog", text: "Az lsblk blokkeszközöket mutat." }],
    errors: [{ tab: "errors", author: "CMDDeck katalógus", review_status: "draft", origin: "catalog", text: "32: nincs ilyen eszköz." }],
  },
  examples: lsblkEntry.examples,
  equivalents: [{ note_hu: "Kötetek: Get-Volume", note_en: "Volumes: Get-Volume", variant_id: "get-disk@windows", os: "windows", name: "Get-Disk" }],
  composers: [{ id: "lsblk-columns", title_hu: "lsblk oszlopválasztó", title_en: "lsblk column picker" }],
};

export const manDocument: SourceDocument = {
  ...lsblkSheet.sources[0],
  display_text: "",
  sections: [
    { name: "SYNOPSIS", ord: 0, start_line: 1, text: "       lsblk [options] [device...]" },
    { name: "DESCRIPTION", ord: 1, start_line: 4, text: "<script>alert('x')</script> <b>not bold</b>" },
  ],
  options: lsblkSheet.options,
};

export const lsblkComposer: ComposerDefinition = {
  id: "lsblk-columns",
  variant_id: "lsblk@linux",
  title_hu: "lsblk oszlopválasztó",
  shell: "bash",
  program: "lsblk",
  parts: [
    { id: "nodeps", type: "flag", flag: "-d", label_hu: "Csak lemezek", default: false },
    { id: "columns", type: "list_option", option: "-o", label_hu: "Oszlopok", choices: [
      { value: "NAME", label_hu: "Eszköznév", default: true },
      { value: "SIZE", label_hu: "Méret", default: true },
      { value: "UUID", label_hu: "UUID" },
      { value: "FSUSE%", label_hu: "Foglaltság", available: false, reason_hu: "nem igazolt" },
    ] },
  ],
};
