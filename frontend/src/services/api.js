const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

// A first request can be slow: the free server may need to wake up and
// Gemini is called twice. Give up after three minutes instead of waiting forever.
const REQUEST_TIMEOUT_MS = 180000;

function describeHttpError(status, data) {
  const detail = data && data.detail;

  if (typeof detail === "string" && detail) {
    return detail;
  }

  if (status === 502 || status === 503 || status === 504) {
    return "The server is not ready yet (it may be waking up). Please try again in a minute.";
  }

  if (status >= 500) {
    return "The server had a problem while running the analysis. Please try again.";
  }

  return `The request failed (error ${status}).`;
}

export async function runPipeline() {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  let response;
  let data = null;

  try {
    response = await fetch(
      `${API_BASE_URL}/api/run-pipeline`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        signal: controller.signal,
      }
    );

    // The server normally answers with JSON, but a crash or a proxy can
    // send plain text or HTML, so reading it must not be allowed to fail.
    try {
      data = await response.json();
    } catch {
      data = null;
    }
  } catch (error) {
    if (error.name === "AbortError") {
      throw new Error(
        "The analysis took too long. The server may be starting up; please try again in a minute."
      );
    }

    throw new Error(
      "Cannot reach the server. Check your internet connection and try again."
    );
  } finally {
    clearTimeout(timer);
  }

  if (!response.ok) {
    throw new Error(describeHttpError(response.status, data));
  }

  if (!data) {
    throw new Error(
      "The server sent an answer that could not be read. Please try again."
    );
  }

  return data;
}

// The server reports the PDF as a file path; the download address
// only needs the file name at the end of it.
export function reportDownloadUrl(pdfPath) {
  if (!pdfPath) {
    return null;
  }

  const fileName = String(pdfPath).split(/[\\/]/).pop();

  return `${API_BASE_URL}/download/${encodeURIComponent(fileName)}`;
}
