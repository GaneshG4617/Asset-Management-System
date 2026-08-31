import { useId, useState, type DragEvent } from 'react';
import { fileFormatLabel, formatFileSize, isPdfAttachment } from '../format';
import { IconDownload, IconEye, IconImageFile, IconPdf, IconTrash, IconUpload } from './icons';

export type AttachmentCardItem = {
  key: string;
  name: string;
  size: number;
  contentType?: string | null;
  pending?: boolean;
  removing?: boolean;
  onView: () => void | Promise<void>;
  onDownload: () => void | Promise<void>;
  onRemove?: () => void | Promise<void>;
};

type PreviewState = {
  name: string;
  url: string;
  contentType: string;
};

const ACCEPT = '.pdf,.jpg,.jpeg,.png,.webp,application/pdf,image/jpeg,image/png,image/webp';

function FileTypeIcon({ name, contentType }: { name: string; contentType?: string | null }) {
  return isPdfAttachment(name, contentType) ? <IconPdf /> : <IconImageFile />;
}

export function AttachmentCard({ item }: { item: AttachmentCardItem }) {
  const format = fileFormatLabel(item.name, item.contentType);
  return (
    <li className="attachment-card">
      <div className="attachment-card-main">
        <div className={`attachment-type-icon ${isPdfAttachment(item.name, item.contentType) ? 'is-pdf' : 'is-image'}`}>
          <FileTypeIcon name={item.name} contentType={item.contentType} />
        </div>
        <div className="file-meta">
          <span className="file-name" title={item.name}>
            {item.name}
          </span>
          <span className="attachment-meta">
            <span className="attachment-format">{format}</span>
            <span className="attachment-dot" aria-hidden="true">
              ·
            </span>
            <span>{formatFileSize(item.size)}</span>
            {item.pending ? <span className="attachment-pending">Ready to save</span> : null}
          </span>
        </div>
      </div>
      <div className="file-actions">
        <button type="button" className="btn compact" onClick={() => void item.onView()}>
          <IconEye />
          View
        </button>
        <button type="button" className="btn compact" onClick={() => void item.onDownload()}>
          <IconDownload />
          Download
        </button>
        {item.onRemove ? (
          <button
            type="button"
            className="btn danger compact"
            disabled={item.removing}
            onClick={() => void item.onRemove?.()}
          >
            <IconTrash />
            {item.removing ? 'Removing…' : 'Remove'}
          </button>
        ) : null}
      </div>
    </li>
  );
}

type DropzoneProps = {
  title: string;
  description: string;
  items: AttachmentCardItem[];
  onAdd?: (files: FileList) => void;
  emptyText?: string;
};

export default function AttachmentDropzone({ title, description, items, onAdd, emptyText }: DropzoneProps) {
  const inputId = useId();
  const [dragOver, setDragOver] = useState(false);

  function onDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragOver(false);
    if (event.dataTransfer.files.length) onAdd?.(event.dataTransfer.files);
  }

  return (
    <div className="attachment-picker">
      <div className="attachment-picker-head">
        <span className="field-label">{title}</span>
        <span className="muted">{description}</span>
      </div>
      {onAdd ? (
        <label
          className={`attachment-dropzone${dragOver ? ' is-over' : ''}`}
          htmlFor={inputId}
          onDragOver={(event) => {
            event.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={onDrop}
        >
          <span className="attachment-dropzone-icon">
            <IconUpload />
          </span>
          <span>
            <strong>Click to upload</strong> or drop files here
          </span>
          <span className="muted">PDF, JPG, PNG, or WEBP · up to 10 MB</span>
          <input
            id={inputId}
            type="file"
            accept={ACCEPT}
            multiple
            onChange={(event) => {
              if (event.target.files?.length) onAdd(event.target.files);
              event.target.value = '';
            }}
          />
        </label>
      ) : null}
      {items.length === 0 ? (
        <p className="muted attachment-empty">{emptyText || 'No files yet.'}</p>
      ) : (
        <ul className="file-list">
          {items.map((item) => (
            <AttachmentCard key={item.key} item={item} />
          ))}
        </ul>
      )}
    </div>
  );
}

export function AttachmentPreview({
  preview,
  onClose,
  onDownload,
}: {
  preview: PreviewState | null;
  onClose: () => void;
  onDownload: () => void;
}) {
  if (!preview) return null;
  const isPdf = preview.contentType.includes('pdf') || isPdfAttachment(preview.name, preview.contentType);
  return (
    <div className="modal-backdrop attachment-preview-backdrop" onClick={onClose}>
      <div className="modal attachment-preview-modal" onClick={(event) => event.stopPropagation()}>
        <div className="attachment-preview-head">
          <div>
            <h3>{preview.name}</h3>
            <p className="muted">{fileFormatLabel(preview.name, preview.contentType)}</p>
          </div>
          <div className="file-actions">
            <button type="button" className="btn compact" onClick={onDownload}>
              <IconDownload />
              Download
            </button>
            <button type="button" className="btn compact" onClick={onClose}>
              Close
            </button>
          </div>
        </div>
        {isPdf ? (
          <iframe className="attachment-preview-frame" title={preview.name} src={preview.url} />
        ) : (
          <img className="attachment-preview-image" src={preview.url} alt={preview.name} />
        )}
      </div>
    </div>
  );
}

export type { PreviewState };
