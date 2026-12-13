// Vezetett folyamatok (M9): lista és lépésenkénti nézet. A CMDDeck a parancsokat nem
// futtatja; a lépések haladását a böngésző tárolja (localStorage), gépenként.

import { BrandIcon } from "../brand";
import { useEffect, useState } from "react";
import { api } from "../api";
import { Localized, useI18n } from "../i18n";
import type { Guide, GuideSummary, Platform } from "../types";
import { EffectBadges, ForensicBadge, PlatformBadge } from "./Badges";
import { CommandLine } from "./CopyButton";

export const GUIDES_ID = "__guides";
const progressKey = (id: string) => `cmddeck.guide.${id}`;

/** A szűrő platformja → a folyamat rendszere (a disztribúciók Linuxnak számítanak). */
export const platformOs = (platform: Platform | ""): "linux" | "windows" | null =>
  platform === "" ? null : platform === "windows" ? "windows" : "linux";

export function loadProgress(id: string): number[] {
  try {
    const value = JSON.parse(window.localStorage.getItem(progressKey(id)) ?? "[]");
    return Array.isArray(value) ? value.filter((n) => Number.isInteger(n)) : [];
  } catch {
    return [];
  }
}

function saveProgress(id: string, done: number[]) {
  if (done.length) window.localStorage.setItem(progressKey(id), JSON.stringify(done));
  else window.localStorage.removeItem(progressKey(id));
}

interface Props {
  guideId: string | null;
  platform: Platform | "";
  onSelect: (id: string | null) => void;
  onOpenVariant: (variantId: string, from?: HTMLElement) => void;
}

export function GuidesView({ guideId, platform, onSelect, onOpenVariant }: Props) {
  const { t, pick } = useI18n();
  const [list, setList] = useState<GuideSummary[] | null>(null);
  useEffect(() => { api.guides().then(setList).catch(() => setList([])); }, []);

  if (guideId) return <GuideDetail key={guideId} id={guideId} onBack={() => onSelect(null)} onOpenVariant={onOpenVariant} />;
  const os = platformOs(platform);
  const shown = (list ?? []).filter((g) => !os || g.os === os);
  return (
    <>
      <h2 className="color-yellow">🧭 {t("guide.title")}</h2>
      <p className="muted">{t("guide.intro")}</p>
      {list && !shown.length && <p className="muted">{t("guide.none")}</p>}
      <ul className="guide-list">
        {shown.map((g) => {
          const done = loadProgress(g.id).length;
          return (
            <li key={g.id}>
              <button type="button" className="guide-card" onClick={() => onSelect(g.id)}>
                <span className="guide-card-title"><span aria-hidden="true">{g.icon}</span> {pick(g.title_hu, g.title_en)}</span>
                <span className="guide-card-summary">{pick(g.summary_hu, g.summary_en)}</span>
                <span className="row small">
                  <PlatformBadge platform={g.os} />
                  <span className="muted">{t("guide.steps", { n: g.step_count })}</span>
                  {done > 0 && <span className="badge badge-effect">{t("guide.progress", { done, total: g.step_count })}</span>}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </>
  );
}

function GuideDetail({ id, onBack, onOpenVariant }: { id: string; onBack: () => void; onOpenVariant: Props["onOpenVariant"] }) {
  const { t, pick } = useI18n();
  const [guide, setGuide] = useState<Guide | null | undefined>(undefined);
  const [done, setDone] = useState<number[]>(() => loadProgress(id));
  useEffect(() => { api.guide(id).then(setGuide).catch(() => setGuide(null)); }, [id]);

  const toggle = (index: number) => {
    const next = done.includes(index) ? done.filter((n) => n !== index) : [...done, index].sort((a, b) => a - b);
    setDone(next);
    saveProgress(id, next);
  };

  if (guide === undefined) return <p className="muted">{t("app.loading")}</p>;
  if (guide === null) return <><button type="button" className="btn btn-small" onClick={onBack}>{t("guide.back")}</button><p className="error">{t("guide.notFound")}</p></>;
  const total = guide.steps.length;
  return (
    <article className="guide" aria-labelledby="guide-title">
      <button type="button" className="btn btn-small" onClick={onBack}>{t("guide.back")}</button>
      <h2 id="guide-title" className="color-yellow"><span aria-hidden="true">{guide.icon}</span> {pick(guide.title_hu, guide.title_en)}</h2>
      <p>{pick(guide.summary_hu, guide.summary_en)}</p>
      {guide.warning_hu && (
        <p className="sheet-warning" role="note"><BrandIcon name="warning" /> <Localized hu={guide.warning_hu} en={guide.warning_en ?? ""} /></p>
      )}
      <div className="row guide-progress">
        <progress max={total} value={done.length} aria-label={t("guide.progress", { done: done.length, total })} />
        <span>{t("guide.progress", { done: done.length, total })}</span>
        {done.length > 0 && (
          <button type="button" className="btn btn-small" onClick={() => { setDone([]); saveProgress(id, []); }}>{t("guide.reset")}</button>
        )}
      </div>
      <ol className="guide-steps">
        {guide.steps.map((step, index) => {
          const finished = done.includes(index);
          return (
            <li key={index} className={finished ? "guide-step done" : "guide-step"}>
              <h3>
                <label>
                  <input type="checkbox" checked={finished} onChange={() => toggle(index)}
                         aria-label={t("guide.done", { n: index + 1 })} />
                  {" "}{index + 1}. {pick(step.title_hu, step.title_en)}
                </label>
              </h3>
              <p>{pick(step.text_hu, step.text_en)}</p>
              {step.command && (
                <>
                  <CommandLine command={step.command} />
                  <div className="row small">
                    <EffectBadges effects={step.effects ?? []} />
                    <ForensicBadge value={step.forensic ?? null} />
                    {step.variant_id && (
                      <button type="button" className="btn btn-small"
                              onClick={(e) => onOpenVariant(step.variant_id!, e.currentTarget)}>{t("guide.openSheet")}</button>
                    )}
                  </div>
                </>
              )}
              {step.expect_hu && (
                <p className="muted small">{t("guide.expect")} {pick(step.expect_hu, step.expect_en ?? "")}</p>
              )}
            </li>
          );
        })}
      </ol>
    </article>
  );
}
