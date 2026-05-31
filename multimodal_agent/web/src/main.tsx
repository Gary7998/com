import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import ErrorBoundary from "./components/ErrorBoundary";
import "./styles/globals.css";

// Remove the static splash screen injected by index.html
const splash = document.getElementById("app-splash");
if (splash) splash.style.opacity = "0";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </React.StrictMode>
);

// Fade out splash after React mounts
setTimeout(() => {
  if (splash && splash.parentNode) {
    splash.parentNode.removeChild(splash);
  }
}, 300);

