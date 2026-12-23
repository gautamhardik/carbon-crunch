export type Corner = [number, number];
export interface Field<T> {
  value: T | null;
  raw_value: string | null;
  confidence: number;
  review_required: boolean;
}
export interface Mark {
  id: number;
  role: string;
  value: string;
  box: Corner[];
}
export interface Proof {
  text: string;
  agrees: boolean;
  marks: number[];
}
export interface Layout {
  width: number;
  height: number;
  quarter_turns: number;
  words: { text: string; box: Corner[]; confidence: number }[];
  marks: Mark[];
  proofs: Proof[];
}
export interface Receipt {
  receipt_id: string;
  source_sha256: string;
  status: string;
  store_name: Field<string>;
  date: Field<string>;
  currency: string | null;
  items: { name: string; price: number; confidence: number; review_required: boolean }[];
  total_amount: Field<number> & { evidence: string[] };
  review_required: boolean;
  review_reasons: string[];
  layout: Layout | null;
}

export class ReadError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

let key = "";
export const setKey = (value: string) => void (key = value);

export async function readReceipt(file: Blob, name: string): Promise<Receipt> {
  const body = new FormData();
  body.append("file", file, name);
  let response: Response;
  try {
    response = await fetch("/v1/receipts?layout=true", {
      method: "POST",
      body,
      headers: key ? { "X-API-Key": key } : {},
    });
  } catch {
    throw new ReadError("The reader could not be reached. Check that it is running, then try again.", 0);
  }
  if (response.ok) return (await response.json()) as Receipt;
  const detail = ((await response.json().catch(() => ({}))) as { detail?: unknown }).detail;
  const messages: Record<number, string> = {
    408: "The upload took too long. Try again on a better connection.",
    413: "That file is too large.",
    422: "That file is not a picture this can read. Use JPEG, PNG, WebP, BMP or TIFF.",
    503: "The reader is busy. Try again in a few seconds.",
  };
  const fallback = typeof detail === "string" ? detail : `error ${response.status}`;
  throw new ReadError(messages[response.status] ?? `Reading failed: ${fallback}.`, response.status);
}
