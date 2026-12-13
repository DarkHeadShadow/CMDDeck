import { useEffect, useState } from "react";
import { api, errorText } from "../api";
import { useI18n } from "../i18n";
import type { ComposerDefinition, ComposerPart, Composition, Selection } from "../types";
import { EffectBadges } from "./Badges";
import { CommandLine } from "./CopyButton";

/** Kezdeti választás a definíció alapértékeiből. */
export function defaultSelection(definition: ComposerDefinition): Selection {
  const selection: Selection = {};
  for (const part of definition.parts) {
    if (part.type === "flag") selection[part.id] = Boolean(part.default) && part.available !== false;
    if (part.type === "list_option" || part.type === "pipe_select") {
      selection[part.id] = part.choices.filter((c) => c.default && c.available !== false).map((c) => c.value);
    }
    if (part.type === "value") selection[part.id] = "";
  }
  return selection;
}

/** Interaktív parancsösszeállító. A parancsszöveget mindig a szerver állítja elő
 *  (egy helyen tesztelt logika); a felület csak megjeleníti és másolhatóvá teszi. */
export function Composer({ composerId }: { composerId: string }) {
  const { t, pick, lang } = useI18n();
  const [definition, setDefinition] = useState<ComposerDefinition | null>(null);
  const [selection, setSelection] = useState<Selection>({});
  const [result, setResult] = useState<Composition | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.composer(composerId).then((def) => {
      setDefinition(def);
      setSelection(defaultSelection(def));
    }).catch((e: Error) => setError(errorText(e, lang)));
    // Nyelvváltáskor nem töltjük újra: az eldobná a felhasználó választását.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [composerId]);

  // Kitöltetlen kötelező mező: nem kérdezzük a szervert (biztos elutasítás lenne),
  // hanem megmondjuk, mi hiányzik. A tényleges ellenőrzést továbbra is a szerver végzi.
  const missing = definition?.parts.find(
    (p) => p.type === "value" && p.required && !String(selection[p.id] ?? "").trim(),
  );

  useEffect(() => {
    if (!definition) return;
    if (missing) { setResult(null); setError(""); return; }
    let current = true;
    api.compose(definition.id, selection)
      .then((r) => { if (current) { setResult(r); setError(""); } })
      // Hibás vagy hiányzó érték: a szerver üzenetét mutatjuk, és nincs másolható parancs,
      // így félkész vagy érvénytelen parancs nem kerülhet vágólapra.
      .catch((e: Error) => { if (current) { setResult(null); setError(errorText(e, lang)); } });
    return () => { current = false; };
  }, [definition, selection, missing, lang]);

  if (!definition) return error ? <p className="error">{error}</p> : null;
  const update = (id: string, value: Selection[string]) => setSelection((s) => ({ ...s, [id]: value }));
  const title = pick(definition.title_hu, definition.title_en);

  return (
    <section className="composer" aria-label={title}>
      <h4>{title}</h4>
      {definition.verification && (
        <p className={`small ${definition.verification.mode === "local" ? "muted" : "warning"}`}>
          {definition.verification.mode === "local" ? "✔ " : "? "}
          {pick(definition.verification.note_hu, definition.verification.note_en)}
        </p>
      )}
      {definition.parts.map((part) => (
        <ComposerField key={part.id} part={part} value={selection[part.id]} onChange={(v) => update(part.id, v)} />
      ))}
      <div className="composer-result" aria-live="polite">
        {result ? (
          <>
            <CommandLine command={result.command} />
            <div className="row"><EffectBadges effects={result.effects} /></div>
            {(lang === "en" && result.warnings_en?.length ? result.warnings_en : result.warnings_hu)
              .map((w) => <p key={w} className="warning">⚠ {w}</p>)}
          </>
        ) : missing && missing.type === "value" ? (
          <p className="muted">{t("composer.missing", { label: pick(missing.label_hu, missing.label_en) })}</p>
        ) : (
          <p className="error">{error}</p>
        )}
      </div>
    </section>
  );
}

function ComposerField({ part, value, onChange }: {
  part: ComposerPart; value: Selection[string] | undefined; onChange: (v: Selection[string]) => void;
}) {
  const { t, pick } = useI18n();
  switch (part.type) {
    case "literal":
      return null;
    case "flag": {
      const disabled = part.available === false;
      return (
        <label className={`check ${disabled ? "check-disabled" : ""}`} title={disabled ? pick(part.reason_hu, part.reason_en) : undefined}>
          <input type="checkbox" disabled={disabled} checked={value === true} onChange={(e) => onChange(e.target.checked)} />
          <code>{part.flag}</code> {pick(part.label_hu, part.label_en)}
          {disabled && <span className="muted small">{t("composer.notInVersion")}</span>}
          <VerifiedMark verified={part.verified} />
        </label>
      );
    }
    case "list_option":
    case "pipe_select": {
      const chosen = Array.isArray(value) ? value : [];
      return (
        <fieldset className="choices">
          <legend>{pick(part.label_hu, part.label_en)}</legend>
          {part.choices.map((choice) => {
            const disabled = choice.available === false;
            return (
              <label key={choice.value} className={`check ${disabled ? "check-disabled" : ""}`}
                     title={disabled ? pick(choice.reason_hu, choice.reason_en) : undefined}>
                <input
                  type="checkbox"
                  disabled={disabled}
                  checked={chosen.includes(choice.value)}
                  onChange={(e) => onChange(e.target.checked
                    ? [...chosen, choice.value]
                    : chosen.filter((v) => v !== choice.value))}
                />
                {pick(choice.label_hu, choice.label_en)} <code>{choice.value}</code>
                {disabled && <span className="muted small">{t("composer.notInVersion")}</span>}
                {!disabled && <VerifiedMark verified={choice.verified} />}
              </label>
            );
          })}
        </fieldset>
      );
    }
    case "value":
      return (
        <label className="value-field">
          {pick(part.label_hu, part.label_en)}{part.required && " *"}
          <input type="text" value={typeof value === "string" ? value : ""} placeholder={part.placeholder}
                 spellCheck={false} autoComplete="off" onChange={(e) => onChange(e.target.value)} />
        </label>
      );
  }
}

/** Rövid igazolásjel a választható elem mellett (a teljes magyarázat a title-ben). */
function VerifiedMark({ verified }: { verified: boolean | null | undefined }) {
  const { t } = useI18n();
  if (verified === true) return <span className="verified-mark" title={t("composer.inLocalHelp")}> ✔</span>;
  if (verified === null) return <span className="unverified-mark" title={t("composer.notVerified")}> ?</span>;
  return null;
}
