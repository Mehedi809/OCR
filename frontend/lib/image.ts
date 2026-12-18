const MAX_SIDE = 2200;
const SKIP_BELOW_BYTES = 1_500_000;

/**
 * Phone photos are often 5-12 MB. Shrink them in the browser before upload: it is much faster on a
 * mobile connection and the text stays perfectly readable. Falls back to the original file on any problem.
 */
export async function shrinkImage(file: File): Promise<Blob> {
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
    const longest = Math.max(bmp.width, bmp.height);
    if (longest <= MAX_SIDE && file.size <= SKIP_BELOW_BYTES) {
      bmp.close();
      return file;
    }
    const f = Math.min(1, MAX_SIDE / longest);
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bmp.width * f);
    canvas.height = Math.round(bmp.height * f);
    const ctx = canvas.getContext("2d");
    if (!ctx) return file;
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(bmp, 0, 0, canvas.width, canvas.height);
    bmp.close();
    const blob = await new Promise<Blob | null>((res) => canvas.toBlob(res, "image/jpeg", 0.9));
    return blob && blob.size < file.size ? blob : file;
  } catch {
    return file;
  }
}
