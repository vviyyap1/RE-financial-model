import { useCallback, useEffect, useState } from "react";
import { api, errorText, type Chat, type Skill, type WorkbookChat } from "../api";
import { ChatView } from "../ChatView";
import { useChats } from "../useChats";
import { useLink } from "./useLink";
import { readLink, saveLink, workbookName, type SavedLink } from "./workbook";

const titleFor = (workbook: string) =>
  workbook
    .replace(/\.\w+$/, "")
    .replace(/[_\s]+/g, " ")
    .trim();

export function Pane() {
  const [link, setLink] = useState<SavedLink | null>(readLink);
  const [picking, setPicking] = useState(false);
  const [warning, setWarning] = useState<string | null>(null);

  const choose = async (chatId: string | null) => {
    const next = chatId ? { chatId, workbook: workbookName() } : null;
    setLink(next);
    setPicking(false);
    try {
      await saveLink(next);
      setWarning(null);
    } catch {
      setWarning("Linked for now, but Excel couldn't store the link in this workbook. You'll have to choose the chat again next time.");
    }
  };

  // A copy of a workbook carries its link along, so ask before a copy writes into the first deal's chat.
  const renamed = link !== null && link.workbook !== workbookName();

  return (
    <div className="pane">
      {warning && <p className="notice">{warning}</p>}
      {!link || picking || renamed ? (
        <Picker current={link} renamed={renamed} onChoose={choose} onCancel={picking && !renamed ? () => setPicking(false) : null} />
      ) : (
        <Linked chatId={link.chatId} onChange={() => setPicking(true)} onGone={() => void choose(null)} />
      )}
    </div>
  );
}

type PickerProps = {
  current: SavedLink | null;
  renamed: boolean;
  onChoose: (chatId: string) => Promise<void>;
  onCancel: (() => void) | null;
};

function Picker({ current, renamed, onChoose, onCancel }: PickerProps) {
  const workbook = workbookName();
  const [chats, setChats] = useState<WorkbookChat[] | null>(null);
  const [title, setTitle] = useState(titleFor(workbook));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.chatsFor(workbook).then(
      (found) => {
        setChats(found);
        setError(null);
      },
      (e) => setError(errorText(e)),
    );
  }, [workbook]);
  useEffect(load, [load]);

  const create = async () => {
    setBusy(true);
    try {
      await onChoose((await api.createChat(title.trim() || "New chat", [])).id);
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  };

  const previous = current && chats?.find((c) => c.id === current.chatId);
  return (
    <section className="picker">
      <h1>Which deal is this?</h1>
      <p>
        {renamed && previous
          ? `This file used to be ${current.workbook}, linked to "${previous.title}". Choose that chat again if it is the same deal.`
          : `Link ${workbook} to its chat. The agent in that chat can then read and change this workbook.`}
      </p>
      {error && (
        <p className="notice error" role="alert">
          {error}{" "}
          <button className="link" onClick={load}>
            Try again
          </button>
        </p>
      )}
      {chats && chats.length > 0 && (
        <ul className="chat-choices">
          {chats.map((chat) => (
            <li key={chat.id}>
              <button disabled={busy} onClick={() => void onChoose(chat.id)}>
                <strong>{chat.title}</strong>
                {chat.match && <em>Has this workbook</em>}
                {chat.workbook && <em>Linked now to {chat.workbook}</em>}
                {chat.workbooks.length > 0 && <small>{chat.workbooks.join(", ")}</small>}
              </button>
            </li>
          ))}
        </ul>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void create();
        }}
      >
        <label>
          {chats?.length ? "Or start a new chat for it" : "Start a new chat for it"}
          <input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <div className="actions">
          <button className="button primary" disabled={busy || !chats}>
            Start and link
          </button>
          {onCancel && (
            <button type="button" className="button" onClick={onCancel}>
              Cancel
            </button>
          )}
        </div>
      </form>
    </section>
  );
}

function Linked({ chatId, onChange, onGone }: { chatId: string; onChange: () => void; onGone: () => void }) {
  const [attempt, setAttempt] = useState(0);
  const link = useLink(chatId, attempt);
  const { chats, refresh } = useChats();
  const [skills, setSkills] = useState<Skill[]>([]);
  const [autoAllow, setAutoAllow] = useState<boolean | null>(null);
  const summary: Chat | undefined = chats?.find((c) => c.id === chatId);
  const gone = link.status === "chat_deleted" || (chats !== null && !summary);

  useEffect(() => {
    api.skills().then(setSkills, () => undefined);
    api.settings().then((s) => setAutoAllow(s.auto_allow), () => undefined);
  }, []);

  const changeAutoAllow = async (on: boolean) => {
    await api.changeSettings({ auto_allow: on }).then((s) => setAutoAllow(s.auto_allow), () => undefined);
  };

  if (gone) {
    return (
      <p className="notice">
        The chat for this workbook was deleted.{" "}
        <button className="link" onClick={onGone}>
          Choose another
        </button>
      </p>
    );
  }
  return (
    <>
      <header className="link-bar">
        <span className={`light ${link.status}`} aria-hidden />
        <span role="status">
          {link.status === "linked" && "Linked to this workbook"}
          {link.status === "connecting" && "Linking…"}
          {link.status === "offline" && "Can't reach the app. Start it and this will reconnect."}
          {link.status === "replaced" && `The chat moved to ${link.workbook}.`}
        </span>
        {link.status === "replaced" && (
          <button className="link" onClick={() => setAttempt((n) => n + 1)}>
            Use this workbook
          </button>
        )}
        <button className="link" onClick={onChange}>
          Change chat
        </button>
      </header>
      <ChatView
        key={chatId}
        chatId={chatId}
        summary={summary}
        skills={skills}
        autoAllow={autoAllow}
        onAutoAllow={changeAutoAllow}
        onChange={refresh}
      />
    </>
  );
}
