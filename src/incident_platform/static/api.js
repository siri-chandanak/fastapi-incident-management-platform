const API_BASE = "/api/v1";
const TOKEN_KEY = "incident_access_token";


// --------------------------------------------------
// Authentication and shared browser session
// localStorage is for the local demo. For production,
// prefer HttpOnly cookies with appropriate CSRF protection.
// --------------------------------------------------

export function saveToken(token) {
    localStorage.setItem(TOKEN_KEY, token);

    // Remove the previous tab-specific token.
    sessionStorage.removeItem(TOKEN_KEY);
}


export function getToken() {
    return localStorage.getItem(TOKEN_KEY);
}


export function logout() {
    localStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(TOKEN_KEY);

    window.location.replace("/login");
}


// --------------------------------------------------
// Synchronize authentication across browser tabs
// --------------------------------------------------

window.addEventListener("storage", (event) => {
    if (
        event.storageArea !== localStorage
        || (event.key !== TOKEN_KEY && event.key !== null)
    ) {
        return;
    }

    if (!getToken()) {
        sessionStorage.removeItem(TOKEN_KEY);

        window.location.replace("/login");
    } else {
        window.location.reload();
    }
});


// --------------------------------------------------
// API request client
// --------------------------------------------------

export async function api(path, options = {}) {
    const {
        method = "GET",
        json,
        body,
        auth = true,
        binary = false,
    } = options;

    const headers = new Headers();

    const requestToken = auth ? getToken() : null;

    if (auth) {
        if (!requestToken) {
            logout();

            throw new Error("Authentication required");
        }

        headers.set(
            "Authorization",
            `Bearer ${requestToken}`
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


    // --------------------------------------------------
    // Expired or invalid authentication
    // --------------------------------------------------

    if (response.status === 401 && auth) {
        const currentToken = getToken();

        // Prevent an outdated request from removing
        // a newer authentication session.
        if (currentToken && currentToken !== requestToken) {
            window.location.reload();

            throw new Error("Session changed");
        }

        logout();

        throw new Error("Session expired");
    }


    // --------------------------------------------------
    // API error handling
    // --------------------------------------------------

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


    // --------------------------------------------------
    // JSON and binary response handling
    // --------------------------------------------------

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


// --------------------------------------------------
// Shared success and error messages
// --------------------------------------------------

export function showMessage(message, isError = false) {
    const element = document.getElementById("message");

    if (element) {
        element.textContent = message;

        element.className = isError
            ? "error"
            : "success";
    }
}


// --------------------------------------------------
// Current authenticated user
// --------------------------------------------------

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


    // --------------------------------------------------
    // Administrator-only User Management navigation
    // --------------------------------------------------

    const navigation = document.querySelector(
        ".navigation"
    );

    const existingLink = document.getElementById(
        "admin-users-link"
    );

    if (
        user.role === "ADMINISTRATOR"
        && user.is_active
        && navigation
    ) {
        if (!existingLink) {
            const link = document.createElement("a");

            link.id = "admin-users-link";

            link.href = "/admin/users";

            link.textContent = "Users";

            if (
                window.location.pathname === "/admin/users"
            ) {
                link.setAttribute(
                    "aria-current",
                    "page"
                );
            }

            navigation.insertBefore(
                link,
                element?.parentElement === navigation
                    ? element
                    : null,
            );
        }
    } else {
        existingLink?.remove();
    }


    // --------------------------------------------------
    // Logout button
    // --------------------------------------------------

    document.getElementById("logout")
        ?.addEventListener("click", logout);

    return user;
}