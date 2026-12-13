import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
// A betűkészlet a csomagba kerül (OFL-licenc), így offline is azonos a megjelenés.
import "@fontsource/jetbrains-mono/400.css";
import "@fontsource/jetbrains-mono/700.css";
import { App } from "./App";
import { I18nProvider } from "./i18n";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <I18nProvider>
      <App />
    </I18nProvider>
  </StrictMode>,
);
