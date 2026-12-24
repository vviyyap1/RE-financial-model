import { Plus, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { api, ApiError, errorText, type Skill } from "./api";
import { size } from "./FilesPanel";

type Props = { skills: Skill[]; onChange: () => Promise<void> };

export function SkillsView({ skills, onChange }: Props) {
  const [editing, setEditing] = useState<Skill | "new" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const picker = useRef<HTMLInputElement>(null);

  const upload = async (files: File[]) => {
    if (files.length === 0 || uploading) return;
    setError(null);
    if (files.length > 1) return setError("Add one skill file at a time.");
    setUploading(true);
    try {
      let added: Skill;
      try {
        added = await api.importSkill(files[0], false);
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 409)) throw e;
        if (!window.confirm(`${e.message} Replace it with this file? Any changes you made to it will be lost.`)) return;
        added = await api.importSkill(files[0], true);
      }
      await onChange();
      setEditing(added);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setUploading(false);
    }
  };

  if (editing) {
    const close = async () => {
      await onChange();
      setEditing(null);
    };
    return <SkillForm skill={editing === "new" ? null : editing} onDone={close} onCancel={() => setEditing(null)} />;
  }
  return (
    <section
      className="page skills"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        void upload([...e.dataTransfer.files]);
      }}
    >
      <header>
        <h1>Skills</h1>
        <div className="actions">
          <input
            ref={picker}
            type="file"
            accept=".skill,.zip"
            hidden
            aria-label="Skill file"
            onChange={(e) => {
              const picked = [...(e.target.files ?? [])];
              e.target.value = "";
              void upload(picked);
            }}
          />
          <button className="button" disabled={uploading} onClick={() => picker.current?.click()}>
            <Upload size={16} aria-hidden /> {uploading ? "Uploading…" : "Upload skill"}
          </button>
          <button className="button primary" onClick={() => setEditing("new")}>
            <Plus size={16} aria-hidden /> New skill
          </button>
        </div>
      </header>
      {error && <p className="notice error" role="alert">{error}</p>}
      <p>A skill teaches the agent how you want a task done. Turn it on in any chat from the Skills menu under the message box. To add one from a file, upload it or drop it here.</p>
      <ul className="skill-list">
        {skills.map((skill) => (
          <li key={skill.slug}>
            <button onClick={() => setEditing(skill)}>
              <strong>{skill.slug}</strong>
              <span>{skill.description}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function SkillForm({ skill, onDone, onCancel }: { skill: Skill | null; onDone: () => Promise<void>; onCancel: () => void }) {
  const [name, setName] = useState(skill?.slug ?? "");
  const [description, setDescription] = useState(skill?.description ?? "");
  const [instructions, setInstructions] = useState(skill?.instructions ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const files = skill?.files ?? [];

  const run = async (action: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      await onDone();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  };

  return (
    <form
      className="page"
      onSubmit={(e) => {
        e.preventDefault();
        void run(() =>
          skill ? api.updateSkill(skill.slug, description, instructions) : api.createSkill(name, description, instructions),
        );
      }}
    >
      <h1>{skill ? skill.slug : "New skill"}</h1>
      {skill?.notes?.map((note) => <p key={note} className="notice" role="status">{note}</p>)}
      {!skill && (
        <label>
          Name
          <input required maxLength={200} value={name} autoFocus onChange={(e) => setName(e.target.value)} placeholder="Rent roll check" />
        </label>
      )}
      <label>
        When to use it
        <input
          required
          maxLength={1024}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Use when a rent roll is attached or its totals are in question"
        />
      </label>
      <label>
        Instructions
        <textarea
          required
          rows={16}
          value={instructions}
          onChange={(e) => setInstructions(e.target.value)}
          placeholder="Write the steps, checks and output format you want. Markdown works."
        />
      </label>
      {files.length > 0 && (
        <section className="skill-files" aria-label="Files in this skill">
          <h2>Files in this skill</h2>
          <p className="hint">Skills can include scripts the agent may run, so only add ones from people you trust.</p>
          <ul>
            {files.map((file) => (
              <li key={file.path}>
                <span>{file.path}</span>
                <small>{size(file.size)}</small>
              </li>
            ))}
          </ul>
        </section>
      )}
      {error && <p className="notice error" role="alert">{error}</p>}
      <div className="actions">
        <button className="button primary" disabled={busy}>Save skill</button>
        <button type="button" className="button" onClick={onCancel}>Cancel</button>
        {skill && (
          <button
            type="button"
            className="button danger"
            disabled={busy}
            onClick={() => {
              if (window.confirm(`Delete ${skill.slug}? It will be turned off in every chat.`)) void run(() => api.deleteSkill(skill.slug));
            }}
          >
            Delete
          </button>
        )}
      </div>
    </form>
  );
}
