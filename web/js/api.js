// The only file that talks to the server.

async function send(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const reply = await response.json();
  // 422 means the filters need fixing. That is a normal reply the page explains.
  if (!response.ok && response.status !== 422) {
    throw new Error(reply.detail || "The server could not answer.");
  }
  return reply;
}

export const getOptions = () => send("/api/options");
export const getReport = () => send("/api/report");
export const countPatients = (filters) => send("/api/count", filters);
export const suggestFilters = (question) => send("/api/ask", { question });
