import { useState } from "react";
import { useI18n } from "../i18n";

/** Vágólapra másolás. A navigator.clipboard csak biztonságos környezetben él; a
 *  127.0.0.1 annak számít, régebbi böngészőhöz marad a kijelöléses tartalék. */
export async function copyText(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.className = "visually-hidden";
  document.body.append(area);
  area.select();
  const ok = document.execCommand("copy");
  area.remove();
  if (!ok) throw new Error("copy failed");
}

/** Másolás gomb: natív <button>, így billentyűzettel (Tab, Enter, Szóköz) is működik.
 *  Pontosan a kapott szöveget másolja, semmilyen átalakítás nélkül. */
export function CopyButton({ text, label }: { text: string; label?: string }) {
  const { t } = useI18n();
  const caption = label ?? t("common.copy");
  const [state, setState] = useState<"idle" | "done" | "failed">("idle");
  return (
    <span className="copy">
      <button
        type="button"
        className="btn btn-copy"
        aria-label={`${caption}: ${text}`}
        onClick={async () => {
          try {
            await copyText(text);
            setState("done");
          } catch {
            setState("failed");
          }
        }}
      >
        {caption}
      </button>
      <span role="status" className="copy-feedback">
        {state === "done" ? t("common.copied") : state === "failed" ? t("common.copyFailed") : ""}
      </span>
    </span>
  );
}

/** Parancs megjelenítése másolás gombbal; a teljes parancs mindig látható. */
export function CommandLine({ command }: { command: string }) {
  return (
    <div className="command">
      <code className="command-text">{command}</code>
      <CopyButton text={command} />
    </div>
  );
}
