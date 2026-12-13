import { useEffect, useRef, useState } from "react";
import { api, ApiError, errorText } from "../api";
import { useI18n } from "../i18n";
import { codeLabel } from "../labels";
import type { CollectionRun } from "../types";

const POLL_MS = 1000;

/** „Gyűjtés”: a katalógusban rögzített súgóparancsok futtatása ezen a gépen.
 *  A felület nem küld parancsot, csak elindítja a szerver gyűjtőjegyzékét. */
export function CollectButton({ onFinished }: { onFinished: () => void }) {
  const { t, lang } = useI18n();
  const [run, setRun] = useState<CollectionRun | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => () => clearTimeout(timer.current), []);

  const poll = (id: number) => {
    api.collection(id).then((report) => {
      setRun(report);
      if (report.running) timer.current = setTimeout(() => poll(id), POLL_MS);
      else { setBusy(false); onFinished(); }
    }).catch((e: Error) => { setBusy(false); setError(errorText(e, lang)); });
  };

  const start = () => {
    setError("");
    setBusy(true);
    api.startCollection().then(({ run_id }) => poll(run_id)).catch((e: Error) => {
      setBusy(false);
      setError(e instanceof ApiError && e.status === 409 ? t("collect.busy") : errorText(e, lang));
    });
  };

  const changes = run?.results.filter((r) => r.change_id).length ?? 0;
  const counts = Object.entries(run?.result?.counts ?? {})
    .map(([status, n]) => `${codeLabel(t, "srcstatus", status)}: ${n}`).join(", ");

  return (
    <>
      <button type="button" className="btn" onClick={start} disabled={busy}
              title={t("collect.title")}>
        {busy ? t("collect.running") : t("collect.button")}
      </button>
      <span className="collect-status" role="status">
        {error && <span className="error">{error}</span>}
        {busy && run && t("collect.progress", { n: run.results.length })}
        {!busy && run?.result && t("collect.done", { counts }) + (changes ? t("collect.changed", { n: changes }) : "")}
      </span>
    </>
  );
}
