let accessToken = "";
let refreshToken = sessionStorage.getItem("mindpulse.refresh") || "";
let refreshRequest;
let sessionVersion = 0;

function remember(tokens) {
  accessToken = tokens.access_token;
  refreshToken = tokens.refresh_token;
  sessionStorage.setItem("mindpulse.refresh", refreshToken);
}

export function signOut() {
  sessionVersion += 1;
  accessToken = "";
  refreshToken = "";
  sessionStorage.removeItem("mindpulse.refresh");
}

export function hasSession() {
  return Boolean(refreshToken);
}

async function send(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      method: options.method || "GET",
      headers: {
        ...(options.body && { "Content-Type": "application/json" }),
        ...(options.token && { Authorization: `Bearer ${options.token}` }),
      },
      body: options.body && JSON.stringify(options.body),
      cache: "no-store",
      signal: AbortSignal.timeout(35000),
    });
  } catch {
    throw new Error("MindPulse could not reach the server. Check your connection and try again.");
  }
  const parsed = await response.json().catch(() => null);
  if (response.ok) return parsed;
  const detail = parsed?.detail;
  const error = new Error(
    typeof detail === "string" ? detail
      : Array.isArray(detail) ? detail.map(item => item.msg.replace(/^Value error, /, "")).join(". ")
      : "MindPulse could not complete this request."
  );
  error.status = response.status;
  throw error;
}

async function refresh() {
  if (!refreshToken) return false;
  if (!refreshRequest) {
    const version = sessionVersion;
    refreshRequest = send("/auth/refresh", {
      method: "POST",
      body: { refresh_token: refreshToken },
    }).then(tokens => {
      if (version !== sessionVersion) return false;
      remember(tokens);
      return true;
    }).catch(error => {
      if (error.status === 401 && version === sessionVersion) signOut();
      throw error;
    }).finally(() => { refreshRequest = undefined; });
  }
  return refreshRequest;
}

export async function login(email, password) {
  const tokens = await send("/auth/login", { method: "POST", body: { email, password } });
  sessionVersion += 1;
  remember(tokens);
  return request("/auth/me");
}

export async function request(path, options = {}) {
  if (options.public) return send(path, options);
  const version = sessionVersion;
  if (!accessToken && !await refresh()) throw new Error("Please sign in again.");
  const usedToken = accessToken;
  try {
    return await send(path, { ...options, token: usedToken });
  } catch (error) {
    if (error.status !== 401 || version !== sessionVersion) throw error;
    if (usedToken === accessToken && !await refresh()) throw error;
    if (version !== sessionVersion) throw error;
    return send(path, { ...options, token: accessToken });
  }
}
