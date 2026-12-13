// M5: HU/EN váltás, forenzikus szűrő, Windows–Linux megfeleltetés, tldr-eredet.

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import { App } from "../App";
import { Datasheet } from "../components/Datasheet";
import { I18nProvider } from "../i18n";
import { en } from "../i18n/en";
import { hu } from "../i18n/hu";
import type { EquivalentPair, Example, VariantSheet } from "../types";
import { categories, linuxSheet, lsblkComposer, lsblkEntry, lsblkSheet, manDocument } from "./fixtures";

// Magyar ékezetes betűk: angol felületen a felületi szövegben nem fordulhatnak elő.
const HUNGARIAN_LETTERS = /[áéíóöőúüűÁÉÍÓÖŐÚÜŰ]/;

const pairs: EquivalentPair[] = [
  { note_hu: "CMD-ben: dir", note_en: "In CMD: dir", linux_variant_id: "ls@linux", linux_name: "ls",
    linux_summary_hu: "Könyvtár listázása.", linux_summary_en: "List a directory.",
    windows_variant_id: "get-childitem@windows", windows_name: "Get-ChildItem", windows_shell: "powershell" },
  { note_hu: "", note_en: "", linux_variant_id: "ls@linux", linux_name: "ls",
    linux_summary_hu: "Könyvtár listázása.", linux_summary_en: "List a directory.",
    windows_variant_id: "dir@windows", windows_name: "dir", windows_shell: "cmd" },
  { note_hu: "A Select-String alapból NEM kis-/nagybetű-érzékeny", note_en: "Select-String is NOT case-sensitive by default",
    linux_variant_id: "grep@linux", linux_name: "grep", linux_summary_hu: "Keresés.", linux_summary_en: "Search.",
    windows_variant_id: "select-string@windows", windows_name: "Select-String", windows_shell: "powershell" },
];

beforeEach(() => {
  vi.spyOn(api, "startSession").mockResolvedValue({ csrf_token: "t", mode: "local", user: null });
  vi.spyOn(api, "meta").mockResolvedValue({ version: "2.0.0", schema_version: 5, running_os: "linux", running_distro: null });
  vi.spyOn(api, "categories").mockResolvedValue(categories);
  vi.spyOn(api, "sheet").mockResolvedValue(linuxSheet);
  vi.spyOn(api, "search").mockResolvedValue([lsblkEntry]);
  vi.spyOn(api, "variant").mockResolvedValue(lsblkSheet);
  vi.spyOn(api, "source").mockResolvedValue(manDocument);
  vi.spyOn(api, "composer").mockResolvedValue(lsblkComposer);
  vi.spyOn(api, "compose").mockResolvedValue({ command: "lsblk -o NAME", effects: ["read"], warnings_hu: [], warnings_en: [] });
  vi.spyOn(api, "changes").mockResolvedValue([]);
  vi.spyOn(api, "equivalents").mockResolvedValue(pairs);
});

const renderApp = () => render(<I18nProvider><App /></I18nProvider>);

describe("i18n szótárak", () => {
  it("az angol szótár minden magyar kulcsot tartalmaz, üres és magyar betűs érték nélkül", () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(hu).sort());
    for (const [key, value] of Object.entries(en)) {
      expect(value, key).not.toBe("");
      expect(value, key).not.toMatch(HUNGARIAN_LETTERS);
    }
  });

  it("a paraméterek mindkét nyelven ugyanazok", () => {
    const params = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort();
    for (const key of Object.keys(hu) as (keyof typeof hu)[]) expect(params(en[key]), key).toEqual(params(hu[key]));
  });
});

describe("HU/EN váltás", () => {
  it("EN-re váltva minden felirat angol, a választás megmarad", async () => {
    const user = userEvent.setup();
    renderApp();
    await screen.findByRole("heading", { level: 2, name: /Linux/ });
    await user.click(screen.getByRole("button", { name: "EN" }));
    expect(screen.getByRole("button", { name: "EN" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Quit" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: /Disks/ })).toBeInTheDocument();
    expect(screen.getByText("List block devices.")).toBeInTheDocument();
    expect(screen.getByText("Main disk data")).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("en");
    // Elfogadási feltétel: nyelvváltás után nincs magyar felirat (a placeholder is számít).
    const app = document.querySelector(".app")!;
    expect(app.textContent?.match(/.{0,40}[áéíóöőúüűÁÉÍÓÖŐÚÜŰ].{0,40}/)?.[0] ?? null).toBeNull();
    for (const input of app.querySelectorAll("input")) expect(input.placeholder).not.toMatch(HUNGARIAN_LETTERS);
    expect(window.localStorage.getItem("cmddeck.lang")).toBe("en");
  });

  it("angol felületen a csak magyarul meglévő magyarázat HU jelzéssel, lang=hu attribútummal látszik", async () => {
    render(<I18nProvider lang="en"><Datasheet sheet={lsblkSheet} onOpenVariant={() => undefined} onClose={() => undefined} /></I18nProvider>);
    expect(screen.getByRole("tab", { name: /Overview/ })).toBeInTheDocument();
    expect(screen.getAllByRole("tab").map((t) => t.textContent?.trim())).toEqual([
      "🟢 Overview", "🔵 Syntax", "🟡 Options", "🟣 Examples", "🟠 Outputs", "🔴 Errors", "⚪ Documentation", "⭐ My notes"]);
    const text = screen.getByText(/Az lsblk blokkeszközöket mutat/);
    expect(text).toHaveAttribute("lang", "hu");
    expect(within(text).getByText("HU")).toBeInTheDocument();
  });

  it("a szerver angol hibaüzenetét mutatja angol felületen", async () => {
    vi.spyOn(api, "startSession").mockRejectedValue(new ApiError(500, "Belső hiba", "Internal error"));
    window.localStorage.setItem("cmddeck.lang", "en");
    renderApp();
    expect(await screen.findByText("The local service is not reachable: Internal error")).toBeInTheDocument();
  });
});

describe("Forenzikus szűrő", () => {
  it("a szűrő a sheet- és a keresési kérésbe kerül, és jelzi, hogy aktív", async () => {
    const user = userEvent.setup();
    renderApp();
    await screen.findByRole("heading", { level: 2, name: /Linux/ });
    await user.selectOptions(screen.getByLabelText("Forenzikus szűrő"), "no_modify");
    await waitFor(() => expect(api.sheet).toHaveBeenLastCalledWith("linux", undefined, "no_modify"));
    expect(screen.getByRole("note")).toHaveTextContent("Bizonyítékot nem módosít");
    await user.type(screen.getByRole("searchbox"), "dd");
    await waitFor(() => expect(api.search).toHaveBeenLastCalledWith("dd", undefined, "no_modify"));
  });

  it("a kártya összesített forenzikus címkét mutat", async () => {
    renderApp();
    const card = (await screen.findByRole("button", { name: "lsblk" })).closest("article")!;
    expect(within(card).getByText(/Bizonyítékot nem módosít/)).toBeInTheDocument();
  });
});

describe("Windows–Linux megfeleltetés", () => {
  it("kétoszlopos nézetben csoportosít, szűr, és kattintásra adatlapot nyit", async () => {
    const user = userEvent.setup();
    renderApp();
    await screen.findByRole("heading", { level: 2, name: /Linux/ });
    await user.click(screen.getByRole("button", { name: "Megfeleltetés" }));
    expect(await screen.findByRole("heading", { name: "Windows–Linux megfeleltetés" })).toBeInTheDocument();
    expect(screen.getByText("3 pár")).toBeInTheDocument();
    // Az ls egy csoport két Windows-megfelelővel (sorösszevonással).
    expect(screen.getByRole("rowheader", { name: /ls/ })).toHaveAttribute("rowspan", "2");
    expect(screen.getByText("CMD")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Szűrés névre vagy megjegyzésre"), "kis-/nagybetű");
    expect(screen.getByText("1 pár")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Select-String" }));
    expect(api.variant).toHaveBeenCalledWith("select-string@windows");
  });
});

describe("tldr-eredet", () => {
  it("a tldr-példa forrásmegjelölést és „hatás nincs besorolva” jelzést kap", async () => {
    const user = userEvent.setup();
    const tldrExample: Example = {
      id: 99, command: "lsblk {{[-f|--fs]}}", desc_hu: "", desc_en: "List file systems", expected_hu: "", expected_en: "",
      effects: [], forensic: null, review_status: "untested", license: "CC-BY-4.0", origin: "imported",
      origin_label: "tldr 2.3",
    };
    const sheet: VariantSheet = { ...lsblkSheet, composers: [], examples: [...lsblkSheet.examples, tldrExample] };
    render(<I18nProvider><Datasheet sheet={sheet} onOpenVariant={() => undefined} onClose={() => undefined} /></I18nProvider>);
    await user.click(screen.getByRole("tab", { name: /Példák/ }));
    expect(screen.getByText("tldr · CC BY 4.0")).toBeInTheDocument();
    expect(screen.getByText(/Hatás nincs besorolva/)).toBeInTheDocument();
    expect(screen.getByText("Forrás: tldr 2.3 · © tldr-pages contributors, CC BY 4.0")).toBeInTheDocument();
    // Magyar felületen az angol tldr-leírás EN jelzéssel, lang=en attribútummal látszik.
    expect(screen.getByText(/List file systems/)).toHaveAttribute("lang", "en");
  });
});
