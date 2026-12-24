import { ChevronRight, Download, FolderOpen, Plus, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorText, fileUrl, type FileInfo } from "./api";

export const size = (bytes: number) =>
  bytes < 1024 ? `${bytes} B` : bytes < 1024 ** 2 ? `${Math.round(bytes / 1024)} KB` : `${(bytes / 1024 ** 2).toFixed(1)} MB`;

const WIDE = "(min-width: 1000px)";
const OPEN = "files-panel";

/** Whether the panel shows. Open at first on a wide screen, where the choice is remembered, and closed on a narrow one. */
export function useFilesPanel() {
  const [open, setOpen] = useState(() => window.matchMedia(WIDE).matches && localStorage.getItem(OPEN) !== "closed");
  const change = (next: boolean) => {
    setOpen(next);
    if (window.matchMedia(WIDE).matches) localStorage.setItem(OPEN, next ? "open" : "closed");
  };
  return [open, change] as const;
}

function FileList({ chatId, files }: { chatId: string; files: FileInfo[] }) {
  return (
    <ul>
      {files.map((file) => (
        <li key={file.path}>
          <a href={fileUrl(chatId, file.path)} download title={`Download ${file.path}`}>
            <span>{file.path.replace(/^(input|output|work)\//, "")}</span>
            <small>{size(file.size)}</small>
            <Download size={14} aria-hidden />
          </a>
        </li>
      ))}
    </ul>
  );
}

export function FilesPanel({ chatId, version, onClose }: { chatId: string; version: number; onClose: () => void }) {
  const [files, setFiles] = useState<FileInfo[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const latest = useRef(0);

  const refresh = useCallback(async () => {
    const request = ++latest.current;
    try {
      const found = await api.files(chatId);
      if (request === latest.current) setFiles(found.sort((a, b) => b.modified - a.modified));
    } catch (e) {
      if (request === latest.current) setError(errorText(e));
    }
  }, [chatId]);

  useEffect(() => void refresh(), [refresh, version]);

  const add = async (picked: File[]) => {
    setAdding(true);
    setError(null);
    try {
      for (const file of picked) await api.upload(chatId, file);
    } catch (e) {
      setError(errorText(e));
    }
    setAdding(false);
    void refresh();
  };

  const reveal = async () => {
    setError(null);
    try {
      await api.showInFinder(chatId);
    } catch (e) {
      setError(errorText(e));
    }
  };

  const input = files?.filter((f) => f.section === "input") ?? [];
  const work = files?.filter((f) => f.section === "work") ?? [];
  const output = files?.filter((f) => f.section !== "input" && f.section !== "work") ?? [];

  return (
    <aside className="files" aria-label="Files">
      <header>
        <h2>Files</h2>
        <button className="link" onClick={() => void reveal()}>
          <FolderOpen size={14} aria-hidden /> Show in Finder
        </button>
        <button className="icon-button" aria-label="Close files" onClick={onClose}>
          <X size={16} aria-hidden />
        </button>
      </header>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      {files && (
        <>
          <section aria-label="Input files">
            <header>
              <h3>
                Input <small>{input.length}</small>
              </h3>
              <input
                ref={picker}
                type="file"
                multiple
                hidden
                onChange={(e) => {
                  const picked = [...(e.target.files ?? [])];
                  e.target.value = "";
                  void add(picked);
                }}
              />
              <button className="link" disabled={adding} onClick={() => picker.current?.click()}>
                <Plus size={14} aria-hidden /> {adding ? "Adding…" : "Add files"}
              </button>
            </header>
            {input.length === 0 && <p className="hint">Files you add for this deal show up here.</p>}
            <FileList chatId={chatId} files={input} />
          </section>
          <section aria-label="Output files">
            <header>
              <h3>
                Output <small>{output.length}</small>
              </h3>
            </header>
            {output.length === 0 && <p className="hint">Files the agent makes for you show up here.</p>}
            <FileList chatId={chatId} files={output} />
          </section>
          {work.length > 0 && (
            <details className="tool">
              <summary>
                <ChevronRight size={14} aria-hidden /> Working files <small>{work.length}</small>
              </summary>
              <FileList chatId={chatId} files={work} />
            </details>
          )}
        </>
      )}
    </aside>
  );
}
