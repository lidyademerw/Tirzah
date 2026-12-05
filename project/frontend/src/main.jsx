import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { installTheme, ThemeProvider } from "./theme/ThemeProvider";
import serif from "@fontsource/instrument-serif/files/instrument-serif-latin-400-normal.woff2?url";
import italic from "@fontsource/instrument-serif/files/instrument-serif-latin-400-italic.woff2?url";
import sans from "@fontsource/instrument-sans/files/instrument-sans-latin-400-normal.woff2?url";
import ethiopic from "@fontsource/noto-sans-ethiopic/files/noto-sans-ethiopic-ethiopic-400-normal.woff2?url";
import ethiopicSerif from "@fontsource/noto-serif-ethiopic/files/noto-serif-ethiopic-ethiopic-400-normal.woff2?url";
import "./theme/fonts.css";
import "./theme/tokens.css";
import "./index.css";

for (const href of [serif, italic, sans, ethiopic, ethiopicSerif]) {
  const link = document.createElement("link");
  link.rel = "preload";
  link.as = "font";
  link.type = "font/woff2";
  link.href = href;
  link.crossOrigin = "anonymous";
  document.head.appendChild(link);
}

installTheme();

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <ThemeProvider>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </ThemeProvider>
  </React.StrictMode>,
);
