// Szerver mód: belépőképernyő. A jelszó csak a szerverre megy (HTTPS), a böngészőben nem tároljuk.

import { LOGO } from "../brand";
import { useState } from "react";
import { api, errorText } from "../api";
import { useI18n, type Lang } from "../i18n";
import type { SessionInfo } from "../types";

export function LoginScreen({ onLoggedIn, expired = false }: { onLoggedIn: (info: SessionInfo) => void; expired?: boolean }) {
  const { t, lang, setLang } = useI18n();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      onLoggedIn(await api.login(username.trim(), password));
    } catch (e) {
      setError(errorText(e, lang));
      setPassword("");
    } finally {
      setBusy(false);
    }
  };
  return (
    <main className="center">
      <form className="login user-form" aria-labelledby="login-title" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <h1 id="login-title" className="logo"><img src={LOGO.stacked} alt="CMDDeck 2.0" className="logo-login" /></h1>
        <p className="muted">{t("login.intro")}</p>
        {expired && <p role="status" className="muted">{t("login.expired")}</p>}
        <label className="value-field">{t("login.username")}
          <input type="text" autoComplete="username" autoCapitalize="none" spellCheck={false} required
                 value={username} onChange={(e) => setUsername(e.target.value)} />
        </label>
        <label className="value-field">{t("login.password")}
          <input type="password" autoComplete="current-password" required
                 value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && <p role="alert" className="error">{error}</p>}
        <div className="row">
          <button type="submit" className="btn btn-primary" disabled={busy || !username.trim() || !password}>
            {t("login.submit")}
          </button>
          <span className="lang" role="group" aria-label={t("header.language")}>
            {(["hu", "en"] as Lang[]).map((code) => (
              <button key={code} type="button" className="btn" lang={code} aria-pressed={lang === code}
                      onClick={() => setLang(code)}>{code.toUpperCase()}</button>
            ))}
          </span>
        </div>
      </form>
    </main>
  );
}
