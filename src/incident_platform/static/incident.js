import {
    api,
    loadCurrentUser,
    showMessage,
} from "./api.js";

const page = document.getElementById("incident-page");

const incidentId = page.dataset.incidentId;

const endpoint = (
    `/incidents/${encodeURIComponent(incidentId)}`
);

const PAGE_SIZE = 20;

let currentUser = null;
let incident = null;
let busy = false;

const element = id => document.getElementById(id);

const transitions = {
    OPEN: ["ACKNOWLEDGED"],
    ACKNOWLEDGED: ["IN_PROGRESS"],
    IN_PROGRESS: ["RESOLVED"],
    RESOLVED: ["CLOSED", "IN_PROGRESS"],
    CLOSED: ["OPEN"],
};

const adminTransitions = new Set([
    "RESOLVED:CLOSED",
    "RESOLVED:IN_PROGRESS",
    "CLOSED:OPEN",
]);

function setText(id, value) {
    element(id).textContent = value ?? "";
}

function makeText(tag, value, className = "") {
    const node = document.createElement(tag);
    node.textContent = value;

    if (className) {
        node.className = className;
    }

    return node;
}

function makeButton(label, action, className = "secondary") {
    const button = document.createElement("button");

    button.type = "button";
    button.className = className;
    button.textContent = label;

    button.addEventListener(
        "click",
        () => run(action)
    );

    return button;
}

async function run(action) {

    if (busy) {
        return;
    }

    busy = true;

    try {
        showMessage("");
        await action();

    } catch (error) {
        showMessage(error.message, true);

    } finally {
        busy = false;
    }
}

function bindForm(id, handler) {

    const form = element(id);

    form.addEventListener("submit", async event => {
        event.preventDefault();

        if (busy) {
            return;
        }

        const button = form.querySelector(
            'button[type="submit"]'
        );

        button.disabled = true;

        try {
            await run(
                () => handler(form)
            );
        } finally {
            button.disabled = false;
        }
    });
}

function isAdministrator() {
    return currentUser.role === "ADMINISTRATOR";
}

function canEditIncident() {

    if (isAdministrator()) {
        return true;
    }

    if (currentUser.role === "ENGINEER") {
        return incident.assignee_id === currentUser.id;
    }

    return (
        currentUser.role === "REPORTER"
        && incident.reporter_id === currentUser.id
        && incident.status === "OPEN"
    );
}

function allowedTransitions() {

    const permitted = (
        isAdministrator()
        || (
            currentUser.role === "ENGINEER"
            && incident.assignee_id === currentUser.id
        )
    );

    if (!permitted) {
        return [];
    }

    return (transitions[incident.status] || [])
        .filter(nextStatus =>
            isAdministrator()
            || !adminTransitions.has(
                `${incident.status}:${nextStatus}`
            )
        );
}

function renderIncident() {

    setText("detail-title", incident.title);
    setText("detail-description", incident.description);
    setText("detail-severity", incident.severity);
    setText("detail-status", incident.status);

    element("detail-severity").className = (
        `pill ${incident.severity}`
    );

    element("detail-status").className = (
        `pill ${incident.status}`
    );

    setText("detail-reporter", incident.reporter_id);

    setText(
        "detail-assignee",
        incident.assignee_id || "Unassigned"
    );

    setText(
        "detail-created",
        new Date(incident.created_at).toLocaleString()
    );

    setText(
        "detail-updated",
        new Date(incident.updated_at).toLocaleString()
    );

    element("edit-panel").hidden = !canEditIncident();

    element("delete-incident").hidden = (
        !isAdministrator()
    );

    element("assignment-panel").hidden = (
        !isAdministrator()
        || ["RESOLVED", "CLOSED"].includes(
            incident.status
        )
    );

    element("edit-title").value = incident.title;

    element("edit-description").value = (
        incident.description
    );

    element("edit-severity").value = incident.severity;

    const statuses = allowedTransitions();

    const select = element("next-status");

    select.replaceChildren();

    for (const status of statuses) {
        select.add(
            new Option(status, status)
        );
    }

    element("status-panel").hidden = (
        statuses.length === 0
    );
}

async function loadEngineers() {

    if (element("assignment-panel").hidden) {
        return;
    }

    const select = element("assignee-select");

    select.replaceChildren(
        new Option("Unassigned", "")
    );

    let offset = 0;
    const limit = 100;

    while (true) {

        const params = new URLSearchParams({
            role: "ENGINEER",
            is_active: "true",
            limit,
            offset,
        });

        const { data: engineers } = await api(
            `/users?${params}`
        );

        for (const engineer of engineers) {

            select.add(
                new Option(
                    `${engineer.name} (${engineer.email})`,
                    engineer.id
                )
            );
        }

        if (engineers.length < limit) {
            break;
        }

        offset += limit;
    }

    const assignedId = incident.assignee_id;

    if (
        assignedId
        && !Array.from(select.options).some(
            option => option.value === assignedId
        )
    ) {
        select.add(
            new Option(
                "Current assignee is no longer eligible",
                assignedId
            )
        );
    }

    select.value = assignedId || "";
}

async function loadIncident() {

    const { data } = await api(endpoint);

    incident = data;

    renderIncident();

    await loadEngineers();
}

bindForm("edit-form", async form => {

    const payload = Object.fromEntries(
        new FormData(form)
    );

    await api(endpoint, {
        method: "PATCH",
        json: payload,
    });

    await loadIncident();

    showMessage("Incident updated successfully");
});


bindForm("assignment-form", async form => {

    const data = new FormData(form);

    await api(`${endpoint}/assignment`, {
        method: "PATCH",
        json: {
            assignee_id: data.get("assignee_id") || null,
        },
    });

    await loadIncident();

    showMessage("Assignment updated");
});


bindForm("status-form", async form => {

    const payload = Object.fromEntries(
        new FormData(form)
    );

    await api(`${endpoint}/status`, {
        method: "PATCH",
        json: payload,
    });

    form.reset();

    await loadIncident();
    await loadCollection("history", true);

    showMessage("Status updated");
});


element("delete-incident").addEventListener(
    "click",
    () => run(async () => {

        if (
            !window.confirm(
                "Delete this incident? It will be hidden from the dashboard."
            )
        ) {
            return;
        }

        await api(endpoint, {
            method: "DELETE",
        });

        window.location.replace("/dashboard");
    })
);

function renderComment(comment) {

    const article = document.createElement("article");
    article.className = "activity-item";

    article.append(
        makeText(
            "small",
            `Author: ${comment.user_id}`,
            "muted"
        ),
        makeText(
            "p",
            comment.content,
            "preserve-text"
        ),
        makeText(
            "small",
            new Date(
                comment.created_at
            ).toLocaleString(),
            "muted"
        )
    );

    const canModify = (
        isAdministrator()
        || comment.user_id === currentUser.id
    );

    if (canModify) {

        const actions = document.createElement("div");
        actions.className = "toolbar";

        const commentEndpoint = (
            `${endpoint}/comments/${comment.id}`
        );

        actions.append(
            makeButton("Edit", async () => {

                const content = window.prompt(
                    "Update comment",
                    comment.content
                );

                if (content === null) {
                    return;
                }

                if (
                    !content.trim()
                    || content.trim().length > 5000
                ) {
                    throw new Error(
                        "Comment must contain 1–5000 characters"
                    );
                }

                await api(commentEndpoint, {
                    method: "PATCH",
                    json: {
                        content: content.trim(),
                    },
                });

                await loadCollection(
                    "comments",
                    true
                );

                showMessage("Comment updated");
            }),

            makeButton("Delete", async () => {

                if (!window.confirm("Delete comment?")) {
                    return;
                }

                await api(commentEndpoint, {
                    method: "DELETE",
                });

                await loadCollection(
                    "comments",
                    true
                );

                showMessage("Comment deleted");

            }, "danger")
        );

        article.appendChild(actions);
    }

    return article;
}


bindForm("comment-form", async form => {

    const payload = Object.fromEntries(
        new FormData(form)
    );

    await api(`${endpoint}/comments`, {
        method: "POST",
        json: payload,
    });

    form.reset();

    await loadCollection(
        "comments",
        true
    );

    showMessage("Comment added");
});

function renderAttachment(attachment) {

    const article = document.createElement("article");

    article.className = "activity-item";

    const filename = makeText(
        "strong",
        attachment.original_filename
    );

    const metadata = makeText(
        "p",
        `${Math.ceil(attachment.size_bytes / 1024)} KiB`
        + ` · ${attachment.content_type}`,
        "muted"
    );

    const download = makeButton(
        "Download",
        async () => {

            const { data: blob } = await api(
                `${endpoint}/attachments/`
                + `${attachment.id}/download`,
                {
                    binary: true,
                }
            );

            const objectUrl = URL.createObjectURL(blob);

            const anchor = document.createElement("a");

            anchor.href = objectUrl;

            anchor.download = attachment.original_filename;

            document.body.appendChild(anchor);

            anchor.click();
            anchor.remove();

            window.setTimeout(
                () => URL.revokeObjectURL(objectUrl),
                1000
            );
        }
    );

    article.append(
        filename,
        metadata,
        download
    );

    return article;
}


bindForm("attachment-form", async form => {

    const file = element("screenshot").files[0];

    if (!file) {
        throw new Error("Select a screenshot");
    }

    if (file.size > 10 * 1024 * 1024) {
        throw new Error("File exceeds 10 MiB");
    }

    const allowedTypes = new Set([
        "image/png",
        "image/jpeg",
        "image/webp",
    ]);

    if (!allowedTypes.has(file.type)) {
        throw new Error("Unsupported image type");
    }

    const data = new FormData();

    data.append("file", file);

    await api(`${endpoint}/attachments`, {
        method: "POST",
        body: data,
    });

    form.reset();

    await loadCollection(
        "attachments",
        true
    );

    showMessage("Screenshot uploaded");
});

function renderHistory(history) {

    const article = document.createElement("article");

    article.className = "activity-item";

    article.append(
        makeText(
            "strong",
            `${history.old_status || "Created"}`
            + ` → ${history.new_status}`
        ),

        makeText(
            "p",
            history.reason || "No reason supplied",
            "preserve-text"
        ),

        makeText(
            "small",
            `Changed by: ${history.changed_by} · `
            + new Date(
                history.created_at
            ).toLocaleString(),
            "muted"
        )
    );

    return article;
}

const collections = {
    comments: {
        offset: 0,
        render: renderComment,
    },
    attachments: {
        offset: 0,
        render: renderAttachment,
    },
    history: {
        offset: 0,
        render: renderHistory,
    },
};

async function loadCollection(name, reset = false) {

    const collection = collections[name];

    const container = element(`${name}-list`);
    const moreButton = element(`more-${name}`);

    const offset = reset ? 0 : collection.offset;

    const params = new URLSearchParams({
        limit: PAGE_SIZE,
        offset,
    });

    const { data } = await api(
        `${endpoint}/${name}?${params}`
    );

    if (reset) {
        container.replaceChildren();
    }

    if (offset === 0 && data.length === 0) {
        container.appendChild(
            makeText(
                "p",
                `No ${name} available.`,
                "muted"
            )
        );
    }

    for (const item of data) {
        container.appendChild(
            collection.render(item)
        );
    }

    collection.offset = offset + data.length;

    moreButton.hidden = data.length < PAGE_SIZE;
}

for (const name of Object.keys(collections)) {

    element(`more-${name}`).addEventListener(
        "click",
        () => run(
            () => loadCollection(name)
        )
    );
}

run(async () => {

    currentUser = await loadCurrentUser();

    await loadIncident();

    element("incident-content").hidden = false;

    await Promise.all([
        loadCollection("comments", true),
        loadCollection("attachments", true),
        loadCollection("history", true),
    ]);
});