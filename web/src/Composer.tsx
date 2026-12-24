import { ArrowUp, BookOpen, Paperclip, Square, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Skill } from "./api";

type Props = {
  skills: Skill[];
  active: string[];
  running: boolean;
  disabled: boolean;
  autoAllow: boolean | null;
  onAutoAllow: (on: boolean) => void;
  onToggleSkill: (slug: string) => void;
  onSend: (text: string, files: File[]) => Promise<boolean>;
  onStop: () => void;
};

export function Composer({
  skills,
  active,
  running,
  disabled,
  autoAllow,
  onAutoAllow,
  onToggleSkill,
  onSend,
  onStop,
}: Props) {
  const [text, setText] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [sending, setSending] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const menu = useRef<HTMLDetailsElement>(null);
  const canSend = !running && !sending && !disabled && Boolean(text.trim() || files.length);

  useEffect(() => {
    const close = (event: Event) => {
      const outside = event instanceof KeyboardEvent ? event.key === "Escape" : !menu.current?.contains(event.target as Node);
      if (outside) menu.current?.removeAttribute("open");
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", close);
    };
  }, []);

  const submit = async () => {
    if (!canSend) return;
    setSending(true);
    if (await onSend(text.trim(), files)) {
      setText("");
      setFiles([]);
    }
    setSending(false);
  };

  return (
    <form
      className="composer"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        setFiles((f) => [...f, ...e.dataTransfer.files]);
      }}
    >
      {(files.length > 0 || active.length > 0) && (
        <ul className="chips">
          {active.map((slug) => (
            <li key={slug} className="chip skill">
              <BookOpen size={13} aria-hidden /> {slug}
              <button type="button" aria-label={`Turn off ${slug}`} onClick={() => onToggleSkill(slug)}>
                <X size={13} aria-hidden />
              </button>
            </li>
          ))}
          {files.map((file, i) => (
            <li key={`${file.name}-${i}`} className="chip">
              {file.name}
              <button type="button" aria-label={`Remove ${file.name}`} onClick={() => setFiles(files.filter((_, n) => n !== i))}>
                <X size={13} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      <textarea
        aria-label="Message"
        placeholder="Ask about a deal, or describe what to build"
        rows={2}
        value={text}
        autoFocus
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            void submit();
          }
        }}
      />
      <div className="composer-bar">
        <input
          ref={picker}
          type="file"
          multiple
          hidden
          onChange={(e) => {
            const picked = [...(e.target.files ?? [])];
            setFiles((f) => [...f, ...picked]);
            e.target.value = "";
          }}
        />
        <button type="button" className="button quiet" onClick={() => picker.current?.click()}>
          <Paperclip size={16} aria-hidden /> Attach
        </button>
        <details className="menu" ref={menu}>
          <summary className="button quiet">
            <BookOpen size={16} aria-hidden /> Skills
          </summary>
          <div className="menu-list">
            {skills.map((skill) => (
              <label key={skill.slug}>
                <input type="checkbox" checked={active.includes(skill.slug)} onChange={() => onToggleSkill(skill.slug)} />
                <span>
                  {skill.slug}
                  <small>{skill.description}</small>
                </span>
              </label>
            ))}
            <a href="#/skills">{skills.length ? "Manage skills" : "Write your first skill"}</a>
          </div>
        </details>
        <button
          type="button"
          role="switch"
          aria-checked={autoAllow ?? false}
          className="button quiet switch"
          title="The agent runs commands, opens web pages and uses files on this computer without asking."
          disabled={autoAllow === null}
          onClick={() => onAutoAllow(!autoAllow)}
        >
          <span className="track" aria-hidden /> Auto-allow
        </button>
        {running ? (
          <button type="button" className="send" aria-label="Stop" title="Stop" onClick={onStop}>
            <Square size={14} fill="currentColor" aria-hidden />
          </button>
        ) : (
          <button className="send" aria-label="Send" title="Send" disabled={!canSend}>
            <ArrowUp size={18} aria-hidden />
          </button>
        )}
      </div>
    </form>
  );
}
