import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  // A nyelvválasztás a localStorage-ban marad; tesztek között alaphelyzetbe állítjuk.
  window.localStorage.clear();
});

// A jsdom nem valósítja meg a görgetést; az adatlap ugrásfunkciója hívja.
Element.prototype.scrollIntoView = vi.fn();
