"use client";

import { useEffect, useState } from "react";

export type SizeClass = "small" | "medium" | "large";

export type ActiveImage = {
  name: string;
  sizeKb: number;
  width: number;
  height: number;
  sizeClass: SizeClass;
  jobId?: string;
};

const ACTIVE = "coldwatch:active-image";
const HISTORY = "coldwatch:image-history";

// Same reference sizes and log-distance rule as the backend.
const REFERENCE_KB: Record<SizeClass, number> = {
  small: 57.56,
  medium: 240.68,
  large: 1170.12,
};

export async function describeImage(file: File, jobId?: string): Promise<ActiveImage> {
  const bitmap = await createImageBitmap(file);
  const { width, height } = bitmap;
  bitmap.close();
  const sizeKb = Math.max(file.size / 1024, 0.01);
  const distance = (name: SizeClass) => Math.abs(Math.log(sizeKb / REFERENCE_KB[name]));
  const sizeClass = (Object.keys(REFERENCE_KB) as SizeClass[]).reduce((best, name) =>
    distance(name) < distance(best) ? name : best,
  );
  return { name: file.name, sizeKb, width, height, sizeClass, jobId };
}

function read<T>(key: string): T | null {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null") as T | null;
  } catch {
    return null;
  }
}

function write(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Storage is optional; manual mode still works without it.
  }
}

export function saveActiveImage(image: ActiveImage | null) {
  write(ACTIVE, image);
  if (image?.jobId) {
    const others = (read<ActiveImage[]>(HISTORY) ?? []).filter((i) => i.jobId !== image.jobId);
    write(HISTORY, [image, ...others].slice(0, 50));
  }
}

export function findJobImage(jobId: string): ActiveImage | null {
  return (read<ActiveImage[]>(HISTORY) ?? []).find((i) => i.jobId === jobId) ?? null;
}

export function useActiveImage() {
  const [image, setImage] = useState<ActiveImage | null>(null);
  useEffect(() => setImage(read<ActiveImage>(ACTIVE)), []);
  return [
    image,
    (next: ActiveImage | null) => {
      saveActiveImage(next);
      setImage(next);
    },
  ] as const;
}
