/** 后端返回的错误，message 可以直接展示给用户。 */
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

function detailToMessage(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI 的请求体校验错误
    return detail
      .map((d) => String(d?.msg ?? "").replace(/^Value error, /, ""))
      .filter(Boolean)
      .join("；");
  }
  return `请求失败（${status}）`;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError("连不上后端服务，确认它已经启动。", 0);
  }
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(detailToMessage(body?.detail, res.status), res.status);
  return body as T;
}
