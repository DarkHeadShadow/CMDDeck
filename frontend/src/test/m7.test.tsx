// M7: kedvencek, jegyzetek, saját példa, saját parancs szerkesztője, saját kategóriák, JSON-mentés.

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import { App } from "../App";
import { CategoryTree } from "../components/CategoryTree";
import { Datasheet } from "../components/Datasheet";
import { ToolEditor } from "../components/ToolEditor";
import { FavoriteButton } from "../components/UserBits";
import { UserDataSection } from "../components/UserDataSection";
import { I18nProvider } from "../i18n";
import type { Category, ToolForm, UserImportPreview, VariantSheet } from "../types";
import { categories, linuxSheet, lsblkSheet, manDocument } from "./fixtures";

const HUNGARIAN_LETTERS = /[áéíóöőúüűÁÉÍÓÖŐÚÜŰ]/;

const userCategory: Category = {
  id: "u-sajat", parent_id: null, name_hu: "Saját eszközök", name_en: "My tools", color: "red", icon: "🧰",
  entry_count: 0, origin: "user", children: [],
};
const tree: Category[] = [...categories, userCategory];

function renderWith(ui: React.ReactElement, lang?: "en") {
  if (lang) window.localStorage.setItem("cmddeck.lang", lang);
  return render(<I18nProvider>{ui}</I18nProvider>);
}

beforeEach(() => {
  vi.spyOn(api, "source").mockResolvedValue(manDocument);
});

describe("kedvencek", () => {
  it("a csillag a szerver válasza után vált, és jelez a szülőnek", async () => {
    const user = userEvent.setup();
    const setFavorite = vi.spyOn(api, "setFavorite").mockResolvedValue({ ok: true });
    const changed = vi.fn();
    renderWith(<FavoriteButton toolId="lsblk" name="lsblk" active={false} onChanged={changed} />);
    const button = screen.getByRole("button", { name: "Kedvencekhez adás: lsblk" });
    expect(button).toHaveAttribute("aria-pressed", "false");
    await user.click(button);
    expect(setFavorite).toHaveBeenCalledWith("lsblk", true);
    expect(screen.getByRole("button", { name: "Kivétel a kedvencek közül: lsblk" })).toHaveAttribute("aria-pressed", "true");
    expect(changed).toHaveBeenCalled();
  });

  it("hiba esetén nem vált, és kétnyelvű hibát mutat", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "setFavorite").mockRejectedValue(new ApiError(400, "Nincs ilyen program", "No such tool"));
    renderWith(<FavoriteButton toolId="x" name="x" active={false} />, "en");
    await user.click(screen.getByRole("button", { name: "Add to favourites: x" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No such tool");
    expect(screen.getByRole("button", { name: "Add to favourites: x" })).toHaveAttribute("aria-pressed", "false");
  });

  it("a fa tetején a Kedvencek nézet, üresen magyarázattal", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "startSession").mockResolvedValue({ csrf_token: "t", mode: "local", user: null });
    vi.spyOn(api, "meta").mockResolvedValue({ version: "2.0.0", schema_version: 6, running_os: "linux", running_distro: null });
    vi.spyOn(api, "categories").mockResolvedValue(tree);
    vi.spyOn(api, "sheet").mockResolvedValue(linuxSheet);
    vi.spyOn(api, "changes").mockResolvedValue([]);
    const favorites = vi.spyOn(api, "favorites").mockResolvedValue([]);
    renderWith(<App />);
    await user.click(await screen.findByRole("button", { name: /Kedvencek/ }));
    expect(favorites).toHaveBeenCalled();
    expect(await screen.findByText(/Még nincs kedvenc/)).toBeInTheDocument();
  });
});

describe("kategóriafa", () => {
  it("a saját kategória jelölést kap, és van „+ Saját kategória” gomb", async () => {
    const user = userEvent.setup();
    const onNew = vi.fn();
    renderWith(<CategoryTree roots={tree} selectedId={null} runningOs="linux" onSelect={() => {}} onNewCategory={onNew} />);
    const item = screen.getByRole("button", { name: /Saját eszközök/ });
    expect(within(item).getByText("saját")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "+ Saját kategória" }));
    expect(onNew).toHaveBeenCalled();
  });
});

describe("adatlap – saját tartalom", () => {
  const sheet: VariantSheet = {
    ...lsblkSheet,
    notes: [{ uuid: "n1", text: "A USB-lemez itt sdb.", created_at: "2026-12-12T10:00:00+00:00", updated_at: "2026-12-12T10:00:00+00:00" }],
    examples: [...lsblkSheet.examples, {
      id: 77, command: "lsblk -d", desc_hu: "Csak lemezek", desc_en: "", expected_hu: "", expected_en: "",
      effects: ["read"], forensic: null, review_status: "untested", license: "", origin: "user", origin_label: "Saját tartalom",
    }],
  };

  it("jegyzet hozzáadása és saját kategóriába sorolás a Saját jegyzetek fülön", async () => {
    const user = userEvent.setup();
    const addNote = vi.spyOn(api, "addNote").mockResolvedValue({ uuid: "n2" });
    const linkTool = vi.spyOn(api, "linkTool").mockResolvedValue({ ok: true });
    const changed = vi.fn();
    renderWith(<Datasheet sheet={sheet} onOpenVariant={() => {}} onClose={() => {}} tree={tree} onChanged={changed} />);
    await user.click(screen.getByRole("tab", { name: /Saját jegyzetek/ }));
    expect(screen.getByText("A USB-lemez itt sdb.")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Új jegyzet"), "második jegyzet");
    await user.click(screen.getByRole("button", { name: "Jegyzet mentése" }));
    expect(addNote).toHaveBeenCalledWith("lsblk", "második jegyzet");
    await user.click(screen.getByRole("checkbox", { name: /Saját eszközök/ }));
    expect(linkTool).toHaveBeenCalledWith("u-sajat", "lsblk", true);
    expect(changed).toHaveBeenCalledTimes(2);
  });

  it("saját példa: csak a sajátnál van szerkesztés/törlés; új saját példa felvehető", async () => {
    const user = userEvent.setup();
    const addExample = vi.spyOn(api, "addExample").mockResolvedValue({ id: 78 });
    const deleteExample = vi.spyOn(api, "deleteExample").mockResolvedValue({ ok: true });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    renderWith(<Datasheet sheet={sheet} onOpenVariant={() => {}} onClose={() => {}} tree={tree} onChanged={() => {}} />);
    await user.click(screen.getByRole("tab", { name: /Példák/ }));
    expect(screen.getAllByRole("button", { name: "Törlés" })).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "Törlés" }));
    expect(deleteExample).toHaveBeenCalledWith(77);
    await user.click(screen.getByRole("button", { name: "+ Saját példa" }));
    await user.type(screen.getByLabelText("Parancs"), "lsblk -f");
    await user.click(screen.getByRole("checkbox", { name: /Emelt jog/ }));
    await user.selectOptions(screen.getByLabelText("Forenzikus címke"), "no_modify");
    await user.click(screen.getByRole("button", { name: "Mentés" }));
    expect(addExample).toHaveBeenCalledWith("lsblk@linux", {
      command: "lsblk -f", desc_hu: "", desc_en: "", effects: ["read", "elevated"], forensic: "no_modify",
    });
  });

  it("saját programnál Szerkesztés gomb, beépítettnél nincs", async () => {
    const onEdit = vi.fn();
    const user = userEvent.setup();
    const { unmount } = renderWith(<Datasheet sheet={lsblkSheet} onOpenVariant={() => {}} onClose={() => {}} onEdit={onEdit} />);
    expect(screen.queryByRole("button", { name: "Szerkesztés" })).not.toBeInTheDocument();
    unmount();
    renderWith(<Datasheet sheet={{ ...lsblkSheet, tool: { ...lsblkSheet.tool, id: "u-x", origin: "user" } }}
                          onOpenVariant={() => {}} onClose={() => {}} onEdit={onEdit} />);
    await user.click(screen.getByRole("button", { name: "Szerkesztés" }));
    expect(onEdit).toHaveBeenCalledWith("u-x");
  });
});

describe("saját parancs szerkesztője", () => {
  it("új parancs két platformmal: a mentett adat pontosan a kitöltött", async () => {
    const user = userEvent.setup();
    const saveTool = vi.spyOn(api, "saveTool").mockResolvedValue({ id: "u-mentes", variant_id: "u-mentes--linux-bash" });
    const onSaved = vi.fn();
    renderWith(<ToolEditor tree={tree} categoryId="u-sajat" onSaved={onSaved} onDeleted={() => {}} onCancel={() => {}} />);
    await user.type(screen.getByLabelText("Név (amit begépelsz)"), "mentes.sh");
    await user.type(screen.getByLabelText(/Keresőszavak/), "backup, mentés ,");
    await user.type(screen.getByLabelText("Rövid leírás (magyar)"), "Napi mentés");
    await user.type(screen.getByLabelText("Szintaxis"), "mentes.sh [[--dry-run]");
    await user.type(screen.getByLabelText("Parancs"), "mentes.sh --dry-run");
    await user.click(screen.getByRole("button", { name: "+ Platform" }));
    const second = screen.getByRole("group", { name: "Platform 2" });
    expect(within(second).getByLabelText("Rendszer")).toHaveValue("windows");
    await user.selectOptions(within(second).getByLabelText("Shell"), "cmd");
    await user.click(screen.getByRole("button", { name: "Mentés" }));
    const payload = saveTool.mock.calls[0][0] as ToolForm;
    expect(payload).toMatchObject({
      name: "mentes.sh", aliases: ["backup", "mentés"], summary_hu: "Napi mentés", categories: ["u-sajat"],
    });
    expect(payload.variants).toHaveLength(2);
    expect(payload.variants[0]).toMatchObject({ os: "linux", shell: "bash", syntax: "mentes.sh [--dry-run]" });
    expect(payload.variants[0].examples[0]).toMatchObject({ command: "mentes.sh --dry-run", effects: ["read"] });
    expect(payload.variants[1]).toMatchObject({ os: "windows", shell: "cmd", distro: null });
    // A második platform üresen hagyott példasora nem kerül a mentésbe.
    expect(payload.variants[1].examples).toEqual([]);
    expect(onSaved).toHaveBeenCalledWith("u-mentes--linux-bash");
  });

  it("a szerver ellenőrzési hibáját a választott nyelven mutatja", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "saveTool").mockRejectedValue(new ApiError(400, "név: kötelező mező", "name: required field"));
    renderWith(<ToolEditor tree={tree} onSaved={() => {}} onDeleted={() => {}} onCancel={() => {}} />, "en");
    await user.type(screen.getByLabelText("Name (what you type)"), "x");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("name: required field");
  });

  it("szerkesztésnél betölti, és törölhető", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "toolForm").mockResolvedValue({
      id: "u-a", name: "a", aliases: ["b"], summary_hu: "", summary_en: "", overview_hu: "", categories: [],
      variants: [{ os: "windows", distro: null, shell: "powershell", syntax: "a", examples: [] }],
    });
    const deleteTool = vi.spyOn(api, "deleteTool").mockResolvedValue({ ok: true });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const onDeleted = vi.fn();
    renderWith(<ToolEditor tree={tree} toolId="u-a" onSaved={() => {}} onDeleted={onDeleted} onCancel={() => {}} />);
    expect(await screen.findByDisplayValue("b")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Parancs törlése" }));
    expect(deleteTool).toHaveBeenCalledWith("u-a");
    expect(onDeleted).toHaveBeenCalled();
  });
});

describe("saját adatok JSON-mentése", () => {
  const preview: UserImportPreview = {
    import_id: "imp1",
    created_at_utc: "2026-12-12T10:00:00+00:00",
    app_version: "2.0.0b2",
    counts: {
      tools: { new: 2, updated: 0, unchanged: 1, skipped: 1 },
      categories: { new: 1, updated: 0, unchanged: 0, skipped: 0 },
      examples: { new: 0, updated: 0, unchanged: 0, skipped: 0 },
      category_links: { new: 0, updated: 0, unchanged: 0, skipped: 0 },
      notes: { new: 3, updated: 0, unchanged: 0, skipped: 1 },
      favorites: { new: 1, updated: 0, unchanged: 0, skipped: 0 },
    },
    problems: [
      { section: "notes", id: "n9", code: "local_newer", detail_hu: "", detail_en: "" },
      { section: "tools", id: "u-rossz", code: "invalid", detail_hu: "név: kötelező mező", detail_en: "name: required field" },
    ],
  };

  it("előnézet táblázattal, angolul magyar szöveg nélkül; véglegesítés", async () => {
    const user = userEvent.setup();
    const previewCall = vi.spyOn(api, "userImportPreview").mockResolvedValue(preview);
    const commit = vi.spyOn(api, "userImportCommit").mockResolvedValue(preview);
    const imported = vi.fn();
    renderWith(<UserDataSection onImported={imported} />, "en");
    expect(screen.getByRole("link", { name: "Download (export)" })).toHaveAttribute("href", "/api/v1/user/export");
    const file = new File(['{"format":"cmddeck-userdata"}'], "sajat.json", { type: "application/json" });
    await user.upload(screen.getByLabelText("Restore from a JSON file"), file);
    expect(previewCall).toHaveBeenCalledWith('{"format":"cmddeck-userdata"}');
    const table = await screen.findByRole("table");
    expect(within(table).getByRole("row", { name: /My commands/ })).toHaveTextContent("2011");
    const section = screen.getByRole("region", { name: "My data (JSON export)" });
    expect(section.textContent).not.toMatch(HUNGARIAN_LETTERS);
    expect(section).toHaveTextContent("the local version is newer and was kept");
    expect(section).toHaveTextContent("name: required field");
    await user.click(screen.getByRole("button", { name: "Commit" }));
    expect(commit).toHaveBeenCalledWith("imp1");
    await waitFor(() => expect(imported).toHaveBeenCalled());
  });
});

describe("adatlap frissítése", () => {
  it("ugyanannak a parancsnak a frissítésekor a választott fül marad, másik parancsnál alaphelyzet", async () => {
    const user = userEvent.setup();
    const props = { onOpenVariant: () => {}, onClose: () => {}, tree };
    const { rerender } = renderWith(<Datasheet sheet={lsblkSheet} {...props} />);
    await user.click(screen.getByRole("tab", { name: /Saját jegyzetek/ }));
    const updated = { ...lsblkSheet, notes: [{ uuid: "n", text: "új", created_at: "x", updated_at: "x" }] };
    rerender(<I18nProvider><Datasheet sheet={updated} {...props} /></I18nProvider>);
    expect(screen.getByRole("tab", { name: /Saját jegyzetek/ })).toHaveAttribute("aria-selected", "true");
    const other = { ...lsblkSheet, variant: { ...lsblkSheet.variant, id: "ls@linux" } };
    rerender(<I18nProvider><Datasheet sheet={other} {...props} /></I18nProvider>);
    expect(screen.getByRole("tab", { name: /Áttekintés/ })).toHaveAttribute("aria-selected", "true");
  });
});
