import "@fontsource-variable/ibm-plex-sans";
import "@fontsource/ibm-plex-mono/400.css";
import "../styles.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Pane } from "./Pane";

const root = createRoot(document.getElementById("root")!);
const say = (text: string) => root.render(<p className="notice">{text}</p>);

if (typeof Office === "undefined") {
  say("Couldn't load Microsoft's add-in library. Check the internet connection, then reopen this panel.");
} else {
  void Office.onReady(({ host }) => {
    if (host !== Office.HostType.Excel) return say("Open this page from the RE Financial Model button in Excel.");
    root.render(
      <StrictMode>
        <Pane />
      </StrictMode>,
    );
  });
}
