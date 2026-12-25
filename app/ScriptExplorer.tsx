import { useMemo } from "react";
import styles from "./page.module.css";

type Folder = {
  path: string;
  folders: Map<string, Folder>;
  files: string[];
};

function buildTree(paths: string[]): Folder {
  const root: Folder = { path: "jobs", folders: new Map(), files: [] };
  for (const path of [...new Set(paths)].sort()) {
    const [base, ...parts] = path.split("/");
    if (base !== root.path || parts.length === 0) continue;
    const file = parts.pop()!;
    let folder = root;
    for (const part of parts) {
      let child = folder.folders.get(part);
      if (!child) {
        child = { path: `${folder.path}/${part}`, folders: new Map(), files: [] };
        folder.folders.set(part, child);
      }
      folder = child;
    }
    folder.files.push(file);
  }
  return root;
}

type Selection = { value: string; onSelect: (path: string) => void };

function FolderBranch({ folder, value, onSelect }: Selection & { folder: Folder }) {
  return (
    <details open={folder.path === "jobs" || value.startsWith(`${folder.path}/`)} className={styles.folder}>
      <summary>{folder.path.split("/").pop()}/</summary>
      <ul>
        {[...folder.folders.values()].map(child => (
          <li key={child.path}><FolderBranch folder={child} value={value} onSelect={onSelect} /></li>
        ))}
        {folder.files.map(file => {
          const path = `${folder.path}/${file}`;
          return (
            <li key={file}>
              <button type="button" aria-pressed={value === path} title={path}
                className={styles.fileEntry} onClick={() => onSelect(path)}>
                {file}
              </button>
            </li>
          );
        })}
      </ul>
    </details>
  );
}

export default function ScriptExplorer({ scripts, value, onSelect, loading }: Selection & {
  scripts: string[];
  loading: boolean;
}) {
  const tree = useMemo(() => buildTree(scripts), [scripts]);
  return (
    <fieldset className={styles.explorer}>
      <legend>File Python (bắt buộc)</legend>
      <div className={styles.explorerPane} aria-busy={loading}>
        {scripts.length > 0
          ? <FolderBranch folder={tree} value={value} onSelect={onSelect} />
          : <p>{loading ? "Đang tải danh sách file…" : "Không có file Python trong jobs/."}</p>}
      </div>
      <div className={styles.selectedPath} aria-live="polite">
        {value ? <>Đã chọn: <code>{value}</code>
          {!loading && !scripts.includes(value) && " (không có trong danh sách hiện tại)"}</>
          : "Chưa chọn file. Bấm tên thư mục để mở, bấm tên file để chọn."}
      </div>
    </fieldset>
  );
}
