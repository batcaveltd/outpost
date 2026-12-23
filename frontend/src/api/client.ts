/** The one place that calls `fetch`. Every call goes to the page's own origin (`/api/...`). */

export class ApiError extends Error {
  readonly status: number;
  /** Field messages from a 422, or the `detail` string of any other error. */
  readonly messages: string[];

  constructor(status: number, messages: string[]) {
    super(messages.length > 0 ? messages.join(" ") : `HTTP ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.messages = messages;
  }
}

export function messageOf(cause: unknown): string {
  return cause instanceof Error ? cause.message : String(cause);
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function errorMessages(body: unknown): string[] {
  if (!isRecord(body)) return [];
  const detail = body.detail;
  if (typeof detail === "string") return [detail];
  if (!Array.isArray(detail)) return [];
  return detail.flatMap((item: unknown) => {
    if (!isRecord(item) || typeof item.msg !== "string") return [];
    const loc = Array.isArray(item.loc) ? item.loc.filter((part) => part !== "body") : [];
    const field = loc.length > 0 ? `${loc.join(".")}: ` : "";
    return [`${field}${item.msg}`];
  });
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (text === "") return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return null;
  }
}

export async function request(method: string, path: string, body?: unknown): Promise<unknown> {
  const response = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await readJson(response);
  if (!response.ok) throw new ApiError(response.status, errorMessages(data));
  return data;
}
