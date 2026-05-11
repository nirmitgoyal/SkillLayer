import type { RequiredFolderFile, ReviewDetail } from "@skilllayer/contracts";

type ArtifactEditorProps = {
  detail: ReviewDetail;
  selectedFile: RequiredFolderFile;
  content: string;
  onContentChange: (content: string) => void;
};

export function ArtifactEditor({ detail, selectedFile, content, onContentChange }: ArtifactEditorProps) {
  const editableFiles = new Set<string>(detail.editableFiles);
  const isEditable = detail.allowedActions.includes("save_draft") && editableFiles.has(selectedFile);
  const readOnlyReason = detail.readOnlyFiles.find((entry) => entry.file === selectedFile)?.reason;

  return (
    <section className="artifact-editor" aria-labelledby="artifact-editor-heading">
      <div className="section-heading">
        <h2 id="artifact-editor-heading">{selectedFile}</h2>
        <span className="muted-text">{isEditable ? "Editable draft file" : (readOnlyReason ?? "Read-only in this state")}</span>
      </div>
      {isEditable ? (
        <label className="field-label">
          File content
          <textarea className="artifact-editor__textarea" value={content} onChange={(event) => onContentChange(event.target.value)} />
        </label>
      ) : (
        <pre className="artifact-editor__readonly" tabIndex={0}>
          {content}
        </pre>
      )}
    </section>
  );
}
