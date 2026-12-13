// M9: vezetett folyamatok – lista platformszűrővel, lépések, haladás mentése, adatlaplink, EN.

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import { GuidesView, loadProgress, platformOs } from "../components/GuidesView";
import { I18nProvider } from "../i18n";
import type { Guide, GuideSummary } from "../types";

const nmap: Guide = {
  id: "nmap-own-network", icon: "📡", os: "linux", category: "kali-recon",
  title_hu: "Saját hálózat felmérése", title_en: "Survey your own network",
  summary_hu: "Élő gépek és portok.", summary_en: "Live hosts and ports.",
  warning_hu: "Csak engedéllyel.", warning_en: "Only with permission.",
  steps: [
    { title_hu: "Élő gépek", title_en: "Live hosts", text_hu: "Felderítés.", text_en: "Discovery.",
      command: "sudo nmap -sn 192.168.1.0/24", variant_id: "nmap@linux", effects: ["network_send", "elevated"],
      forensic: "no_modify", expect_hu: "Host is up", expect_en: "Host is up" },
    { title_hu: "Áttekintés", title_en: "Review", text_hu: "Szöveges lépés.", text_en: "Text step." },
  ],
};
const summary = (g: Guide): GuideSummary => ({ ...g, step_count: g.steps.length });
const win: Guide = { ...nmap, id: "win-net", os: "windows", title_hu: "Windows hálózat", title_en: "Windows network" };

function renderView(props: Partial<React.ComponentProps<typeof GuidesView>> = {}, lang?: "en") {
  if (lang) window.localStorage.setItem("cmddeck.lang", lang);
  const onSelect = vi.fn();
  const onOpenVariant = vi.fn();
  render(<I18nProvider><GuidesView guideId={null} platform="" onSelect={onSelect} onOpenVariant={onOpenVariant} {...props} /></I18nProvider>);
  return { onSelect, onOpenVariant };
}

beforeEach(() => {
  window.localStorage.clear();
  vi.spyOn(api, "guides").mockResolvedValue([summary(nmap), summary(win)]);
  vi.spyOn(api, "guide").mockResolvedValue(nmap);
});

describe("vezetett folyamatok", () => {
  it("a platformszűrő a rendszerre szűr (a disztribúció Linux)", async () => {
    expect(platformOs("kali")).toBe("linux");
    renderView({ platform: "windows" });
    expect(await screen.findByText("Windows hálózat")).toBeInTheDocument();
    expect(screen.queryByText("Saját hálózat felmérése")).not.toBeInTheDocument();
  });

  it("a kártya kiválasztja a folyamatot", async () => {
    const user = userEvent.setup();
    const { onSelect } = renderView();
    await user.click(await screen.findByRole("button", { name: /Saját hálózat felmérése/ }));
    expect(onSelect).toHaveBeenCalledWith("nmap-own-network");
  });

  it("lépések: parancs, jelölések, haladás mentése és újrakezdés", async () => {
    const user = userEvent.setup();
    const { onOpenVariant } = renderView({ guideId: "nmap-own-network" });
    expect(await screen.findByText("sudo nmap -sn 192.168.1.0/24")).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("Csak engedéllyel.");
    expect(screen.getAllByText(/hálózat/i).length).toBeGreaterThan(1); // hatásjelvény
    await user.click(screen.getByRole("checkbox", { name: "Kész: 1. lépés" }));
    expect(screen.getByText("Kész: 1 / 2")).toBeInTheDocument();
    expect(loadProgress("nmap-own-network")).toEqual([0]);
    await user.click(screen.getByRole("button", { name: "Adatlap" }));
    expect(onOpenVariant).toHaveBeenCalledWith("nmap@linux", expect.anything());
    await user.click(screen.getByRole("button", { name: "Újrakezdés" }));
    expect(loadProgress("nmap-own-network")).toEqual([]);
  });

  it("a mentett haladás megmarad és a listán is látszik", async () => {
    window.localStorage.setItem("cmddeck.guide.nmap-own-network", "[1]");
    renderView();
    expect(await screen.findByText("Kész: 1 / 2")).toBeInTheDocument();
  });

  it("angolul a tartalom is angol", async () => {
    renderView({ guideId: "nmap-own-network" }, "en");
    expect(await screen.findByRole("heading", { level: 3, name: /1\. Live hosts/ })).toBeInTheDocument();
    expect(screen.getByText("Done: 0 / 2")).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("Only with permission.");
  });

  it("hiányzó folyamat: hibaüzenet és vissza gomb", async () => {
    vi.spyOn(api, "guide").mockRejectedValue(new Error("404"));
    renderView({ guideId: "nincs" });
    expect(await screen.findByText("A vezetett folyamat nem található.")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: "← Összes folyamat" })).toBeInTheDocument());
  });
});
