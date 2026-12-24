import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, setSession, type Chat } from "../api";
import { readLink, saveLink, workbookName } from "./workbook";

const EVERY_MS = 2000;

export type PairingView =
  | { status: "starting" }
  | { status: "offline" }
  | { status: "waiting"; code: string }
  | { status: "connected"; chat: Chat }
  | { status: "ended"; reason: string };

// Kept on this computer, never in the workbook, so a copy of the file can't connect by itself.
const documentUrl = () => Office.context.document.url ?? "";
const storageKey = (url: string) => `excel-session:${url}`;

/** Show a code until the analyst types it in the browser, then follow the connection until it ends. */
export function usePairing() {
  const [view, setView] = useState<PairingView>({ status: "starting" });
  const restart = useRef<() => void>(() => undefined);

  useEffect(() => {
    let stopped = false;
    let timer = 0;
    let url = documentUrl();
    let secret = url ? localStorage.getItem(storageKey(url)) : null;
    let connected = false;
    setSession(secret);

    const forget = () => {
      if (url) localStorage.removeItem(storageKey(url));
      secret = null;
      connected = false;
      setSession(null);
    };

    const ask = async () => {
      url = documentUrl();
      const asked = await api.askToConnect(workbookName(), readLink()?.chatId);
      if (stopped) return;
      secret = asked.secret;
      setSession(secret);
      setView({ status: "waiting", code: asked.code });
    };

    const check = async () => {
      const state = await api.pairing();
      if (stopped || state.status === "waiting") return true;
      if (state.status === "ended") {
        forget();
        setView(state);
        return false; // Wait for the analyst before asking for a new code.
      }
      if (!connected) {
        connected = true;
        if (url) localStorage.setItem(storageKey(url), secret!);
        // Only a hint, so that the right chat offers to connect next time.
        if (readLink()?.chatId !== state.chat.id) void saveLink({ chatId: state.chat.id }).catch(() => undefined);
      }
      setView(state);
      return true;
    };

    const tick = async () => {
      let again = true;
      try {
        // Saved under another name: that may be another deal, so it needs a code of its own.
        if (connected && documentUrl() !== url) forget();
        if (secret) again = await check();
        else await ask();
      } catch (e) {
        if (stopped) return;
        if (e instanceof ApiError && e.status === 401) {
          forget(); // The code expired, or the app was restarted.
          return void tick();
        }
        // While connected, the chat stays on screen and its link says that the app is out of reach.
        if (!connected) setView({ status: "offline" });
      }
      if (again && !stopped) timer = window.setTimeout(() => void tick(), EVERY_MS);
    };

    restart.current = () => {
      window.clearTimeout(timer);
      forget();
      setView({ status: "starting" });
      void tick();
    };
    void tick();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, []);

  return { view, askAgain: useCallback(() => restart.current(), []) };
}
