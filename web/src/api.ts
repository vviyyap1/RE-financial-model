export type Block =
  | { type: "text"; text: string }
  | { type: "error"; text: string }
  | { type: "tool"; id: string; name: string; input: Record<string, unknown>; result: string | null; is_error: boolean };

export type Message = { id: number; role: "user" | "assistant"; blocks: Block[] };
export type Chat = {
  id: string;
  title: string;
  skills: string[];
  updated_at: string;
  running: boolean;
  /** The Excel workbook connected to this chat, and whether its panel is open now. */
  workbook: string | null;
  workbook_open: boolean;
  /** A workbook that shows a code in Excel and probably belongs to this chat. */
  workbook_asking: string | null;
};
export type PairingState =
  | { status: "waiting" }
  | { status: "connected"; chat: Chat }
  | { status: "ended"; reason: string };
export type ChatDetail = Chat & { messages: Message[] };
export type Skill = {
  slug: string;
  description: string;
  instructions: string;
  files?: { path: string; size: number }[];
  notes?: string[];
};
export type FileInfo = { path: string; section: "input" | "output" | "work"; size: number; modified: number };
export type Status = { model: string; auth: { mode: "plan" | "api_key"; ready: boolean; login_command?: string | null } };
export type AppSettings = { auto_allow: boolean };
export type Decision = "allow" | "allow_chat" | "deny";
export type PermissionRequest = {
  id: string;
  tool: string;
  input: Record<string, unknown>;
  reason: string | null;
  can_remember: boolean;
};
export type StreamEvent =
  | { type: "idle" }
  | { type: "done" }
  | { type: "snapshot"; message_id: number; blocks: Block[]; permissions: PermissionRequest[] }
  | { type: "block"; index: number; block: Block }
  | { type: "delta"; index: number; text: string }
  | { type: "permission"; request: PermissionRequest }
  | { type: "permission_done"; id: string };

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

// The add-in's secret for its connection. The browser window has none.
let session: string | null = null;
export const setSession = (secret: string | null) => (session = secret);
const sessionHeader = (): Record<string, string> => (session ? { "X-Excel-Session": session } : {});

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const isForm = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: { ...sessionHeader(), ...(body && !isForm ? { "Content-Type": "application/json" } : {}) },
      body: isForm ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("Can't reach the app's server. Check that it is still running.");
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    if (typeof detail === "string") throw new ApiError(detail, response.status);
    throw new ApiError(
      Array.isArray(detail) && detail[0]?.msg ? detail[0].msg : `The server answered with error ${response.status}.`,
      response.status,
    );
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export type Stream = { close: () => void };

/** Read a stream of server events, and connect again if it drops. EventSource can't send the add-in's secret. */
export function listen<T>(path: string, onEvent: (event: T) => void, onDrop?: () => void): Stream {
  const abort = new AbortController();
  const { signal } = abort;
  const read = async () => {
    const response = await fetch(`/api${path}`, { headers: sessionHeader(), signal });
    if (!response.ok || !response.body) return response.status < 500;
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return false;
      const events = (buffer + value).split("\n\n");
      buffer = events.pop()!;
      for (const event of events) {
        if (signal.aborted) return true;
        if (event.startsWith("data: ")) onEvent(JSON.parse(event.slice(6)) as T);
      }
    }
  };
  void (async () => {
    while (!signal.aborted) {
      const refused = await read().catch(() => false);
      if (signal.aborted) return;
      onDrop?.();
      if (refused) return;
      await new Promise((resolve) => setTimeout(resolve, 2000));
    }
  })();
  return { close: () => abort.abort() };
}

export const api = {
  status: () => call<Status>("GET", "/status"),
  settings: () => call<AppSettings>("GET", "/settings"),
  changeSettings: (settings: AppSettings) => call<AppSettings>("PUT", "/settings", settings),
  chats: () => call<Chat[]>("GET", "/chats"),
  chat: (id: string) => call<ChatDetail>("GET", `/chats/${id}`),
  askToConnect: (workbook: string, last_chat?: string) =>
    call<{ secret: string; code: string }>("POST", "/excel/pairing", { workbook, last_chat }),
  pairing: () => call<PairingState>("GET", "/excel/pairing"),
  connectWorkbook: (code: string, chat_id: string | null, move: boolean) =>
    call<Chat>("POST", "/excel/connect", { code, chat_id, move }),
  disconnectWorkbook: (id: string) => call<void>("DELETE", `/chats/${id}/excel/connection`),
  answerExcel: (id: string, request: string, answer: { result?: unknown; error?: string }) =>
    call<void>("POST", `/chats/${id}/excel/answers/${request}`, answer),
  excelChanges: (id: string, pane: string, changes: string[]) =>
    call<void>("POST", `/chats/${id}/excel/changes`, { pane, changes }),
  createChat: (title: string, skills: string[]) => call<Chat>("POST", "/chats", { title, skills }),
  changeChat: (id: string, change: { title?: string; skills?: string[] }) => call<Chat>("PATCH", `/chats/${id}`, change),
  deleteChat: (id: string) => call<void>("DELETE", `/chats/${id}`),
  send: (id: string, text: string) => call<{ message_id: number }>("POST", `/chats/${id}/messages`, { text }),
  stop: (id: string) => call<void>("POST", `/chats/${id}/stop`),
  answer: (id: string, request: string, decision: Decision) =>
    call<void>("POST", `/chats/${id}/permissions/${request}`, { decision }),
  files: (id: string) => call<FileInfo[]>("GET", `/chats/${id}/files`),
  upload: (id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return call<{ path: string }>("POST", `/chats/${id}/files`, form);
  },
  showInFinder: (id: string) => call<void>("POST", `/chats/${id}/finder`),
  skills: () => call<Skill[]>("GET", "/skills"),
  createSkill: (name: string, description: string, instructions: string) =>
    call<Skill>("POST", "/skills", { name, description, instructions }),
  importSkill: (file: File, replace: boolean) => {
    const form = new FormData();
    form.append("file", file);
    return call<Skill>("POST", `/skills/import?replace=${replace}`, form);
  },
  updateSkill: (slug: string, description: string, instructions: string) =>
    call<Skill>("PUT", `/skills/${slug}`, { description, instructions }),
  deleteSkill: (slug: string) => call<void>("DELETE", `/skills/${slug}`),
};

export const fileUrl = (chat: string, path: string) =>
  `/api/chats/${chat}/files/${path.split("/").map(encodeURIComponent).join("/")}`;

export const errorText = (error: unknown) => (error instanceof Error ? error.message : String(error));
