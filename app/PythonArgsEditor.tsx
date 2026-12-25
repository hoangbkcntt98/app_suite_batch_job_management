import type { PythonArgRow } from "./lib/jobExamples";
import styles from "./page.module.css";

type Props = {
  rows: PythonArgRow[];
  onChange: (rows: PythonArgRow[]) => void;
  onAdd: () => void;
};

export default function PythonArgsEditor({ rows, onChange, onAdd }: Props) {
  function update(id: string, field: "key" | "value", value: string) {
    onChange(rows.map(row => row.id === id ? { ...row, [field]: value } : row));
  }

  return (
    <fieldset className={styles.argsEditor}>
      <legend>Tham số Python (không bắt buộc)</legend>
      {rows.length === 0 ? (
        <p className={styles.argsEmpty}>Chưa có tham số. Thêm dòng hoặc chọn Example params.</p>
      ) : (
        <div className={styles.argsRows}>
          <div className={styles.argsHeading} aria-hidden="true"><span>KEY</span><span>VALUE</span><span /></div>
          {rows.map((row, index) => (
            <div className={styles.argsRow} key={row.id}>
              <input
                aria-label={`Key dòng ${index + 1}`}
                value={row.key}
                onChange={event => update(row.id, "key", event.target.value)}
                placeholder="--key"
                spellCheck={false}
              />
              <input
                aria-label={`Value dòng ${index + 1}`}
                value={row.value}
                onChange={event => update(row.id, "value", event.target.value)}
                placeholder={row.required ? "Bắt buộc" : row.kind === "flag"
                  ? `true/false; mặc định ${row.defaultValue || "false"}`
                  : row.defaultValue ? `Mặc định: ${row.defaultValue}` : "Trống = mặc định"}
                spellCheck={false}
              />
              <button
                type="button"
                className={styles.removeArg}
                onClick={() => onChange(rows.filter(item => item.id !== row.id))}
                aria-label={`Xóa tham số dòng ${index + 1}`}
                title="Xóa dòng"
              >×</button>
            </div>
          ))}
        </div>
      )}
      <button type="button" className={styles.addArg} onClick={onAdd}>+ Thêm tham số</button>
    </fieldset>
  );
}
