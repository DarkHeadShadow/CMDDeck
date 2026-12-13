// Szerver mód (közös katalógus): belépés, szerepek szerinti felület, kijelentkezés, lejárt munkamenet.

import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import { App } from "../App";
import { FavoriteButton } from "../components/UserBits";
import { CanEditContext } from "../session";
import type { SessionInfo } from "../types";
import { categories, linuxSheet } from "./fixtures";

const anonymous: SessionInfo = { csrf_token: "", mode: "server", user: null };
const as = (role: "reader" | "editor"): SessionInfo => ({ csrf_token: "c", mode: "server", user: { username: "anna", role } });

beforeEach(() => {
  window.localStorage.clear();
  vi.restoreAllMocks();
  vi.spyOn(api, "meta").mockResolvedValue({ version: "2.0.0", schema_version: 7, running_os: "linux", running_distro: "debian", mode: "server" });
  vi.spyOn(api, "categories").mockResolvedValue(categories);
  vi.spyOn(api, "sheet").mockResolvedValue(linuxSheet);
  vi.spyOn(api, "changes").mockResolvedValue([]);
  vi.spyOn(api, "guides").mockResolvedValue([]);
});

async function signIn(role: "reader" | "editor") {
  const user = userEvent.setup();
  vi.spyOn(api, "startSession").mockResolvedValue(anonymous);
  const login = vi.spyOn(api, "login").mockResolvedValue(as(role));
  render(<App />);
  await user.type(await screen.findByLabelText("Felhasználónév"), "anna");
  await user.type(screen.getByLabelText("Jelszó"), "titkos-jelszo-1");
  await user.click(screen.getByRole("button", { name: "Belépés" }));
  expect(login).toHaveBeenCalledWith("anna", "titkos-jelszo-1");
  await screen.findByRole("heading", { level: 2, name: /Linux/ });
  return user;
}

describe("szerver mód", () => {
  it("bejelentkezés nélkül a belépőképernyő látszik, adat nem töltődik", async () => {
    vi.spyOn(api, "startSession").mockResolvedValue(anonymous);
    render(<App />);
    expect(await screen.findByRole("button", { name: "Belépés" })).toBeDisabled();
    expect(api.categories).not.toHaveBeenCalled();
  });

  it("hibás belépésnél az üzenet megjelenik, a jelszó törlődik", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "startSession").mockResolvedValue(anonymous);
    vi.spyOn(api, "login").mockRejectedValue(new ApiError(401, "Hibás felhasználónév vagy jelszó."));
    render(<App />);
    await user.type(await screen.findByLabelText("Felhasználónév"), "anna");
    await user.type(screen.getByLabelText("Jelszó"), "rossz-jelszo-1");
    await user.click(screen.getByRole("button", { name: "Belépés" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Hibás felhasználónév vagy jelszó.");
    expect(screen.getByLabelText("Jelszó")).toHaveValue("");
  });

  it("olvasó: nincs szerkesztés, gyűjtés, import, beállítás és kilépés", async () => {
    await signIn("reader");
    expect(screen.getByText(/anna · olvasó/)).toBeInTheDocument();
    for (const name of ["+ Új parancs", "Import", "Kilépés"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
    expect(screen.queryByRole("button", { name: /Beállítások/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Kijelentkezés" })).toBeInTheDocument();
  });

  it("szerkesztő: a szerkesztő gombok látszanak, a Kilépés nem", async () => {
    await signIn("editor");
    expect(screen.getByText(/anna · szerkesztő/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "+ Új parancs" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Beállítások/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Kilépés" })).not.toBeInTheDocument();
  });

  it("kijelentkezés után a belépőképernyő jön", async () => {
    const user = await signIn("editor");
    const logout = vi.spyOn(api, "logout").mockResolvedValue();
    await user.click(screen.getByRole("button", { name: "Kijelentkezés" }));
    expect(logout).toHaveBeenCalled();
    expect(await screen.findByRole("button", { name: "Belépés" })).toBeInTheDocument();
  });

  it("menet közbeni 401 (lejárt munkamenet) a belépőképernyőre visz", async () => {
    await signIn("reader");
    const handler = vi.fn();
    // Az App által regisztrált kezelőt a valódi kérésréteg hívja: hamis 401-es válasz.
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ detail: "Jelentkezz be." }), { status: 401 }));
    await act(async () => { await api.equivalents().catch(handler); });
    expect(handler.mock.calls[0][0]).toBeInstanceOf(ApiError);
    expect(await screen.findByText(/lejárt vagy megszűnt/)).toBeInTheDocument();
  });

  it("olvasónál a kedvenc csak jelzés, nem gomb", () => {
    render(<CanEditContext.Provider value={false}><FavoriteButton toolId="lsblk" name="lsblk" active={true} /></CanEditContext.Provider>);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByText("★")).toBeInTheDocument();
  });
});

describe("helyi mód változatlan", () => {
  it("nincs belépés, a Kilépés gomb megvan", async () => {
    vi.spyOn(api, "startSession").mockResolvedValue({ csrf_token: "t", mode: "local", user: null });
    render(<App />);
    await screen.findByRole("heading", { level: 2, name: /Linux/ });
    expect(screen.getByRole("button", { name: "Kilépés" })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText(/Kijelentkezés/)).not.toBeInTheDocument());
  });
});
