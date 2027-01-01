import { api, getToken, loadCurrentUser } from "./api.js";

const ROLES = ["ADMINISTRATOR", "ENGINEER", "REPORTER"];
const LIMIT = 20;
const byId = id => document.getElementById(id);

const rows = byId("ua-rows");
const content = byId("ua-content");
const loading = byId("ua-loading");
const search = byId("ua-search");
const roleFilter = byId("ua-role-filter");
const refresh = byId("ua-refresh");
const previous = byId("ua-previous");
const next = byId("ua-next");

let currentUser = null;
let users = [];
let offset = 0;
let nextOffset = null;
let previousOffsets = [];
let busy = false;

function showMessage(id, text) {
    const element = byId(id);
    element.textContent = text;
    element.hidden = !text;
}

function clearMessages() {
    showMessage("ua-error", "");
    showMessage("ua-success", "");
}

function roleLabel(role) {
    return {
        ADMINISTRATOR: "Administrator",
        ENGINEER: "Engineer",
        REPORTER: "Reporter",
    }[role] ?? String(role);
}

function cell() {
    return document.createElement("td");
}

function textElement(tag, value, className = "") {
    const element = document.createElement(tag);
    element.textContent = String(value ?? "");
    if (className) element.className = className;
    return element;
}

function button(label, className) {
    const element = textElement("button", label, "ua-button " + className);
    element.type = "button";
    return element;
}

function updateNavigation() {
    refresh.disabled = busy || !currentUser;
    previous.disabled = busy || previousOffsets.length === 0;
    next.disabled = busy || nextOffset === null;
    search.disabled = busy;
    roleFilter.disabled = busy;
}

function renderStats() {
    byId("ua-total").textContent = users.length;
    byId("ua-admins").textContent = users.filter(u => u.role === "ADMINISTRATOR").length;
    byId("ua-engineers").textContent = users.filter(u => u.role === "ENGINEER").length;
    byId("ua-reporters").textContent = users.filter(u => u.role === "REPORTER").length;
}

function createRow(user) {
    const row = document.createElement("tr");
    const isSelf = user.id === currentUser.id;

    const identity = cell();
    identity.append(
        textElement("strong", user.name, "ua-name"),
        textElement("span", user.email, "ua-email"),
    );
    if (isSelf) identity.append(textElement("span", "You", "ua-self"));
    row.append(identity);

    const roleCell = cell();
    const roleBadge = textElement("span", roleLabel(user.role), "ua-role ua-role-" + (
        ROLES.includes(user.role) ? user.role.toLowerCase() : "unknown"
    ));
    roleCell.append(roleBadge);
    row.append(roleCell);

    const roleControl = cell();
    const roleForm = document.createElement("div");
    roleForm.className = "ua-role-controls";
    const select = document.createElement("select");
    select.setAttribute("aria-label", "Role for " + user.name);
    for (const role of ROLES) {
        const option = textElement("option", roleLabel(role));
        option.value = role;
        select.append(option);
    }
    select.value = user.role;
    select.disabled = busy || isSelf;

    const save = button("Save", "ua-primary");
    save.setAttribute("aria-label", "Save role for " + user.name);
    save.disabled = busy || isSelf || select.value === user.role;
    select.addEventListener("change", () => {
        save.disabled = busy || isSelf || select.value === user.role;
    });
    save.addEventListener("click", () => {
        if (busy || isSelf || !ROLES.includes(select.value) || select.value === user.role) return;
        const chosenRole = select.value;
        if (!window.confirm("Change " + user.name + "'s role to " + roleLabel(chosenRole) + "?")) return;
        void changeUser(user, "role", { role: chosenRole }, { role: chosenRole });
    });
    roleForm.append(select, save);
    roleControl.append(roleForm);
    row.append(roleControl);

    const statusCell = cell();
    statusCell.append(textElement(
        "span",
        user.is_active ? "Active" : "Inactive",
        user.is_active ? "ua-active" : "ua-inactive",
    ));
    row.append(statusCell);

    const accountCell = cell();
    const toggle = button(user.is_active ? "Deactivate" : "Activate", user.is_active ? "ua-danger" : "ua-secondary");
    toggle.disabled = busy || isSelf;
    toggle.setAttribute("aria-label", toggle.textContent + " " + user.name);
    toggle.addEventListener("click", () => {
        if (busy || isSelf) return;
        const active = !user.is_active;
        if (!window.confirm((active ? "Activate " : "Deactivate ") + user.name + "?")) return;
        void changeUser(user, "active", { is_active: active }, { is_active: active });
    });
    accountCell.append(toggle);
    row.append(accountCell);
    return row;
}

function render() {
    if (!currentUser) return;
    renderStats();
    const term = search.value.trim().toLowerCase();
    const wantedRole = roleFilter.value;
    const visible = users.filter(user =>
        (!wantedRole || user.role === wantedRole)
        && (String(user.name) + " " + String(user.email)).toLowerCase().includes(term),
    );
    rows.replaceChildren(...visible.map(createRow));
    byId("ua-empty").hidden = visible.length !== 0;
    byId("ua-page-info").textContent =
        "Page " + (previousOffsets.length + 1) + " · " + visible.length + " of " + users.length + " users on this page";
    updateNavigation();
}

function setBusy(value) {
    busy = value;
    loading.hidden = !value;
    loading.textContent = "Working…";
    render();
}

async function loadUsers(targetOffset = offset) {
    const { data, headers } = await api("/users?limit=" + LIMIT + "&offset=" + targetOffset);
    // The current API returns an array; support an items wrapper defensively.
    const list = Array.isArray(data) ? data : data?.items;
    if (!Array.isArray(list)) throw new Error("Unexpected user-list response.");
    const rawNext = headers.get("X-Next-Offset");
    const rawMore = headers.get("X-Has-More");
    const candidate = rawNext !== null ? Number(rawNext) : targetOffset + LIMIT;
    const more = rawMore !== null
        ? ["true", "1"].includes(rawMore.toLowerCase())
        : rawNext !== null || list.length === LIMIT;
    users = list;
    offset = targetOffset;
    nextOffset = more && list.length > 0 && Number.isInteger(candidate) && candidate > offset ? candidate : null;
}

async function navigate(direction) {
    if (busy || !currentUser) return;
    const target = direction === "next" ? nextOffset
        : direction === "previous" ? previousOffsets.at(-1)
        : offset;
    if (target === null || target === undefined) return;
    clearMessages();
    setBusy(true);
    const oldOffset = offset;
    try {
        await loadUsers(target);
        if (direction === "next") previousOffsets.push(oldOffset);
        if (direction === "previous") previousOffsets.pop();
    } catch (error) {
        showMessage("ua-error", error.message || "Could not load users.");
    } finally {
        setBusy(false);
    }
}

async function changeUser(user, endpoint, payload, fallback) {
    if (busy || !currentUser || user.id === currentUser.id) return;
    clearMessages();
    setBusy(true);
    try {
        const { data } = await api("/users/" + encodeURIComponent(user.id) + "/" + endpoint, {
            method: "PATCH",
            json: payload,
        });
        users = users.map(u => u.id === user.id ? {
            ...u,
            ...fallback,
            ...(data?.id === user.id ? data : {}),
        } : u);
        showMessage("ua-success", endpoint === "role"
            ? user.name + "'s role was updated."
            : user.name + "'s account status was updated.");
    } catch (error) {
        showMessage("ua-error", (error.message || "Update could not be confirmed.") + " Refresh to verify the current state.");
    } finally {
        setBusy(false);
    }
}

search.addEventListener("input", render);
roleFilter.addEventListener("change", render);
refresh.addEventListener("click", () => void navigate("refresh"));
previous.addEventListener("click", () => void navigate("previous"));
next.addEventListener("click", () => void navigate("next"));

async function initialize() {
    if (!getToken()) {
        window.location.replace("/login");
        return;
    }
    try {
        const user = await loadCurrentUser();
        if (user.role !== "ADMINISTRATOR" || !user.is_active) {
            showMessage("ua-error", "Administrator access is required to manage users.");
            return;
        }
        currentUser = user;
        content.hidden = false;
        byId("ua-admin-badge").hidden = false;
        setBusy(true);
        await loadUsers();
    } catch (error) {
        showMessage("ua-error", error.message || "Could not load user management.");
    } finally {
        setBusy(false);
    }
}

void initialize();
