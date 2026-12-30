const API_BASE = "/api/v1";
const TOKEN_KEY = "incident_access_token";

export function saveToken(token) {
    sessionStorage.setItem(TOKEN_KEY, token);
}

export function getToken() {
    return sessionStorage.getItem(TOKEN_KEY);
}

export function logout() {
    sessionStorage.removeItem(TOKEN_KEY);
    window.location.replace("/login");
}

export async function api(path, options = {}) {
    const {
        method = "GET",
        json,
        body,
        auth = true,
        binary = false,
    } = options;

    const headers = new Headers();

    if (auth) {
        const token = getToken();

        if (!token) {
            logout();
            throw new Error("Authentication required");
        }

        headers.set(
            "Authorization",
            `Bearer ${token}`
        );
    }

    let requestBody = body;

    if (json !== undefined) {
        headers.set(
            "Content-Type",
            "application/json"
        );

        requestBody = JSON.stringify(json);
    }

    const response = await fetch(
        `${API_BASE}${path}`,
        {
            method,
            headers,
            body: requestBody,
            cache: "no-store",
            credentials: "same-origin",
        }
    );

    if (response.status === 401 && auth) {
        logout();
        throw new Error("Session expired");
    }

    if (!response.ok) {
        const payload = await response.json()
            .catch(() => null);

        let message = (
            payload?.error?.message
            || `Request failed (${response.status})`
        );

        const retryAfter = response.headers.get(
            "Retry-After"
        );

        if (response.status === 429 && retryAfter) {
            message += ` Retry after ${retryAfter} seconds.`;
        }

        const error = new Error(message);
        error.status = response.status;
        throw error;
    }

    let data = null;

    if (response.status !== 204) {
        data = binary
            ? await response.blob()
            : await response.json();
    }

    return {
        data,
        headers: response.headers,
    };
}

export function showMessage(message, isError = false) {
    const element = document.getElementById("message");

    if (element) {
        element.textContent = message;

        element.className = isError
            ? "error"
            : "success";
    }
}

export async function loadCurrentUser() {
    const { data: user } = await api("/users/me");

    const element = document.getElementById(
        "current-user"
    );

    if (element) {
        element.textContent = (
            `${user.name} · ${user.role}`
        );
    }

    document.getElementById("logout")
        ?.addEventListener("click", logout);

    return user;
}