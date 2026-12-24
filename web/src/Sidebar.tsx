import { BookOpen, Plus, Trash2 } from "lucide-react";
import type { Chat, Status } from "./api";
import type { Route } from "./App";

type Props = {
  route: Route;
  chats: Chat[] | null;
  status: Status | null;
  onNew: () => void;
  onDelete: (chat: Chat) => void;
};

export function Sidebar({ route, chats, status, onNew, onDelete }: Props) {
  return (
    <nav className="sidebar" aria-label="Main">
      <p className="brand">RE Financial Model</p>
      <a className="nav-item" href="#/" aria-current={route.page === "new" ? "page" : undefined} onClick={onNew}>
        <Plus size={17} aria-hidden /> New
      </a>
      <a className="nav-item" href="#/skills" aria-current={route.page === "skills" ? "page" : undefined}>
        <BookOpen size={17} aria-hidden /> Skills
      </a>
      <h2>Recents</h2>
      <ul className="recents">
        {chats?.map((chat) => (
          <li key={chat.id}>
            <a
              className="nav-item"
              href={`#/chat/${chat.id}`}
              title={chat.title}
              aria-current={route.page === "chat" && route.id === chat.id ? "page" : undefined}
            >
              <span className="ellipsis">{chat.title}</span>
              {chat.running && <span className="dot" role="img" aria-label="Working" />}
            </a>
            <button className="icon-button" aria-label={`Delete ${chat.title}`} onClick={() => onDelete(chat)}>
              <Trash2 size={15} aria-hidden />
            </button>
          </li>
        ))}
      </ul>
      {chats?.length === 0 && <p className="hint">Your chats will show up here.</p>}
      {status && (
        <p className="sidebar-foot">
          Powered by Claude
          <br />
          {status.model}, {status.auth.mode === "plan" ? "your Claude plan" : "API key"}
        </p>
      )}
    </nav>
  );
}
