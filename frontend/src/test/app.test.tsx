// Alkalmazásszintű tesztek: indulás, kategóriafa, keresés, adatlap és fókuszkezelés.

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import { App } from "../App";
import { categories, linuxSheet, lsblkComposer, lsblkEntry, lsblkSheet, manDocument } from "./fixtures";

beforeEach(() => {
  vi.spyOn(api, "startSession").mockResolvedValue({ csrf_token: "t", mode: "local", user: null });
  vi.spyOn(api, "meta").mockResolvedValue({ version: "2.0.0.dev1", schema_version: 1, running_os: "linux", running_distro: "debian" });
  vi.spyOn(api, "categories").mockResolvedValue(categories);
  vi.spyOn(api, "sheet").mockResolvedValue(linuxSheet);
  vi.spyOn(api, "search").mockResolvedValue([lsblkEntry]);
  vi.spyOn(api, "variant").mockResolvedValue(lsblkSheet);
  vi.spyOn(api, "source").mockResolvedValue(manDocument);
  vi.spyOn(api, "composer").mockResolvedValue(lsblkComposer);
  vi.spyOn(api, "compose").mockResolvedValue({ command: "lsblk -o NAME", effects: ["read"], warnings_hu: [], warnings_en: [] });
  vi.spyOn(api, "changes").mockResolvedValue([]);
});

describe("App", () => {
  it("a futtató rendszer kategóriájával indul és jelzi a futtató gépet", async () => {
    render(<App />);
    expect(await screen.findByRole("heading", { level: 2, name: /Linux/ })).toBeInTheDocument();
    expect(api.sheet).toHaveBeenCalledWith("linux", undefined, undefined);
    expect(screen.getByText("Futtató gép: Linux (debian)")).toBeInTheDocument();
  });

  it("a platformszűrő a sheet-lekérdezésbe kerül", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: /Linux/ });
    await user.selectOptions(screen.getByLabelText("Platform"), "ubuntu");
    await waitFor(() => expect(api.sheet).toHaveBeenLastCalledWith("linux", "ubuntu", undefined));
  });

  it("keresésre a találatokat mutatja", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: /Linux/ });
    await user.type(screen.getByRole("searchbox"), "halozat");
    expect(await screen.findByRole("heading", { name: "Találatok (1)" })).toBeInTheDocument();
    expect(api.search).toHaveBeenLastCalledWith("halozat", undefined, undefined);
  });

  it("az adatlap megnyílik, bezáráskor a fókusz visszatér a megnyitó gombra", async () => {
    const user = userEvent.setup();
    render(<App />);
    const open = await screen.findByRole("button", { name: "lsblk" });
    await user.click(open);
    expect(await screen.findByRole("heading", { level: 2, name: "lsblk" })).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Adatlap bezárása" }));
    expect(open).toHaveFocus();
  });

  it("munkamenet nélkül érthető hibaüzenetet ad", async () => {
    vi.spyOn(api, "startSession").mockRejectedValue(new ApiError(401, "Nincs munkamenet"));
    render(<App />);
    expect(await screen.findByText(/Indítsd a CMDDecket az indítóval/)).toBeInTheDocument();
  });
});

describe("Gyűjtés gomb", () => {
  it("elindítja a gyűjtést, megvárja a végét, összesít és frissíti a sheetet", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "startCollection").mockResolvedValue({ run_id: 7 });
    const finished = {
      id: 7, started_at: "", finished_at: "x", running: false,
      result: { state: "finished", counts: { ok: 2, unchanged: 1 } },
      results: [{ collector_id: "lsblk-help", variant_id: "lsblk@linux", runtime: "", status: "ok",
        message: "", source_id: 3, change_id: 9 }],
    };
    vi.spyOn(api, "collection").mockResolvedValue(finished);
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: /Linux/ });
    const calls = vi.mocked(api.sheet).mock.calls.length;
    await user.click(screen.getByRole("button", { name: "Gyűjtés" }));
    expect(await screen.findByText(/Rendben: 2, Változatlan: 1 · Változott: 1/)).toBeInTheDocument();
    expect(api.collection).toHaveBeenCalledWith(7);
    await waitFor(() => expect(vi.mocked(api.sheet).mock.calls.length).toBeGreaterThan(calls));
  });

  it("párhuzamos gyűjtésnél érthető üzenetet ad", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "startCollection").mockRejectedValue(new ApiError(409, "busy"));
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: /Linux/ });
    await user.click(screen.getByRole("button", { name: "Gyűjtés" }));
    expect(await screen.findByText("Már fut egy gyűjtés.")).toBeInTheDocument();
  });
});

describe("Változások", () => {
  const change = {
    id: 5, old_source_id: 1, new_source_id: 2, detected_at: "2026-12-12T10:00:00+00:00", acknowledged_at: null,
    variant_id: "lsblk@linux", kind: "program_help", runtime: "", program_version: "2.39", tool_name: "lsblk",
    os: "linux" as const, added: 3, removed: 1,
  };

  it("a fejléc a függő változások számát mutatja; a lista különbséget ad és tudomásul vehető", async () => {
    const user = userEvent.setup();
    vi.mocked(api.changes).mockResolvedValue([change]);
    vi.spyOn(api, "diff").mockResolvedValue({ left_id: 1, right_id: 2, changed_lines: 1,
      lines: [{ op: "added", text: "  -x, --új" }] });
    vi.spyOn(api, "acknowledgeChange").mockResolvedValue({ ok: true });
    render(<App />);
    const button = await screen.findByRole("button", { name: /Változások\s*1/ });
    await user.click(button);
    expect(await screen.findByText("+3")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Különbség" }));
    expect(await screen.findByText(/-x, --új/)).toBeInTheDocument();
    expect(api.diff).toHaveBeenCalledWith(1, 2);
    vi.mocked(api.changes).mockResolvedValue([]);
    await user.click(screen.getByRole("button", { name: "Tudomásul vettem" }));
    expect(api.acknowledgeChange).toHaveBeenCalledWith(5);
    expect(await screen.findByText("Nincs függő változás.")).toBeInTheDocument();
  });
});

describe("Import (M4)", () => {
  const preview = {
    import_id: "tok", label: "Kali 2026.2", dataset_id: "imported-0f1e2d3c4b5a6978", created_at_utc: "2026-12-12T13:00:00+00:00",
    bundle_sha256: "f".repeat(64),
    machine: { fingerprint: "0f1e2d3c4b5a6978", os: "linux", distro: "kali", distro_version: "2026.2",
               pretty_name: "Kali GNU/Linux Rolling", arch: "x86_64" },
    producer: {}, counts: { new: 108 }, skipped: [], collection_results: { ok: 108, not_installed: 8 },
    warnings: [], warnings_en: [], items: [],
  };

  it("előnézet után véglegesít, és listázza az adathalmazokat", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "datasets").mockResolvedValue([
      { id: "imported-0f1e2d3c4b5a6978", kind: "imported", label: "Kali 2026.2", os: "linux",
        host_fingerprint: "0f1e2d3c4b5a6978", created_at: "", source_count: 108, is_local: false },
    ]);
    vi.spyOn(api, "importPreview").mockResolvedValue(preview);
    vi.spyOn(api, "importCommit").mockResolvedValue({ dataset_id: preview.dataset_id, label: "Kali 2026.2", counts: { new: 108 } });
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: /Linux/ });
    await user.click(screen.getByRole("button", { name: "Import" }));
    const file = new File([JSON.stringify({ format: "cmddeck-bundle" })], "kali.cmddeck.json", { type: "application/json" });
    await user.upload(screen.getByLabelText("Csomagfájl"), file);
    expect(await screen.findByRole("heading", { name: "Kali 2026.2" })).toBeInTheDocument();
    expect(screen.getByText("Új: 108")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Importálás" }));
    expect(api.importCommit).toHaveBeenCalledWith("tok");
    expect(await screen.findByText(/Importálva: Kali 2026.2 – Új: 108/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Törlés" })).toBeInTheDocument();
  });

  it("hibás csomagnál a szerver üzenetét mutatja", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "datasets").mockResolvedValue([]);
    vi.spyOn(api, "importPreview").mockRejectedValue(new ApiError(400, "1. forrás: a tartalom SHA-256-a nem egyezik (sérült csomag)"));
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: /Linux/ });
    await user.click(screen.getByRole("button", { name: "Import" }));
    await user.upload(screen.getByLabelText("Csomagfájl"), new File(["{}"], "x.json", { type: "application/json" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("sérült csomag");
  });

  it("a kategória figyelmeztetése a sheet tetején jelenik meg", async () => {
    vi.mocked(api.sheet).mockResolvedValue({
      ...linuxSheet,
      category: { ...linuxSheet.category, warning_hu: "Ellenőrizd az if= és of= értékét." },
    });
    render(<App />);
    expect(await screen.findByRole("note")).toHaveTextContent("if= és of=");
  });
});
