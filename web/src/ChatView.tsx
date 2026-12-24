import { FileSpreadsheet, FolderOpen, Pencil, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  errorText,
  listen,
  type Block,
  type Chat,
  type ChatDetail,
  type Decision,
  type PermissionRequest,
  type Skill,
  type Stream,
  type StreamEvent,
} from "./api";
import { ConnectExcel } from "./ConnectExcel";
import { Composer } from "./Composer";
import { FilesPanel, useFilesPanel } from "./FilesPanel";
import { MessageView, PermissionCard } from "./Message";

type Props = {
  chatId: string | null;
  /** This chat in the chat list, which is refreshed every few seconds. */
  summary?: Chat;
  skills: Skill[];
  autoAllow: boolean | null;
  onAutoAllow: (on: boolean) => Promise<void>;
  onChange: () => Promise<void>;
  /** The add-in has no room for the Files panel, and may not list files. */
  withFiles?: boolean;
};

const titleFrom = (text: string) => {
  const line = text.trim().split("\n")[0];
  return line.length > 60 ? `${line.slice(0, 57).trimEnd()}…` : line;
};

export function ChatView({ chatId, summary, skills, autoAllow, onAutoAllow, onChange, withFiles = true }: Props) {
  const [chat, setChat] = useState<ChatDetail | null>(null);
  const [draftSkills, setDraftSkills] = useState<string[]>([]);
  const [permissions, setPermissions] = useState<PermissionRequest[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showFiles, setShowFiles] = useFilesPanel();
  const [connecting, setConnecting] = useState(false);
  const [ignored, setIgnored] = useState<string | null>(null); // A workbook the analyst chose not to connect.
  const [filesVersion, setFilesVersion] = useState(0);
  const stream = useRef<Stream | null>(null);
  const alive = useRef(true);
  const scroller = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);

  const setBlocks = useCallback((messageId: number, change: (blocks: Block[]) => Block[]) => {
    setChat((c) => {
      if (!c) return c;
      const known = c.messages.some((m) => m.id === messageId);
      const messages = known ? c.messages : [...c.messages, { id: messageId, role: "assistant" as const, blocks: [] }];
      return { ...c, messages: messages.map((m) => (m.id === messageId ? { ...m, blocks: change(m.blocks) } : m)) };
    });
  }, []);

  const follow = useCallback(
    (id: string) => {
      stream.current?.close();
      setRunning(true);
      let messageId = 0;
      const finish = async () => {
        source.close();
        try {
          const latest = await api.chat(id);
          if (!alive.current || stream.current !== source) return;
          setChat(latest);
        } catch (e) {
          if (alive.current) setError(errorText(e));
        }
        if (!alive.current) return;
        setRunning(false);
        setPermissions([]);
        setFilesVersion((v) => v + 1);
        void onChange();
      };
      // If the connection drops, this connects again and gets a new snapshot.
      const source = listen<StreamEvent>(`/chats/${id}/stream`, (event) => {
        switch (event.type) {
          case "snapshot":
            messageId = event.message_id;
            setBlocks(messageId, () => event.blocks);
            setPermissions(event.permissions);
            break;
          case "block":
            setBlocks(messageId, (blocks) => {
              const next = [...blocks];
              next[event.index] = event.block;
              return next;
            });
            // A finished step may have made a file.
            if (event.block.type === "tool" && event.block.result !== null) setFilesVersion((v) => v + 1);
            break;
          case "delta":
            setBlocks(messageId, (blocks) =>
              blocks.map((b, i) => (i === event.index && b.type === "text" ? { ...b, text: b.text + event.text } : b)),
            );
            break;
          case "permission":
            setPermissions((all) => [...all, event.request]);
            break;
          case "permission_done":
            setPermissions((all) => all.filter((r) => r.id !== event.id));
            break;
          default:
            void finish();
        }
      });
      stream.current = source;
    },
    [onChange, setBlocks],
  );

  useEffect(() => {
    alive.current = true;
    if (chatId) {
      api.chat(chatId).then(
        (loaded) => {
          if (!alive.current) return;
          setChat(loaded);
          if (loaded.running) follow(chatId);
        },
        (e) => alive.current && setError(errorText(e)),
      );
    }
    return () => {
      alive.current = false;
      stream.current?.close();
    };
  }, [chatId, follow]);

  // Show messages that were sent from Excel or another window.
  const seen = useRef({ running, updatedAt: "" });
  seen.current = { running, updatedAt: chat?.updated_at ?? "" };
  useEffect(() => {
    if (!summary || !seen.current.updatedAt || seen.current.running) return;
    if (!summary.running && summary.updated_at <= seen.current.updatedAt) return;
    api.chat(summary.id).then(
      (latest) => {
        if (!alive.current || seen.current.running) return;
        setChat(latest);
        if (latest.running) follow(latest.id);
      },
      () => undefined, // The next refresh tries again.
    );
  }, [summary, follow]);

  const rename = async () => {
    const title = window.prompt("Name this chat", summary?.title ?? chat?.title)?.trim();
    if (!title) return;
    try {
      const { title: saved } = await api.changeChat(chatId!, { title });
      setChat((c) => c && { ...c, title: saved });
      void onChange();
    } catch (e) {
      setError(errorText(e));
    }
  };

  // Keep the newest text in view, unless the analyst scrolled up to read.
  useEffect(() => {
    const el = scroller.current;
    if (el && atBottom.current) el.scrollTop = el.scrollHeight;
  }, [chat, permissions]);

  const send = async (text: string, files: File[]) => {
    setError(null);
    try {
      const id = chatId ?? (await api.createChat(titleFrom(text) || files[0].name, draftSkills)).id;
      const paths: string[] = [];
      for (const file of files) paths.push((await api.upload(id, file)).path);
      if (paths.length) setFilesVersion((v) => v + 1);
      const attached = paths.length ? `Attached files:\n${paths.map((p) => `- \`${p}\``).join("\n")}` : "";
      await api.send(id, [text, attached].filter(Boolean).join("\n\n"));
      void onChange();
      if (!chatId) {
        window.location.hash = `#/chat/${id}`;
        return true;
      }
      atBottom.current = true;
      setChat(await api.chat(id));
      follow(id);
      return true;
    } catch (e) {
      setError(errorText(e));
      return false;
    }
  };

  const toggleSkill = async (slug: string) => {
    const now = chat?.skills ?? draftSkills;
    const next = now.includes(slug) ? now.filter((s) => s !== slug) : [...now, slug];
    if (!chatId) return setDraftSkills(next);
    try {
      const { skills: saved } = await api.changeChat(chatId, { skills: next });
      setChat((c) => c && { ...c, skills: saved });
    } catch (e) {
      setError(errorText(e));
    }
  };

  const answer = async (request: PermissionRequest, decision: Decision) => {
    try {
      await api.answer(chatId!, request.id, decision);
    } catch (e) {
      setError(errorText(e));
    }
  };

  const stop = async () => {
    try {
      await api.stop(chatId!);
    } catch (e) {
      setError(errorText(e));
    }
  };

  const disconnect = async () => {
    try {
      await api.disconnectWorkbook(chatId!);
      void onChange();
    } catch (e) {
      setError(errorText(e));
    }
  };
  const asking = summary?.workbook_asking ?? null;
  const showConnect = connecting || (asking !== null && asking !== ignored);

  const composer = (
    <Composer
      skills={skills}
      active={chat?.skills ?? draftSkills}
      running={running}
      disabled={Boolean(chatId) && !chat}
      autoAllow={autoAllow}
      onAutoAllow={(on) => void onAutoAllow(on)}
      onToggleSkill={(slug) => void toggleSkill(slug)}
      onSend={send}
      onStop={() => void stop()}
    />
  );
  const problem = error && (
    <p className="notice error" role="alert">
      {error}
    </p>
  );

  if (!chatId) {
    return (
      <section className="start">
        <h1>What deal are you working on?</h1>
        <p>Ask a question, or attach a rent roll, T-12 or offering memo. Each chat starts with its own copy of your Excel model.</p>
        {problem}
        {composer}
        {connecting ? (
          <ConnectExcel
            chatId={null}
            asking={null}
            onConnected={(connected) => {
              void onChange();
              window.location.hash = `#/chat/${connected.id}`;
            }}
            onClose={() => setConnecting(false)}
          />
        ) : (
          <button className="button quiet connect-start" onClick={() => setConnecting(true)}>
            <FileSpreadsheet size={16} aria-hidden /> Connect a workbook that is open in Excel
          </button>
        )}
      </section>
    );
  }

  const last = chat?.messages.at(-1)?.blocks.at(-1);
  const waiting = running && !permissions.length && (last?.type !== "text" || !last.text);

  return (
    <div className="chat-layout">
      <section className="chat">
        <header>
          <h1 className="ellipsis">{summary?.title ?? chat?.title}</h1>
          <button className="icon-button" aria-label="Rename chat" title="Rename chat" onClick={() => void rename()}>
            <Pencil size={14} aria-hidden />
          </button>
          {summary?.workbook ? (
            <span className={summary.workbook_open ? "linked-workbook" : "linked-workbook closed"}>
              <FileSpreadsheet size={15} aria-hidden />
              <span
                className="ellipsis"
                title={summary.workbook_open ? "Connected in Excel" : "Connected, but its Deal chat panel is closed in Excel"}
              >
                {summary.workbook}
              </span>
              <button className="icon-button" aria-label="Disconnect Excel" title="Disconnect Excel" onClick={() => void disconnect()}>
                <X size={14} aria-hidden />
              </button>
            </span>
          ) : (
            <button className="button" onClick={() => setConnecting(true)}>
              <FileSpreadsheet size={16} aria-hidden /> Connect Excel
            </button>
          )}
          <button className="button" aria-expanded={showFiles} onClick={() => setShowFiles(!showFiles)}>
            <FolderOpen size={16} aria-hidden /> Files
          </button>
        </header>
        <div
          className="messages"
          ref={scroller}
          onScroll={({ currentTarget: el }) => {
            atBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 60;
          }}
        >
          <div className="column">
            {chat?.messages.map((message) => (
              <MessageView key={message.id} message={message} live={running && message === chat.messages.at(-1)} />
            ))}
            {permissions.map((request) => (
              <PermissionCard key={request.id} request={request} onAnswer={(d) => void answer(request, d)} />
            ))}
            {waiting && (
              <p className="working" role="status">
                <span className="dot" /> Working
              </p>
            )}
          </div>
        </div>
        <div className="column">
          {problem}
          {showConnect && (
            <ConnectExcel
              chatId={chatId}
              asking={asking}
              onConnected={() => {
                setConnecting(false);
                void onChange();
              }}
              onClose={() => {
                setConnecting(false);
                setIgnored(asking);
              }}
            />
          )}
          {composer}
        </div>
      </section>
      {withFiles && showFiles && <FilesPanel chatId={chatId} version={filesVersion} onClose={() => setShowFiles(false)} />}
    </div>
  );
}
