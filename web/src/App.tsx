import { useCallback, useEffect, useState } from "react";
import { api, errorText, type Chat, type Skill, type Status } from "./api";
import { ChatView } from "./ChatView";
import { Sidebar } from "./Sidebar";
import { SkillsView } from "./SkillsView";
import { useChats } from "./useChats";

export type Route = { page: "new" } | { page: "chat"; id: string } | { page: "skills" };

function readRoute(): Route {
  const [, page, id] = window.location.hash.split("/");
  if (page === "chat" && id) return { page: "chat", id };
  return page === "skills" ? { page: "skills" } : { page: "new" };
}

export function App() {
  const [route, setRoute] = useState(readRoute);
  const [draft, setDraft] = useState(0);
  const { chats, error, setError, refresh: refreshChats } = useChats();
  const [skills, setSkills] = useState<Skill[]>([]);
  const [status, setStatus] = useState<Status | null>(null);
  const [autoAllow, setAutoAllow] = useState<boolean | null>(null); // null until the server says.

  const refreshSkills = useCallback(async () => {
    try {
      setSkills(await api.skills());
    } catch (e) {
      setError(errorText(e));
    }
  }, [setError]);

  const refreshStatus = useCallback(() => void api.status().then(setStatus, () => setStatus(null)), []);

  useEffect(() => {
    void refreshSkills();
    refreshStatus();
    api.settings().then((s) => setAutoAllow(s.auto_allow), () => setAutoAllow(null));
    const onHash = () => setRoute(readRoute());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, [refreshSkills, refreshStatus]);

  const changeAutoAllow = async (on: boolean) => {
    try {
      setAutoAllow((await api.changeSettings({ auto_allow: on })).auto_allow);
      setError(null);
    } catch (e) {
      setError(errorText(e));
    }
  };

  const removeChat = async (chat: Chat) => {
    if (!window.confirm(`Delete "${chat.title}" and its files? This can't be undone.`)) return;
    try {
      await api.deleteChat(chat.id);
      if (route.page === "chat" && route.id === chat.id) window.location.hash = "#/";
      await refreshChats();
    } catch (e) {
      setError(errorText(e));
    }
  };

  const chatId = route.page === "chat" ? route.id : null;

  return (
    <div className="app">
      <Sidebar
        route={route}
        chats={chats}
        status={status}
        onNew={() => setDraft((n) => n + 1)}
        onDelete={removeChat}
      />
      <main>
        {error && (
          <p className="notice error" role="alert">
            {error} <button className="link" onClick={() => void refreshChats()}>Try again</button>
          </p>
        )}
        {status && !status.auth.ready && (
          <div className="notice" role="status">
            <p>The agent isn't signed in on this computer yet. Run this in Terminal, then check again:</p>
            <code>{status.auth.login_command}</code>
            <button className="link" onClick={refreshStatus}>Check again</button>
          </div>
        )}
        {route.page === "skills" ? (
          <SkillsView skills={skills} onChange={refreshSkills} />
        ) : (
          <ChatView
            key={chatId ?? `new-${draft}`}
            chatId={chatId}
            summary={chats?.find((c) => c.id === chatId)}
            skills={skills}
            autoAllow={autoAllow}
            onAutoAllow={changeAutoAllow}
            onChange={refreshChats}
          />
        )}
      </main>
    </div>
  );
}
