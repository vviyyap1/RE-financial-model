import { useEffect, useState } from "react";
import { errorText } from "../api";
import { perform, watchChanges, workbookName } from "./workbook";

type LinkEvent =
  | { type: "linked" | "ping" | "chat_deleted" }
  | { type: "replaced"; workbook: string }
  | { type: "request"; id: string; action: string; args: unknown; deadline: number };

export type LinkState =
  | { status: "connecting" | "linked" | "offline" | "chat_deleted" }
  | { status: "replaced"; workbook: string };

const PANE = crypto.randomUUID();
let work: Promise<unknown> = Promise.resolve(); // One request at a time.

const post = (path: string, body: unknown) =>
  fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

/** Keep this workbook linked to a chat, and do what the chat's agent asks in it. */
export function useLink(chatId: string, attempt: number): LinkState {
  const [state, setState] = useState<LinkState>({ status: "connecting" });

  useEffect(() => {
    const base = `/api/chats/${chatId}/excel`;
    let source: EventSource | null = null;
    let retry = 0;
    let stopped = false;
    let stopWatching: (() => void) | null = null;
    let changes: string[] = [];
    let timer = 0;

    const answer = async (event: Extract<LinkEvent, { type: "request" }>) => {
      let body: { result?: unknown; error?: string };
      try {
        body = { result: await perform(event.action, event.args, event.deadline) };
      } catch (e) {
        body = { error: errorText(e) || "Excel couldn't do that." };
      }
      await post(`${base}/answers/${event.id}`, body).catch(() => undefined);
    };

    const connect = () => {
      const query = new URLSearchParams({ pane: PANE, workbook: workbookName() });
      const opened = new EventSource(`${base}?${query}`);
      source = opened;
      opened.onmessage = ({ data }) => {
        const event = JSON.parse(data) as LinkEvent;
        if (event.type === "linked") setState({ status: "linked" });
        else if (event.type === "request") work = work.then(() => (stopped ? undefined : answer(event)));
        else if (event.type === "replaced" || event.type === "chat_deleted") {
          opened.close(); // Otherwise the browser would connect again and take the link back.
          setState(event.type === "replaced" ? { status: "replaced", workbook: event.workbook } : { status: "chat_deleted" });
        }
      };
      opened.onerror = () => {
        setState({ status: "offline" });
        // The browser gives up after an error answer, such as while the server restarts.
        if (opened.readyState === EventSource.CLOSED && !stopped) retry = window.setTimeout(connect, 3000);
      };
    };
    connect();

    const sendChanges = () => {
      const batch = changes.splice(0);
      void post(`${base}/changes`, { pane: PANE, changes: batch }).catch(() => undefined);
    };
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
      source?.close();
      window.clearTimeout(retry);
      window.clearTimeout(timer);
      stopWatching?.();
    };
  }, [chatId, attempt]);

  return state;
}
