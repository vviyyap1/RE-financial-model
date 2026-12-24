import { ChevronRight } from "lucide-react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Block, Decision, Message, PermissionRequest } from "./api";

const VERBS: Record<string, [doing: string, done: string]> = {
  Read: ["Reading", "Read"],
  Write: ["Writing", "Wrote"],
  Edit: ["Editing", "Edited"],
  Glob: ["Finding files", "Found files"],
  Grep: ["Searching files", "Searched files"],
  Bash: ["Running a command", "Ran a command"],
  WebSearch: ["Searching the web", "Searched the web"],
  WebFetch: ["Opening a web page", "Opened a web page"],
  Skill: ["Using a skill", "Used a skill"],
  mcp__excel__overview: ["Looking over the workbook", "Looked over the workbook"],
  mcp__excel__read: ["Reading cells in Excel", "Read cells in Excel"],
  mcp__excel__find: ["Searching the workbook", "Searched the workbook"],
  mcp__excel__write: ["Writing to Excel", "Wrote to Excel"],
  mcp__excel__what_if: ["Testing scenarios in Excel", "Tested scenarios in Excel"],
  mcp__excel__check_errors: ["Checking the workbook for errors", "Checked the workbook for errors"],
};

/** The part of a tool's input that tells the analyst what it is about. */
function subject(input: Record<string, unknown>) {
  if (Array.isArray(input.writes)) return input.writes.map((w) => w?.address).join(", ");
  if (typeof input.address === "string") return input.address;
  if (typeof input.text === "string") return input.text;
  const value = input.description ?? input.file_path ?? input.skill ?? input.query ?? input.url ?? input.pattern ?? input.command;
  if (typeof value !== "string") return "";
  return input.file_path === value ? value.split("/").at(-1)! : value;
}

function details(input: Record<string, unknown>) {
  return typeof input.command === "string" ? input.command : JSON.stringify(input, null, 2);
}

function Text({ text }: { text: string }) {
  return (
    <div className="prose">
      <Markdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noreferrer">
              {children}
            </a>
          ),
          table: ({ children }) => (
            <div className="table-scroll">
              <table>{children}</table>
            </div>
          ),
          // Loading an image could send deal data to another site, so show its text only.
          img: ({ alt }) => <em>[image: {alt || "no description"}]</em>,
        }}
      >
        {text}
      </Markdown>
    </div>
  );
}

function ToolStep({ block, live }: { block: Extract<Block, { type: "tool" }>; live: boolean }) {
  const [doing, done] = VERBS[block.name] ?? [`Using ${block.name}`, `Used ${block.name}`];
  const pending = block.result === null;
  const verb = pending ? (live ? doing : `${doing} (not finished)`) : block.is_error ? `${doing} (didn't work)` : done;
  return (
    <details className="tool">
      <summary>
        <ChevronRight size={14} aria-hidden />
        <span>{verb}</span>
        <span className="ellipsis subject">{subject(block.input)}</span>
      </summary>
      <pre>{details(block.input)}</pre>
      {block.result && <pre className={block.is_error ? "bad" : undefined}>{block.result}</pre>}
    </details>
  );
}

export function MessageView({ message, live }: { message: Message; live: boolean }) {
  return (
    <article className={message.role} aria-label={message.role === "user" ? "You" : "Agent"}>
      {message.blocks.map((block, i) => {
        if (block.type === "tool") return <ToolStep key={i} block={block} live={live} />;
        if (block.type === "error") return <p key={i} className="notice error">{block.text}</p>;
        return <Text key={i} text={block.text} />;
      })}
    </article>
  );
}

const ASKS: Record<string, string> = {
  Bash: "The agent wants to run a command on this computer",
  WebFetch: "The agent wants to open a web page",
  Read: "The agent wants to read a file outside this chat's folder",
  Write: "The agent wants to write a file outside this chat's folder",
  Edit: "The agent wants to change a file outside this chat's folder",
};
const REMEMBER: Record<string, string> = {
  Bash: "Allow all commands in this chat",
  WebFetch: "Allow all web pages in this chat",
};

export function PermissionCard({ request, onAnswer }: { request: PermissionRequest; onAnswer: (d: Decision) => void }) {
  const title = ASKS[request.tool] ?? `The agent wants to use ${request.tool}`;
  return (
    <section className="permission" aria-label={title}>
      <h2>{title}</h2>
      {typeof request.input.description === "string" && <p>{request.input.description}</p>}
      <pre>{details(request.input)}</pre>
      {request.reason && <p className="hint">{request.reason}</p>}
      <div className="actions">
        <button className="button primary" onClick={() => onAnswer("allow")}>Allow once</button>
        {request.can_remember && REMEMBER[request.tool] && (
          <button className="button" onClick={() => onAnswer("allow_chat")}>{REMEMBER[request.tool]}</button>
        )}
        <button className="button" onClick={() => onAnswer("deny")}>Don't allow</button>
      </div>
    </section>
  );
}
