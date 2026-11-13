import React, { Suspense, lazy } from "react";

const MonacoEditor = lazy(() => import("@monaco-editor/react"));

interface CodeEditorPanelProps {
  filename: string;
  language: string;
  value: string;
  onChange: (next: string) => void;
  readOnly?: boolean;
  height?: string;
}

function mapLanguage(filename: string, fallback: string): string {
  if (filename.endsWith(".ts") || filename.endsWith(".tsx")) return "typescript";
  if (filename.endsWith(".js") || filename.endsWith(".jsx")) return "javascript";
  if (filename.endsWith(".py")) return "python";
  if (filename.endsWith(".json")) return "json";
  if (filename.endsWith(".md")) return "markdown";
  if (filename.endsWith(".rs")) return "rust";
  return fallback || "plaintext";
}

export const CodeEditorPanel: React.FC<CodeEditorPanelProps> = ({
  filename,
  language,
  value,
  onChange,
  readOnly = false,
  height = "380px",
}) => {
  const monacoLang = mapLanguage(filename, language);

  return (
    <div className="border border-secondary-subtle rounded overflow-hidden bg-dark">
      <div className="px-3 py-1 border-bottom border-secondary-subtle d-flex justify-content-between align-items-center small text-secondary">
        <span className="df-mono text-light">{filename || "No file selected"}</span>
        <span className="text-uppercase">{monacoLang}</span>
      </div>
      <Suspense
        fallback={
          <textarea
            aria-label="Fallback code editor"
            className="form-control bg-dark text-light border-0 df-mono"
            style={{ height, resize: "none" }}
            value={value}
            readOnly={readOnly}
            onChange={(e) => onChange(e.target.value)}
          />
        }
      >
        <MonacoEditor
          height={height}
          language={monacoLang}
          theme="vs-dark"
          value={value}
          onChange={(val) => onChange(val ?? "")}
          options={{
            readOnly,
            minimap: { enabled: false },
            fontSize: 13,
            scrollBeyondLastLine: false,
            automaticLayout: true,
          }}
        />
      </Suspense>
    </div>
  );
};

