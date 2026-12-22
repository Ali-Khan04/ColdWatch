"use client";

import { useState } from "react";
import { describeImage, type ActiveImage } from "@/lib/activeImage";

type Props = {
  image: ActiveImage | null;
  onChange: (image: ActiveImage | null) => void;
};

export default function ImageSourceBar({ image, onChange }: Props) {
  const [error, setError] = useState("");

  async function choose(file?: File) {
    if (!file) return;
    try {
      onChange(await describeImage(file));
      setError("");
    } catch {
      setError("That file could not be read as an image.");
    }
  }

  return (
    <div className="estimator-notice" style={{ flexWrap: "wrap", gap: 12, alignItems: "center" }}>
      <p style={{ flex: "1 1 260px" }}>
        {image ? (
          <>
            <strong>{image.name}</strong> · {image.sizeKb.toFixed(1)} KB · {image.width} × {image.height}
            . Matched to the <strong>{image.sizeClass}</strong> measured sample by file size.
          </>
        ) : (
          "Manual mode. Choose an image to fill the size automatically (it is not uploaded)."
        )}
        {error && <span role="alert"> {error}</span>}
      </p>
      <label className="browse-button" style={{ cursor: "pointer" }}>
        {image ? "Change image" : "Choose image"}
        <input
          type="file"
          accept="image/jpeg,image/png"
          hidden
          onChange={(event) => {
            void choose(event.target.files?.[0]);
            event.target.value = "";
          }}
        />
      </label>
      {image && (
        <button type="button" className="browse-button" onClick={() => onChange(null)}>
          Use manual input
        </button>
      )}
    </div>
  );
}
