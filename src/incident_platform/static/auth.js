import {
    api,
    saveToken,
    showMessage,
} from "./api.js";

const form = document.getElementById("auth-form");

const endpoints = {
    register: "/auth/register",
    login: "/auth/login",
    forgot: "/auth/password-reset",
    reset: "/auth/password-reset/confirm",
};

form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const mode = form.dataset.mode;

    const payload = Object.fromEntries(
        new FormData(form)
    );

    const button = form.querySelector(
        'button[type="submit"]'
    );

    button.disabled = true;
    showMessage("");

    try {
        if (
            mode === "reset"
            && payload.new_password
                !== payload.confirm_password
        ) {
            throw new Error("Passwords do not match");
        }

        const { data } = await api(
            endpoints[mode],
            {
                method: "POST",
                json: payload,
                auth: false,
            }
        );

        if (mode === "login") {
            saveToken(data.access_token);
            window.location.replace("/dashboard");
            return;
        }

        if (mode === "register") {
            window.location.replace("/login");
            return;
        }

        showMessage(data.message);
        form.reset();

    } catch (error) {
        showMessage(error.message, true);

    } finally {
        button.disabled = false;
    }
});