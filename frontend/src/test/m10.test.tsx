// M10: verziótáblázat, Ollama-beállítás, AI-piszkozat (kérés → szerkesztés → jóváhagyás), AI-jelölés.

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import { AiDraftBox, AiTextBadge, SettingsPanel, VersionsSection } from "../components/AiBits";
import { I18nProvider } from "../i18n";
import type { VersionMatrix } from "../types";

const matrix: VersionMatrix = {
  variant_id: "lsblk@linux",
  groups: [{
    kind: "program_help", differing: 2,
    columns: [
      { source_id: 1, runtime: "", program_version: "2.38", collected_at_utc: "2026-01-01T00:00:00+00:00", origin: "imported", origin_label: "Debian 12", sha256: "a" },
      { source_id: 2, runtime: "", program_version: "2.39", collected_at_utc: "2026-12-01T00:00:00+00:00", origin: "collected", origin_label: "Ubuntu 24.04", sha256: "b" },
    ],
    rows: [
      { key: "--all", short_form: "-a", long_form: "--all", desc_en: "all", present: [true, true], changed: true, differs: true },
      { key: "--json", short_form: "-J", long_form: "--json", desc_en: "json", present: [false, true], changed: false, differs: true },
      { key: "--output", short_form: "-o", long_form: "--output", desc_en: "out", present: [true, true], changed: false, differs: false },
    ],
  }],
};

const renderWith = (ui: React.ReactElement) => render(<I18nProvider>{ui}</I18nProvider>);
beforeEach(() => window.localStorage.clear());

describe("verziók", () => {
  it("alapból csak az eltérők, kapcsolóval mind", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "versions").mockResolvedValue(matrix);
    renderWith(<VersionsSection variantId="lsblk@linux" />);
    expect(await screen.findByText("-J, --json")).toBeInTheDocument();
    expect(screen.getByText(/leírás eltér/)).toBeInTheDocument();
    expect(screen.queryByText("-o, --output")).not.toBeInTheDocument();
    expect(screen.getByText("2 eltérő kapcsoló", { exact: false })).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /Csak az eltérők/ }));
    expect(screen.getByText("-o, --output")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /Debian 12/ })).toBeInTheDocument();
  });

  it("egy forrásnál magyarázat", async () => {
    vi.spyOn(api, "versions").mockResolvedValue({ variant_id: "x", groups: [] });
    renderWith(<VersionsSection variantId="x" />);
    expect(await screen.findByText(/Nincs mit összevetni/)).toBeInTheDocument();
  });
});

describe("AI-piszkozat", () => {
  it("kikapcsolva nem jelenik meg", async () => {
    const settings = vi.spyOn(api, "ollamaSettings").mockResolvedValue({ enabled: false, url: "http://127.0.0.1:11434", model: "m" });
    renderWith(<AiDraftBox variantId="lsblk@linux" tab="overview" onApproved={() => {}} />);
    await waitFor(() => expect(settings).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: /AI-piszkozat kérése/ })).not.toBeInTheDocument();
  });

  it("kérés → piszkozat jelzéssel → szerkesztés → jóváhagyás", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "ollamaSettings").mockResolvedValue({ enabled: true, url: "http://127.0.0.1:11434", model: "qwen3:8b" });
    const draft = { variant_id: "lsblk@linux", tab: "overview" as const, model: "qwen3:8b", text: "Piszkozat.", source_sha256: "s" };
    vi.spyOn(api, "aiDraft").mockResolvedValue(draft);
    const approve = vi.spyOn(api, "aiApprove").mockResolvedValue({ id: 7 });
    const approved = vi.fn();
    renderWith(<AiDraftBox variantId="lsblk@linux" tab="overview" onApproved={approved} />);
    await user.click(await screen.findByRole("button", { name: /AI-piszkozat kérése/ }));
    expect(await screen.findByText(/AI-piszkozat – nem ellenőrzött/)).toBeInTheDocument();
    const box = screen.getByRole("textbox");
    await user.type(box, " Javítva.");
    await user.click(screen.getByRole("button", { name: "Jóváhagyás és mentés" }));
    expect(approve).toHaveBeenCalledWith(draft, "Piszkozat. Javítva.");
    expect(approved).toHaveBeenCalled();
  });

  it("elérhetetlen Ollama: kétnyelvű hiba", async () => {
    const user = userEvent.setup();
    window.localStorage.setItem("cmddeck.lang", "en");
    vi.spyOn(api, "ollamaSettings").mockResolvedValue({ enabled: true, url: "http://127.0.0.1:11434", model: "m" });
    vi.spyOn(api, "aiDraft").mockRejectedValue(new ApiError(400, "Az Ollama nem érhető el", "Ollama is not reachable"));
    renderWith(<AiDraftBox variantId="lsblk@linux" tab="errors" onApproved={() => {}} />);
    await user.click(await screen.findByRole("button", { name: /Request AI draft/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ollama is not reachable");
  });

  it("jóváhagyott AI-szöveg jelölése és törlése", async () => {
    const user = userEvent.setup();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const del = vi.spyOn(api, "deleteAiText").mockResolvedValue({ ok: true });
    const changed = vi.fn();
    renderWith(<AiTextBadge item={{ id: 7, tab: "overview", author: "ai:qwen3:8b", review_status: "reviewed", origin: "user", text: "x" }} onChanged={changed} />);
    expect(screen.getByText("🤖 AI-szöveg, jóváhagyva (qwen3:8b)")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "AI-szöveg törlése" }));
    expect(del).toHaveBeenCalledWith(7);
    expect(changed).toHaveBeenCalled();
  });
});

describe("beállítások", () => {
  it("modellek lekérése és mentés; távoli cím hibája látszik", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "ollamaSettings").mockResolvedValue({ enabled: false, url: "http://127.0.0.1:11434", model: "" });
    vi.spyOn(api, "ollamaModels").mockResolvedValue(["llama3.2:3b", "qwen3:8b"]);
    const save = vi.spyOn(api, "saveOllamaSettings")
      .mockRejectedValueOnce(new ApiError(400, "Csak a saját gépen futó Ollama engedélyezett", "Only local"))
      .mockImplementation(async (s) => s);
    renderWith(<SettingsPanel />);
    await user.click(await screen.findByRole("checkbox", { name: "AI-piszkozat bekapcsolása" }));
    await user.click(screen.getByRole("button", { name: "Modellek lekérése" }));
    await user.selectOptions(await screen.findByRole("combobox", { name: "Modell" }), "qwen3:8b");
    await user.click(screen.getByRole("button", { name: "Mentés" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Csak a saját gépen");
    await user.click(screen.getByRole("button", { name: "Mentés" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Mentve.");
    expect(save).toHaveBeenLastCalledWith({ enabled: true, url: "http://127.0.0.1:11434", model: "qwen3:8b" });
  });
});
