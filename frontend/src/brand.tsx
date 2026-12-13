// CMDDeck 2.0 arculat (CMDDeck-2.0-Brand-Kit): logók, kategória- és hatásikonok.
// Az ikonok saját fájlként kerülnek a buildbe (a CSP csak saját forrást enged). Az ikon mindig
// díszítés: mellette szöveges megnevezés áll (arculati útmutató), ezért alt="" és aria-hidden.

import type { Effect } from "./types";
import logoHorizontal from "./assets/brand/logo-horizontal.svg";
import logoStacked from "./assets/brand/logo-stacked.svg";
import symbol from "./assets/brand/symbol.svg";

const ICON_FILES = import.meta.glob("./assets/brand/icons/*.svg", { eager: true, query: "?url", import: "default" }) as Record<string, string>;

// A Windows-, Debian-, Ubuntu- és Kali-piktogram védjegy miatt nincs a csomagban (nyilvános tároló);
// ezeknél a rendszereknél semleges ikon áll, a név mindig ki van írva mellé.
export type BrandIconName =
  | "cmd" | "documentation" | "elevated" | "file-write" | "forensic" | "linux"
  | "network-send" | "network" | "osint" | "powershell" | "read-only" | "security" | "state-change"
  | "storage" | "system-admin" | "terminal" | "warning";

export function brandIconUrl(name: BrandIconName): string | undefined {
  return ICON_FILES[`./assets/brand/icons/${name}.svg`];
}

export const LOGO = { horizontal: logoHorizontal, stacked: logoStacked, symbol };

/** Kategória → arculati ikon. Ahol nincs illő ikon, a katalógus emojija marad. */
const CATEGORY_ICONS: Record<string, BrandIconName> = {
  linux: "linux", windows: "powershell", "windows-cmd": "cmd", debian: "terminal",
  "kali-osint": "osint", "kali-forensics": "forensic", "kali-recon": "security", proxmox: "system-admin",
  "linux-network": "network", "windows-network": "network", "windows-cmd-network": "network",
  "kali-osint-dns": "network", "kali-recon-net": "network",
  "linux-disks": "storage", "windows-disks": "storage", "windows-cmd-disks": "storage",
  "proxmox-storage": "storage", "kali-forensics-imaging": "storage",
  "linux-remote": "security", "windows-cmd-security": "security", "windows-accounts": "security",
  "linux-processes": "system-admin", "windows-system": "system-admin", "windows-cmd-system": "system-admin",
  "debian-maint": "system-admin", "windows-cmd-shell": "terminal",
};

export function categoryIcon(id: string): BrandIconName | undefined {
  return CATEGORY_ICONS[id];
}

/** Hatás → ikon (a jelvényben a szöveg mindig ott van mellette). */
export const EFFECT_ICONS: Record<Effect, BrandIconName> = {
  read: "read-only", file_write: "file-write", state_change: "state-change", network_send: "network-send",
  elevated: "elevated", data_loss: "warning", sensitive: "security",
};

export function BrandIcon({ name, className = "" }: { name: BrandIconName; className?: string }) {
  const url = brandIconUrl(name);
  if (!url) return null;
  return <img src={url} alt="" aria-hidden="true" className={`brand-icon ${className}`} />;
}

/** Kategóriaikon: arculati ikon, ha van; különben a katalógus emojija. */
export function CategoryIcon({ id, fallback }: { id: string; fallback: string }) {
  const name = categoryIcon(id);
  return name ? <BrandIcon name={name} /> : <span aria-hidden="true">{fallback}</span>;
}
