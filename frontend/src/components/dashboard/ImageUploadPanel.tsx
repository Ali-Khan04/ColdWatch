"use client";

import Image from "next/image";

import {
  useEffect,
  useRef,
  useState,
  type DragEvent,
  type ChangeEvent,
} from "react";

import {
  CheckCircle2,
  CircleAlert,
  FileImage,
  LoaderCircle,
  UploadCloud,
  X,
  ChevronRight,
} from "lucide-react";

export type UploadNotice = {
  type: "success" | "error";
  text: string;
} | null;

type Props = {
  selectedFile: File | null;
  onFileSelected: (file: File | null) => void;
  onInvalidFile: (message: string) => void;
  onSubmit: () => void;
  isUploading: boolean;
  notice: UploadNotice;
};

export default function ImageUploadPanel({
  selectedFile,
  onFileSelected,
  onInvalidFile,
  onSubmit,
  isUploading,
  notice,
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);

  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);

  useEffect(() => {
    if (!selectedFile) {
      setPreviewUrl(null);
      return;
    }

    const url = URL.createObjectURL(selectedFile);
    setPreviewUrl(url);

    return () => URL.revokeObjectURL(url);
  }, [selectedFile]);

  function handleFile(file?: File) {
    if (!file) return;

    const supportedTypes = ["image/jpeg", "image/png"];
    const MAX_FILE_SIZE = 3.5 * 1024 * 1024;

    if (!supportedTypes.includes(file.type)) {
      onInvalidFile("Only JPEG and PNG images are supported.");
      return;
    }

    if (file.size === 0) {
      onInvalidFile("The selected image is empty.");
      return;
    }

    if (file.size > MAX_FILE_SIZE) {
      onInvalidFile(
        `Image is too large (${(file.size / (1024 * 1024)).toFixed(2)} MB). Maximum allowed size is 3.5 MB.`,
      );
      return;
    }

    onFileSelected(file);
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    handleFile(event.target.files?.[0]);

    // Allows choosing the same file again.
    event.target.value = "";
  }

  function handleDragOver(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragActive(true);
  }

  function handleDragLeave(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragActive(false);
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragActive(false);

    handleFile(event.dataTransfer.files?.[0]);
  }

  return (
    <section className="panel upload-panel">
      <div className="panel-heading">
        <div>
          <h2>New processing run</h2>
          <p>Select an image to send through the ColdWatch workflow.</p>
        </div>

        <span className="format-note">JPEG / PNG</span>
      </div>

      <div
        className={`drop-zone ${
          dragActive ? "drag-active" : ""
        } ${selectedFile ? "has-file" : ""}`}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        {selectedFile ? (
          <div className="selected-file">
            {previewUrl && (
              <div className="preview-container">
                <Image
                  src={previewUrl}
                  alt="Selected image"
                  width={84}
                  height={84}
                  unoptimized
                />
              </div>
            )}

            <div className="selected-file-details">
              <strong>{selectedFile.name}</strong>

              <span>{(selectedFile.size / 1024).toFixed(1)} KB</span>

              <span className="file-ready">
                <CheckCircle2 size={15} />
                Ready for processing
              </span>
            </div>

            <button
              type="button"
              className="remove-file"
              onClick={() => onFileSelected(null)}
              aria-label="Remove selected file"
            >
              <X size={18} />
            </button>
          </div>
        ) : (
          <div className="empty-drop-zone">
            <UploadCloud size={36} strokeWidth={1.5} />

            <h3>Drop an image here</h3>

            <p>Choose a JPEG or PNG image. Maximum file size: 3.5 MB.</p>

            <button
              type="button"
              className="browse-button"
              onClick={() => inputRef.current?.click()}
            >
              Browse files
            </button>
          </div>
        )}

        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png"
          hidden
          onChange={handleFileChange}
        />
      </div>

      {notice && (
        <div className={`notice notice-${notice.type}`} role="status">
          {notice.type === "success" ? (
            <CheckCircle2 size={17} />
          ) : (
            <CircleAlert size={17} />
          )}

          <span>{notice.text}</span>
        </div>
      )}

      <div className="upload-footer">
        <div className="upload-information">
          <FileImage size={17} />
          <span>Uploaded directly to Amazon S3.</span>
        </div>

        <button
          type="button"
          className="primary-button"
          disabled={!selectedFile || isUploading}
          onClick={onSubmit}
        >
          {isUploading ? (
            <>
              <LoaderCircle size={17} className="spin" />
              Uploading...
            </>
          ) : (
            <>
              Start processing
              <ChevronRight size={17} />
            </>
          )}
        </button>
      </div>
    </section>
  );
}
