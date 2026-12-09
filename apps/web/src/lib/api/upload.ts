import { API_BASE_URL } from "@/lib/api/config";
import { ApiError, normalizeApiError } from "@/lib/api/errors";

interface UploadOptions {
  onProgress?: (percentage: number | null) => void;
}

function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    const rawSession = window.localStorage.getItem("akademx10.supabaseSession");
    return rawSession ? (JSON.parse(rawSession) as { accessToken?: string }).accessToken ?? null : null;
  } catch {
    window.localStorage.removeItem("akademx10.supabaseSession");
    return null;
  }
}

/** Uploads multipart data with the signed-in user's JWT and reports browser upload progress. */
export function apiUpload<T>(path: string, body: FormData, options: UploadOptions = {}): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", `${API_BASE_URL}${path}`);
    request.setRequestHeader("Accept", "application/json");
    const accessToken = getAccessToken();
    if (accessToken) request.setRequestHeader("Authorization", `Bearer ${accessToken}`);

    request.upload.addEventListener("progress", (event) => {
      options.onProgress?.(event.lengthComputable && event.total > 0
        ? Math.min(100, Math.round((event.loaded / event.total) * 100))
        : null);
    });

    request.addEventListener("load", () => {
      const contentType = request.getResponseHeader("content-type") ?? "";
      let payload: unknown = request.responseText;
      if (contentType.includes("application/json") && request.responseText) {
        try {
          payload = JSON.parse(request.responseText);
        } catch {
          payload = request.responseText;
        }
      }
      if (request.status < 200 || request.status >= 300) {
        reject(new ApiError(`API request failed: POST ${path}`, request.status, payload));
        return;
      }
      options.onProgress?.(100);
      resolve(payload as T);
    });
    request.addEventListener("error", () => reject(normalizeApiError(new Error("Archive upload failed because the connection was interrupted."))));
    request.addEventListener("abort", () => reject(normalizeApiError(new Error("Archive upload was cancelled."))));
    request.send(body);
  });
}
