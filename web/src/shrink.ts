/** Hosts often refuse uploads above 4.5 MB, and phone photos can be larger. */
const LIMIT = 4_000_000;

/** Returns the picture as it is if it is small enough, otherwise an upright, smaller JPEG of it. */
export async function shrink(blob: Blob): Promise<Blob> {
  if (blob.size <= LIMIT) return blob;
  let picture: ImageBitmap;
  try {
    picture = await createImageBitmap(blob, { imageOrientation: "from-image" });
  } catch {
    return blob; // the browser cannot open it, but the reader may
  }
  const canvas = document.createElement("canvas");
  let scale = Math.min(1, Math.sqrt(12_000_000 / (picture.width * picture.height)));
  for (let attempt = 0; attempt < 6; attempt++, scale *= 0.75) {
    canvas.width = Math.max(1, Math.round(picture.width * scale));
    canvas.height = Math.max(1, Math.round(picture.height * scale));
    const pen = canvas.getContext("2d");
    if (!pen) break;
    pen.fillStyle = "#fff"; // JPEG has no transparency
    pen.fillRect(0, 0, canvas.width, canvas.height);
    pen.drawImage(picture, 0, 0, canvas.width, canvas.height);
    const small = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.9));
    if (small && small.size <= LIMIT) {
      picture.close();
      return small;
    }
  }
  picture.close();
  return blob;
}
