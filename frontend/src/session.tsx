// Szerver mód (közös katalógus): a bejelentkezett felhasználó szerepe a felület számára.
// Helyi módban mindig szerkeszthető; olvasó szerepnél a módosító vezérlők rejtve vannak
// (a szerver ettől függetlenül 403-mal elutasítja a módosítást).

import { createContext, useContext } from "react";

export const CanEditContext = createContext(true);

export function useCanEdit(): boolean {
  return useContext(CanEditContext);
}
