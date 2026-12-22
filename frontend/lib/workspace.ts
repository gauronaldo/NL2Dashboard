export class WorkspaceError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

export async function workspaceRequest<T>(path: string, method = "GET", body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`/backend/api/v1/workspace${path}`, {
    method,
    credentials: "same-origin",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    signal,
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const fallback = "Không thể hoàn thành yêu cầu. Hãy thử lại.";
    const detailMsg =
      typeof data?.detail === "string"
        ? data.detail
        : Array.isArray(data?.detail)
          ? data.detail.map((item: { msg?: string }) => item?.msg).filter(Boolean).join("; ")
          : data?.detail?.message;
    throw new WorkspaceError(response.status, detailMsg || fallback);
  }
  return response.json();
}
