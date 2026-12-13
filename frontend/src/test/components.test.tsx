// Megjelenítési tesztek: sheet-kártya, adatlap (8 fül), dokumentáció, összeállító.

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import { StatusBadge } from "../components/Badges";
import { alignSections } from "../components/DocsTab";
import { Composer, defaultSelection } from "../components/Composer";
import { Datasheet, TABS } from "../components/Datasheet";
import { EntryCard } from "../components/SheetView";
import { lsblkComposer, lsblkEntry, lsblkSheet, manDocument, rmEntry } from "./fixtures";

beforeEach(() => {
  vi.spyOn(api, "source").mockResolvedValue(manDocument);
  vi.spyOn(api, "composer").mockResolvedValue(lsblkComposer);
  vi.spyOn(api, "compose").mockResolvedValue({ command: "lsblk -o NAME,SIZE", effects: ["read"], warnings_hu: [], warnings_en: [] });
});

describe("EntryCard", () => {
  it("megjeleníti a sheet-bejegyzés minden részét", () => {
    render(<EntryCard entry={lsblkEntry} onOpen={() => {}} />);
    expect(screen.getByRole("button", { name: "lsblk" })).toBeInTheDocument();
    expect(screen.getByText("lsblk [kapcsolók] [eszköz…]")).toBeInTheDocument();
    expect(screen.getByText("-o, --output")).toBeInTheDocument();
    expect(screen.getByText("Katalógus (nem gyűjtött)")).toBeInTheDocument();
    expect(screen.getByText("Linux")).toBeInTheDocument();
  });

  it("a másolás gomb karakterpontosan a parancsot másolja, billentyűzettel is", async () => {
    const user = userEvent.setup();
    const writeText = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue();
    render(<EntryCard entry={lsblkEntry} onOpen={() => {}} />);
    const button = screen.getByRole("button", { name: /Másolás: lsblk -o/ });
    button.focus();
    await user.keyboard("{Enter}");
    expect(writeText).toHaveBeenCalledWith("lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE");
    expect(await screen.findByText("Másolva")).toBeInTheDocument();
  });

  it("a veszélyes parancsot piros jelvénnyel és szöveggel jelöli", () => {
    render(<EntryCard entry={rmEntry} onOpen={() => {}} />);
    const badge = screen.getByText("Adatvesztés-kockázat").closest(".badge");
    expect(badge).toHaveClass("badge-danger");
  });
});

describe("Datasheet", () => {
  const renderSheet = () =>
    render(<Datasheet sheet={lsblkSheet} onOpenVariant={() => {}} onClose={() => {}} />);

  it("pontosan a 8 fület mutatja a terv szerinti sorrendben", () => {
    renderSheet();
    const tabs = screen.getAllByRole("tab").map((t) => t.textContent?.replace(/^\S+\s/, ""));
    expect(tabs).toEqual(["Áttekintés", "Szintaxis", "Kapcsolók", "Példák", "Kimenetek", "Hibák", "Dokumentáció", "Saját jegyzetek"]);
    expect(TABS).toHaveLength(8);
  });

  it("nyílbillentyűvel vált fület", async () => {
    const user = userEvent.setup();
    renderSheet();
    screen.getByRole("tab", { name: /Áttekintés/ }).focus();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: /Szintaxis/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: /Szintaxis/ })).toHaveFocus();
  });

  it("a Kapcsolók fül a magyar és az eredeti angol leírást párosítja", async () => {
    const user = userEvent.setup();
    renderSheet();
    await user.click(screen.getByRole("tab", { name: /Kapcsolók/ }));
    const row = screen.getByText("-f, --fs").closest("tr")!;
    expect(within(row).getByText("Fájlrendszer-adatok")).toBeInTheDocument();
    expect(within(row).getByText("Output info about filesystems.")).toBeInTheDocument();
    // A kiemelt listában nem szereplő forráskapcsoló is megjelenik.
    expect(screen.getByText("-J, --json")).toBeInTheDocument();
    // Igazolás: szerepel / nem szerepel a helyi súgóban / nem igazolható.
    expect(within(row).getByText(/Helyben igazolt/)).toBeInTheDocument();
    const missing = screen.getByText("-x, --sort").closest("tr")!;
    expect(within(missing).getByText(/Nem szerepel a helyi súgóban/)).toBeInTheDocument();
    const unknown = screen.getByText("-J, --json").closest("tr")!;
    expect(within(unknown).getByText(/Nem igazolt/)).toBeInTheDocument();
  });

  it("a Szintaxis fül a forrásból kinyert szintaxist is mutatja", async () => {
    const user = userEvent.setup();
    renderSheet();
    await user.click(screen.getByRole("tab", { name: /Szintaxis/ }));
    expect(screen.getByText("Eredeti (SYNOPSIS)")).toBeInTheDocument();
    expect(screen.getByText("lsblk [options] [device...]")).toBeInTheDocument();
  });

  it("az Áttekintés mutatja a Windows-megfelelőt", () => {
    renderSheet();
    expect(screen.getByText("Windows-megfelelő")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Get-Disk" })).toBeInTheDocument();
  });

  it("a Dokumentáció fül a súgóban lévő HTML-t szövegként jeleníti meg", async () => {
    const user = userEvent.setup();
    const { container } = renderSheet();
    await user.click(screen.getByRole("tab", { name: /Dokumentáció/ }));
    expect(await screen.findByText("<script>alert('x')</script> <b>not bold</b>")).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(screen.getAllByText("Próbaadat")).toHaveLength(2); // próbaadat elkülönítve jelölve
  });

  it("a magyar hibaszövegből az eredeti szakaszra ugrik", async () => {
    const user = userEvent.setup();
    renderSheet();
    await waitFor(() => expect(api.source).toHaveBeenCalled());
    await user.click(screen.getByRole("tab", { name: /Hibák/ }));
    await user.click(screen.getByRole("button", { name: "Eredeti szakasz →" }));
    expect(screen.getByRole("tab", { name: /Dokumentáció/ })).toHaveAttribute("aria-selected", "true");
  });

  it("Escape-re bezár", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(<Datasheet sheet={lsblkSheet} onOpenVariant={() => {}} onClose={onClose} />);
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalled();
  });
});

describe("Composer", () => {
  it("az alapértékek csak elérhető választást tartalmaznak", () => {
    expect(defaultSelection(lsblkComposer)).toEqual({ nodeps: false, columns: ["NAME", "SIZE"] });
  });

  it("a nem igazolt kapcsoló szürke és nem választható", async () => {
    render(<Composer composerId="lsblk-columns" />);
    const box = await screen.findByRole("checkbox", { name: /Foglaltság/ });
    expect(box).toBeDisabled();
    expect(screen.getByText(/ebben a verzióban nincs/)).toBeInTheDocument();
  });

  it("a szerver által összeállított parancsot mutatja, és választáskor újrakéri", async () => {
    const user = userEvent.setup();
    render(<Composer composerId="lsblk-columns" />);
    expect(await screen.findByText("lsblk -o NAME,SIZE")).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /UUID/ }));
    await waitFor(() =>
      expect(api.compose).toHaveBeenLastCalledWith("lsblk-columns", { nodeps: false, columns: ["NAME", "SIZE", "UUID"] }));
  });

  it("kitöltetlen kötelező mezőnél nem kérdez, hanem jelzi, mi hiányzik", async () => {
    vi.spyOn(api, "composer").mockResolvedValue({
      id: "sc-query", variant_id: "sc@windows", title_hu: "sc", shell: "powershell", program: "sc",
      parts: [
        { id: "verb", type: "literal", value: "query" },
        { id: "service", type: "value", value_type: "service_name", label_hu: "Szolgáltatásnév", required: true },
      ],
    });
    const compose = vi.spyOn(api, "compose").mockResolvedValue({ command: "sc.exe query wuauserv", effects: ["read"], warnings_hu: [], warnings_en: [] });
    const user = userEvent.setup();
    render(<Composer composerId="sc-query" />);
    expect(await screen.findByText("Add meg: Szolgáltatásnév")).toBeInTheDocument();
    expect(compose).not.toHaveBeenCalled();
    await user.type(screen.getByRole("textbox", { name: /Szolgáltatásnév/ }), "wuauserv");
    expect(await screen.findByText("sc.exe query wuauserv")).toBeInTheDocument();
  });

  it("szerverhiba esetén nincs másolható parancs", async () => {
    vi.spyOn(api, "compose").mockRejectedValue(new Error("'service': kötelező érték."));
    render(<Composer composerId="lsblk-columns" />);
    expect(await screen.findByText("'service': kötelező érték.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Másolás/ })).toBeNull();
  });
});

describe("M2 állapotjelvények", () => {
  it("minden gyűjtési állapotnak van magyar felirata és ikonja", () => {
    const statuses = ["recheck", "verified_local", "help_not_updated", "not_installed",
      "not_collectable", "imported", "catalog"] as const;
    for (const status of statuses) render(<StatusBadge status={status} />);
    for (const label of ["Újraellenőrzendő", "Helyben ellenőrzött", "Súgó nem frissített",
      "Nincs ezen a gépen", "Súgó nem gyűjthető", "Importált"]) {
      expect(screen.getByText(label, { exact: false })).toBeTruthy();
    }
  });
});

describe("Párhuzamos nézet (alignSections)", () => {
  it("a magyar szöveget a megfelelő eredeti szakasz mellé teszi, semmit nem hagy el", () => {
    const { rows, unmatched } = alignSections(manDocument, lsblkSheet);
    const bySection = Object.fromEntries(rows.map((r) => [r.section.name, r.hu.map((h) => h.label)]));
    expect(bySection.SYNOPSIS).toContain("Szintaxis (katalógus)");
    expect(bySection.DESCRIPTION).toContain("Áttekintés");
    // A kapcsolóforrás saját szakaszához kerül a kiemelt kapcsoló.
    expect(bySection.DESCRIPTION).toContain("-f, --fs");
    // Az EXIT STATUS-szakasz hiányzik: a Hibák szövege a párosítatlanok közé kerül.
    expect(unmatched.map((u) => u.label)).toContain("Hibák");
    const total = rows.reduce((n, r) => n + r.hu.length, 0) + unmatched.length;
    expect(total).toBe(1 + 1 + 1 + 2); // áttekintés + hibák + szintaxis + 2 kiemelt kapcsoló
  });

  it("a Dokumentáció fül szakaszonként, egymás mellett jeleníti meg", async () => {
    const user = userEvent.setup();
    render(<Datasheet sheet={lsblkSheet} onOpenVariant={() => {}} onClose={() => {}} />);
    await user.click(screen.getByRole("tab", { name: /Dokumentáció/ }));
    const row = await screen.findByRole("region", { name: "Szakasz: SYNOPSIS" });
    expect(within(row).getByText("Szintaxis (katalógus)")).toBeInTheDocument();
    expect(within(row).getByText(/lsblk \[options\]/)).toBeInTheDocument();
  });
});

describe("Composer helyi igazolással", () => {
  it("jelzi, ha nincs helyi forrás, és a nem elérhető kapcsolót letiltja", async () => {
    vi.spyOn(api, "composer").mockResolvedValue({
      ...lsblkComposer,
      parts: [{ id: "nodeps", type: "flag", flag: "-d", label_hu: "Csak lemezek", available: false,
                reason_hu: "Ebben a helyi verzióban nincs", verified: false }, lsblkComposer.parts[1]],
      verification: { mode: "local", sources: [], note_en: "Verified", note_hu: "Igazolás a gépen gyűjtött súgóból." },
    });
    vi.spyOn(api, "compose").mockResolvedValue({ command: "lsblk -o NAME,SIZE", effects: ["read"], warnings_hu: [], warnings_en: [] });
    render(<Composer composerId="lsblk-columns" />);
    expect(await screen.findByText(/Igazolás a gépen gyűjtött súgóból/)).toBeInTheDocument();
    const flag = screen.getByRole("checkbox", { name: /Csak lemezek/ });
    expect(flag).toBeDisabled();
    expect(flag).not.toBeChecked();
  });
});

describe("Importált jelvény", () => {
  it("az importált állapot mellett a forrásgépet és verziót is mutatja", () => {
    render(<StatusBadge status="imported" detail="Kali 2026.2" />);
    expect(screen.getByText(/Importált \(Kali 2026\.2\)/)).toBeInTheDocument();
  });
});
