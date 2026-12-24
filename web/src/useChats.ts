import { useCallback, useEffect, useState } from "react";
import { api, errorText, type Chat } from "./api";

const EVERY_MS = 3000;

/** The chat list, kept current so that Excel and the browser see each other's messages. */
export function useChats() {
  const [chats, setChats] = useState<Chat[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setChats(await api.chats());
      setError(null);
    } catch (e) {
      setError(errorText(e));
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => {
      // Quiet on failure: a step the analyst takes will report it.
      if (!document.hidden) api.chats().then(setChats, () => undefined);
    }, EVERY_MS);
    return () => window.clearInterval(timer);
  }, [refresh]);

  return { chats, error, setError, refresh };
}
