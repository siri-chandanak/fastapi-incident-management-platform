import { api, getToken, loadCurrentUser } from "./api.js";

const INCIDENTS_PATH = "/incidents";

const createForm = document.getElementById("create-form");
const filterForm = document.getElementById("filter-form");

const incidentRows = document.getElementById("incident-rows");

const errorBox = document.getElementById("dashboard-error");
const successBox = document.getElementById("dashboard-success");

const loadingBox = document.getElementById("loading-incidents");
const emptyBox = document.getElementById("empty-incidents");

const previousButton = document.getElementById("previous-page");
const nextButton = document.getElementById("next-page");
const pageInfo = document.getElementById("page-info");

const clearFiltersButton = document.getElementById("clear-filters");
const refreshButton = document.getElementById("refresh-incidents");
const createButton = document.getElementById("create-incident-button");

const filterSubmitButton = filterForm.querySelector(
    'button[type="submit"]'
);

let offset = 0;
let nextOffset = null;
let hasMore = false;
let busy = false;

let activeFilters = {
    limit: 20,
};


// --------------------------------------------------
// Messages
// --------------------------------------------------

function showError(message) {
    errorBox.textContent = message;
    errorBox.hidden = false;
}


function clearError() {
    errorBox.textContent = "";
    errorBox.hidden = true;
}


function showSuccess(message) {
    successBox.textContent = message;
    successBox.hidden = false;
}


function clearSuccess() {
    successBox.textContent = "";
    successBox.hidden = true;
}


// --------------------------------------------------
// Loading and pagination controls
// --------------------------------------------------

function updateControls() {
    previousButton.disabled = busy || offset === 0;

    nextButton.disabled =
        busy || !hasMore || nextOffset === null;

    createButton.disabled = busy;
    filterSubmitButton.disabled = busy;
    clearFiltersButton.disabled = busy;
    refreshButton.disabled = busy;
}


function setBusy(value) {
    busy = value;
    updateControls();
}


async function runAction(action) {
    if (busy) {
        return;
    }

    clearError();
    setBusy(true);

    try {
        await action();
    } catch (error) {
        showError(
            error?.message || "An unexpected error occurred."
        );
    } finally {
        setBusy(false);
    }
}


// --------------------------------------------------
// Date formatting
// --------------------------------------------------

function formatDate(value) {
    if (!value) {
        return "—";
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "—";
    }

    return date.toLocaleString();
}


function toISODate(value) {
    if (!value) {
        return null;
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        throw new Error("Invalid date filter.");
    }

    return date.toISOString();
}


// --------------------------------------------------
// Status formatting
// --------------------------------------------------

function formatStatus(status) {
    if (!status) {
        return "Unknown";
    }

    return String(status)
        .replaceAll("_", " ")
        .toLowerCase()
        .replace(/\b\w/g, character => character.toUpperCase());
}


// --------------------------------------------------
// Dashboard statistics
// Statistics refer only to the current results page.
// --------------------------------------------------

function updateStatistics(incidents) {
    const normalizedStatus = incident =>
        String(incident.status).toUpperCase();

    const openCount = incidents.filter(
        incident => normalizedStatus(incident) === "OPEN"
    ).length;

    const inProgressCount = incidents.filter(
        incident => normalizedStatus(incident) === "IN_PROGRESS"
    ).length;

    const resolvedCount = incidents.filter(
        incident => normalizedStatus(incident) === "RESOLVED"
    ).length;

    document.getElementById("total-incidents").textContent =
        incidents.length;

    document.getElementById("open-incidents").textContent =
        openCount;

    document.getElementById("in-progress-incidents").textContent =
        inProgressCount;

    document.getElementById("resolved-incidents").textContent =
        resolvedCount;
}


// --------------------------------------------------
// Safe HTML rendering
// --------------------------------------------------

function createCell(value) {
    const cell = document.createElement("td");

    cell.textContent =
        value === null || value === undefined
            ? "—"
            : String(value);

    return cell;
}


function createSeverityCell(severity) {
    const cell = document.createElement("td");
    const badge = document.createElement("span");

    const normalizedSeverity = String(severity || "").toUpperCase();

    const allowedSeverities = ["P1", "P2", "P3", "P4"];

    badge.classList.add("severity-badge");

    if (allowedSeverities.includes(normalizedSeverity)) {
        badge.classList.add(
            `severity-${normalizedSeverity.toLowerCase()}`
        );
    }

    badge.textContent = normalizedSeverity || "Unknown";

    cell.appendChild(badge);

    return cell;
}


function createStatusCell(status) {
    const cell = document.createElement("td");
    const badge = document.createElement("span");

    const normalizedStatus = String(status || "").toUpperCase();

    const allowedStatuses = [
        "OPEN",
        "ACKNOWLEDGED",
        "IN_PROGRESS",
        "RESOLVED",
        "CLOSED",
    ];

    badge.classList.add("status-badge");

    if (allowedStatuses.includes(normalizedStatus)) {
        badge.classList.add(
            `status-${normalizedStatus
                .toLowerCase()
                .replaceAll("_", "-")}`
        );
    }

    badge.textContent = formatStatus(status);

    cell.appendChild(badge);

    return cell;
}


// --------------------------------------------------
// Render incident records
// --------------------------------------------------

function renderIncidents(incidents) {
    incidentRows.replaceChildren();

    emptyBox.hidden = incidents.length !== 0;

    if (incidents.length === 0) {
        const row = document.createElement("tr");
        const cell = document.createElement("td");

        cell.colSpan = 6;
        cell.textContent = "No incidents found.";

        row.appendChild(cell);
        incidentRows.appendChild(row);

        return;
    }

    for (const incident of incidents) {
        const row = document.createElement("tr");

        // Incident title

        const titleCell = document.createElement("td");
        const titleLink = document.createElement("a");

        titleLink.href =
            `/incidents/${encodeURIComponent(incident.id)}`;

        titleLink.textContent =
            incident.title || "Untitled incident";

        titleCell.appendChild(titleLink);

        row.appendChild(titleCell);

        // Severity

        row.appendChild(
            createSeverityCell(incident.severity)
        );

        // Status

        row.appendChild(
            createStatusCell(incident.status)
        );

        // Assigned engineer

        row.appendChild(
            createCell(incident.assignee_id || "Unassigned")
        );

        // Created date

        row.appendChild(
            createCell(formatDate(incident.created_at))
        );

        // Actions

        const actionCell = document.createElement("td");
        const viewLink = document.createElement("a");

        viewLink.href =
            `/incidents/${encodeURIComponent(incident.id)}`;

        viewLink.className = "button button-secondary";
        viewLink.textContent = "View Details";

        actionCell.appendChild(viewLink);

        row.appendChild(actionCell);

        incidentRows.appendChild(row);
    }
}


// --------------------------------------------------
// Read and validate incident filters
// --------------------------------------------------

function readFilters() {
    const formData = new FormData(filterForm);

    const filters = {
        limit: Number(formData.get("limit") || 20),
    };

    if (
        !Number.isInteger(filters.limit)
        || filters.limit < 1
        || filters.limit > 100
    ) {
        throw new Error("Invalid page size.");
    }

    const search = String(
        formData.get("q") || ""
    ).trim();

    const severity = String(
        formData.get("severity") || ""
    );

    const status = String(
        formData.get("status") || ""
    );

    const assigneeId = String(
        formData.get("assignee_id") || ""
    ).trim();

    const unassigned = document.getElementById(
        "filter-unassigned"
    ).checked;

    const createdFrom = toISODate(
        formData.get("created_from")
    );

    const createdTo = toISODate(
        formData.get("created_to")
    );

    if (search) {
        filters.q = search;
    }

    if (severity) {
        filters.severity = severity;
    }

    if (status) {
        filters.status = status;
    }

    if (assigneeId && unassigned) {
        throw new Error(
            "Choose an assigned engineer or unassigned "
            + "incidents, not both."
        );
    }

    if (assigneeId) {
        filters.assignee_id = assigneeId;
    }

    if (unassigned) {
        filters.unassigned = true;
    }

    if (createdFrom && createdTo) {
        if (new Date(createdFrom) >= new Date(createdTo)) {
            throw new Error(
                "Created From must be earlier than Created Before."
            );
        }
    }

    if (createdFrom) {
        filters.created_from = createdFrom;
    }

    if (createdTo) {
        filters.created_to = createdTo;
    }

    return filters;
}


// --------------------------------------------------
// Build API query parameters
// --------------------------------------------------

function buildQuery(filters, requestedOffset) {
    const params = new URLSearchParams();

    for (const [key, value] of Object.entries(filters)) {
        if (
            value !== null
            && value !== undefined
            && value !== ""
        ) {
            params.set(key, String(value));
        }
    }

    params.set("offset", String(requestedOffset));

    return params.toString();
}


// --------------------------------------------------
// Load incidents
// --------------------------------------------------

async function loadIncidents(
    filters = activeFilters,
    requestedOffset = offset,
) {
    loadingBox.hidden = false;

    try {
        const query = buildQuery(
            filters,
            requestedOffset
        );

        const { data, headers } = await api(
            `${INCIDENTS_PATH}?${query}`
        );

        if (!Array.isArray(data)) {
            throw new Error(
                "Unexpected incident API response."
            );
        }

        const hasMoreHeader = String(
            headers.get("X-Has-More") || ""
        ).toLowerCase();

        const nextOffsetHeader = headers.get(
            "X-Next-Offset"
        );

        hasMore = (
            hasMoreHeader === "true"
            || hasMoreHeader === "1"
        );

        nextOffset = null;

        if (hasMore && nextOffsetHeader !== null) {
            const parsedOffset = Number(nextOffsetHeader);

            if (
                Number.isSafeInteger(parsedOffset)
                && parsedOffset > requestedOffset
            ) {
                nextOffset = parsedOffset;
            }
        }

        // Save pagination state only after a successful request.

        activeFilters = { ...filters };
        offset = requestedOffset;

        renderIncidents(data);
        updateStatistics(data);

        const currentPage =
            Math.floor(offset / activeFilters.limit) + 1;

        pageInfo.textContent = `Page ${currentPage}`;

        updateControls();

    } finally {
        loadingBox.hidden = true;
    }
}


// --------------------------------------------------
// Create incident
// --------------------------------------------------

createForm.addEventListener("submit", event => {
    event.preventDefault();

    runAction(async () => {
        clearSuccess();

        const formData = new FormData(createForm);

        const payload = {
            title: String(
                formData.get("title") || ""
            ).trim(),

            description: String(
                formData.get("description") || ""
            ).trim(),

            severity: String(
                formData.get("severity") || ""
            ),
        };

        if (!payload.title || !payload.description) {
            throw new Error(
                "Title and description are required."
            );
        }

        await api(INCIDENTS_PATH, {
            method: "POST",
            json: payload,
        });

        createForm.reset();

        showSuccess("Incident created successfully.");

        await loadIncidents(activeFilters, 0);
    });
});


// --------------------------------------------------
// Apply filters
// --------------------------------------------------

filterForm.addEventListener("submit", event => {
    event.preventDefault();

    runAction(async () => {
        clearSuccess();

        const filters = readFilters();

        await loadIncidents(filters, 0);
    });
});


// --------------------------------------------------
// Clear filters
// --------------------------------------------------

clearFiltersButton.addEventListener("click", () => {
    runAction(async () => {
        clearSuccess();

        filterForm.reset();

        await loadIncidents(readFilters(), 0);
    });
});


// --------------------------------------------------
// Refresh incidents
// --------------------------------------------------

refreshButton.addEventListener("click", () => {
    runAction(async () => {
        await loadIncidents(activeFilters, offset);
    });
});


// --------------------------------------------------
// Previous page
// --------------------------------------------------

previousButton.addEventListener("click", () => {
    if (busy || offset === 0) {
        return;
    }

    runAction(async () => {
        const previousOffset = Math.max(
            0,
            offset - activeFilters.limit
        );

        await loadIncidents(
            activeFilters,
            previousOffset
        );
    });
});


// --------------------------------------------------
// Next page
// --------------------------------------------------

nextButton.addEventListener("click", () => {
    if (busy || !hasMore || nextOffset === null) {
        return;
    }

    runAction(async () => {
        await loadIncidents(
            activeFilters,
            nextOffset
        );
    });
});


// --------------------------------------------------
// Dashboard initialization
// --------------------------------------------------

async function initializeDashboard() {
    if (!getToken()) {
        window.location.replace("/login");
        return;
    }

    await runAction(async () => {
        await loadCurrentUser();

        const filters = readFilters();

        await loadIncidents(filters, 0);
    });
}


updateControls();

initializeDashboard();