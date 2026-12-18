// Reads a CV from a PDF, a scan or a photo, in the visitor's browser. The file
// is never uploaded. Follows app/cv_reader.py, which explains each step.
//
// pdf.js reads PDFs that contain text. Scans and photos are cleaned up on a
// canvas and read with tesseract.js, the Tesseract OCR engine of the main
// project compiled for browsers. Both libraries are loaded at the first use.

const PDFJS = "https://cdn.jsdelivr.net/npm/pdfjs-dist@6.5.438/build/pdf.min.mjs";
const PDF_WORKER = "https://cdn.jsdelivr.net/npm/pdfjs-dist@6.5.438/build/pdf.worker.min.mjs";
const TESSERACT = "https://cdn.jsdelivr.net/npm/tesseract.js@7.0.0/dist/tesseract.esm.min.js";

export const MAX_BYTES = 10 * 1024 * 1024;
const MAX_PAGES = 5;
const MIN_TEXT_CHARS = 100;  // less text in a PDF: probably a scan
const PDF_SCALE = 300 / 72;  // render scanned pages at 300 dpi
const MIN_WIDTH = 1600;      // smaller images are enlarged first
const CONTRAST_CUTOFF = 0.01; // ignore the darkest and brightest 1% when stretching

// The message is a key of the page's TEXT table, so it can be shown in both languages.
export class CVReadError extends Error {}

// Grey, enlarged and with stretched contrast, like prepare() in app/cv_reader.py.
// Browsers already turn phone photos upright when they decode them.
export function prepare(source, width, height) {
  const scale = Math.max(1, MIN_WIDTH / width);
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  const context = canvas.getContext("2d", { willReadFrequently: true });
  context.imageSmoothingQuality = "high";
  context.drawImage(source, 0, 0, canvas.width, canvas.height);

  const image = context.getImageData(0, 0, canvas.width, canvas.height);
  const pixels = image.data;  // red, green, blue, alpha for each pixel
  const grey = new Uint8ClampedArray(pixels.length / 4);
  const histogram = new Array(256).fill(0);
  for (let i = 0; i < grey.length; i++) {
    // The same weights as Pillow's grayscale conversion.
    grey[i] = (pixels[i * 4] * 299 + pixels[i * 4 + 1] * 587 + pixels[i * 4 + 2] * 114) / 1000;
    histogram[grey[i]]++;
  }
  // The darkest and brightest levels after cutting off 1% at each end.
  const cut = grey.length * CONTRAST_CUTOFF;
  let low = 0, high = 255, count = 0;
  while (low < 255 && (count += histogram[low]) <= cut) low++;
  count = 0;
  while (high > 0 && (count += histogram[high]) <= cut) high--;
  const stretch = high > low ? 255 / (high - low) : 1;
  for (let i = 0; i < grey.length; i++) {
    const value = high > low ? (grey[i] - low) * stretch : grey[i];
    pixels[i * 4] = pixels[i * 4 + 1] = pixels[i * 4 + 2] = value;
  }
  context.putImageData(image, 0, 0);
  return canvas;
}

// Recognises the text of each canvas. onProgress gets "download" or "ocr" and
// the share done so far, from 0 to 1.
async function recognise(canvases, onProgress) {
  // The ESM build exports everything as one default object.
  const { createWorker } = (await import(TESSERACT)).default;
  let page = 0;
  const worker = await createWorker(["deu", "eng"], 1, {
    logger: ({ status, progress }) => {
      if (status.startsWith("loading")) onProgress("download", progress);
      if (status === "recognizing text") onProgress("ocr", (page + progress) / canvases.length);
    },
  });
  try {
    const texts = [];
    for (; page < canvases.length; page++) {
      texts.push((await worker.recognize(canvases[page])).data.text);
    }
    return texts.join("\n");
  } finally {
    await worker.terminate();
  }
}

async function readPdf(bytes, onProgress) {
  const pdfjs = await import(PDFJS);
  pdfjs.GlobalWorkerOptions.workerSrc = PDF_WORKER;
  const loading = pdfjs.getDocument({ data: bytes });
  let pdf;
  try {
    pdf = await loading.promise;
  } catch (error) {
    throw new CVReadError(error.name === "PasswordException" ? "pdfPassword" : "unreadable");
  }
  try {
    if (pdf.numPages > MAX_PAGES) throw new CVReadError("tooManyPages");
    const pages = [];
    for (let number = 1; number <= pdf.numPages; number++) pages.push(await pdf.getPage(number));

    let text = "";
    for (const page of pages) {
      for (const item of (await page.getTextContent()).items) {
        text += (item.str ?? "") + (item.hasEOL ? "\n" : "");
      }
      text += "\n";
    }
    if (text.trim().length >= MIN_TEXT_CHARS) return text;

    // A scan: render each page and read it with OCR.
    const canvases = [];
    for (const page of pages) {
      const viewport = page.getViewport({ scale: PDF_SCALE });
      const canvas = document.createElement("canvas");
      canvas.width = Math.floor(viewport.width);
      canvas.height = Math.floor(viewport.height);
      await page.render({ canvas, canvasContext: canvas.getContext("2d"), viewport }).promise;
      canvases.push(prepare(canvas, canvas.width, canvas.height));
    }
    return await recognise(canvases, onProgress);
  } finally {
    await loading.destroy();
  }
}

async function readImage(file, onProgress) {
  let bitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    throw new CVReadError("unreadable");
  }
  const canvas = prepare(bitmap, bitmap.width, bitmap.height);
  bitmap.close();
  return recognise([canvas], onProgress);
}

// Removes extra spaces and empty lines, like clean() in app/cv_reader.py.
export function clean(text) {
  const lines = text.split(/\r?\n/).map((line) => line.replace(/[ \t]+/g, " ").trim());
  return lines.join("\n").replace(/\n{3,}/g, "\n\n").trim();
}

// Returns the text of a CV file, or throws a CVReadError.
export async function readCv(file, onProgress = () => {}) {
  if (file.size > MAX_BYTES) throw new CVReadError("tooLarge");
  const bytes = new Uint8Array(await file.arrayBuffer());
  // The first bytes tell the file type, whatever the file name says.
  const isPdf = new TextDecoder().decode(bytes.subarray(0, 4)) === "%PDF";
  const text = clean(isPdf ? await readPdf(bytes, onProgress) : await readImage(file, onProgress));
  if (!text) throw new CVReadError("noText");
  return text;
}
