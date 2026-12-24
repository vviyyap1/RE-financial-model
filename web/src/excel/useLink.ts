import { useEffect, useState } from "react";
import { api, errorText, listen } from "../api";
import { perform, watchChanges } from "./workbook";

type LinkEvent =
  | { type: "linked" | "ping" | "ended" | "replaced" }
  | { type: "request"; id: string; action: string; args: unknown; deadline: number };

export type LinkState = "connecting" | "linked" | "offline" | "replaced";

const PANE = crypto.randomUUID();
let work: Promise<unknown> = Promise.resolve(); // One request at a time.

/** Do what the connected chat's agent asks in this workbook. */
export function useLink(chatId: string): LinkState {
  const [state, setState] = useState<LinkState>("connecting");

  useEffect(() => {
    let stopped = false;
    let stopWatching: (() => void) | null = null;
    const changes: string[] = [];
    let timer = 0;

    const answer = async (event: Extract<LinkEvent, { type: "request" }>) => {
      let body: { result?: unknown; error?: string };
      try {
        body = { result: await perform(event.action, event.args, event.deadline) };
      } catch (e) {
        body = { error: errorText(e) || "Excel couldn't do that." };
      }
      await api.answerExcel(chatId, event.id, body).catch(() => undefined);
    };

    const source = listen<LinkEvent>(
      `/chats/${chatId}/excel?${new URLSearchParams({ pane: PANE })}`,
      (event) => {
        if (event.type === "linked") setState("linked");
        else if (event.type === "request") work = work.then(() => (stopped ? undefined : answer(event)));
        else if (event.type === "replaced" || event.type === "ended") {
          source.close(); // Otherwise this would connect again and take the link back.
          if (event.type === "replaced") setState("replaced");
        }
      },
      () => setState("offline"),
    );

    const sendChanges = () => void api.excelChanges(chatId, PANE, changes.splice(0)).catch(() => undefined);
    watchChanges((change) => {
      changes.push(change);
      window.clearTimeout(timer);
      timer = window.setTimeout(sendChanges, 300);
    }).then(
      (stop) => (stopped ? stop() : (stopWatching = stop)),
      () => undefined, // The agent can still read the cells.
    );

    return () => {
      stopped = true;
      source.close();
      window.clearTimeout(timer);
      stopWatching?.();
    };
  }, [chatId]);

  return state;
}
