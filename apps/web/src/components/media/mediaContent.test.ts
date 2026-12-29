import { expect, it, vi } from "vite-plus/test";

import { readMediaPng, validateVideoSource } from "./mediaContent";

const PNG_BYTES = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];

it("copies a data URL image without fetching it", async () => {
  // The desktop renderer's connect-src rejects data: URLs the way fetch rejects a CORS failure.
  using fetch = vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
  const src = `data:image/png;base64,${btoa(String.fromCharCode(...PNG_BYTES))}`;

  const png = await readMediaPng(src);

  expect(fetch).not.toHaveBeenCalled();
  expect(png.type).toBe("image/png");
  expect([...new Uint8Array(await png.arrayBuffer())]).toEqual(PNG_BYTES);
});

it("reads media the renderer cannot fetch through the desktop main process", async () => {
  using fetch = vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
  const readMedia = vi.fn().mockResolvedValue({
    status: 200,
    mimeType: "image/png",
    data: new Uint8Array(PNG_BYTES),
  });
  vi.stubGlobal("window", { desktopBridge: { readMedia } });
  try {
    const png = await readMediaPng("https://example.com/image.png");

    expect(fetch).toHaveBeenCalledOnce();
    expect(readMedia).toHaveBeenCalledWith("https://example.com/image.png");
    expect([...new Uint8Array(await png.arrayBuffer())]).toEqual(PNG_BYTES);
  } finally {
    vi.unstubAllGlobals();
  }
});

it("accepts only valid video sources without changing renderer-local asset paths", () => {
  expect(validateVideoSource("/asset/video.mp4")).toBe("/asset/video.mp4");
  expect(validateVideoSource("//example.com/file.mp4")).toBe("https://example.com/file.mp4");
  expect(validateVideoSource("blob:https://example.com/video")).toBe(
    "blob:https://example.com/video",
  );
  expect(validateVideoSource("data:video/mp4;base64,AA==")).not.toBeNull();
  expect(validateVideoSource("data:text/html,not-video")).toBeNull();
  expect(validateVideoSource("file:///home/user/file.mp4")).toBeNull();
});
