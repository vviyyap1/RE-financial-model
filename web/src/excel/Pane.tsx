import { useCallback, useEffect, useState } from "react";
import { api, type Chat, type Skill } from "../api";
import { ChatView } from "../ChatView";
import { useLink } from "./useLink";
import { usePairing } from "./usePairing";
import { workbookName } from "./workbook";

export function Pane() {
  const { view, askAgain } = usePairing();

  if (view.status === "connected") {
    return (
      <div className="pane">
        <Linked key={view.chat.id} chat={view.chat} onLeave={askAgain} />
      </div>
    );
  }
  return (
    <div className="pane">
      <section className="pairing">
        {view.status === "starting" && <p role="status">Connecting to the app…</p>}
        {view.status === "offline" && <p role="status">Can't reach the app. Start it and this will continue.</p>}
        {view.status === "ended" && (
          <>
            <h1>Not connected</h1>
            <p role="status">{view.reason}</p>
            <div className="actions">
              <button className="button primary" onClick={askAgain}>
                Get a new code
              </button>
            </div>
          </>
        )}
        {view.status === "waiting" && (
          <>
            <h1>Connect this workbook</h1>
            <output className="pair-code" aria-label="Code">
              {view.code}
            </output>
            <ol>
              <li>In the browser, open the chat for this deal.</li>
              <li>
                Choose <strong>Connect Excel</strong> and type the code.
              </li>
            </ol>
            <p>
              That chat's agent can then read and change {workbookName()}. The connection lasts until you disconnect it or the app
              stops.
            </p>
          </>
        )}
      </section>
    </div>
  );
}

function Linked({ chat, onLeave }: { chat: Chat; onLeave: () => void }) {
  const link = useLink(chat.id);
  const [skills, setSkills] = useState<Skill[]>([]);
  const [autoAllow, setAutoAllow] = useState<boolean | null>(null);

  useEffect(() => {
    api.skills().then(setSkills, () => undefined);
    api.settings().then((s) => setAutoAllow(s.auto_allow), () => undefined);
  }, []);

  const changeAutoAllow = async (on: boolean) => {
    await api.changeSettings({ auto_allow: on }).then((s) => setAutoAllow(s.auto_allow), () => undefined);
  };
  const leave = async () => {
    await api.disconnectWorkbook(chat.id).catch(() => undefined);
    onLeave();
  };
  const refresh = useCallback(async () => undefined, []); // usePairing keeps the chat current.

  return (
    <>
      <header className="link-bar">
        <span className={`light ${link}`} aria-hidden />
        <span role="status">
          {link === "linked" && "Linked to this workbook"}
          {link === "connecting" && "Linking…"}
          {link === "offline" && "Can't reach the app. Start it and this will reconnect."}
          {link === "replaced" && "This workbook's chat is open in another panel."}
        </span>
        <button className="link" onClick={() => void leave()}>
          Disconnect
        </button>
      </header>
      <ChatView
        chatId={chat.id}
        summary={chat}
        skills={skills}
        autoAllow={autoAllow}
        onAutoAllow={changeAutoAllow}
        onChange={refresh}
        withFiles={false}
      />
    </>
  );
}
