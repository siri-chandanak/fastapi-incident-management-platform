import {
    api,
    loadCurrentUser,
    showMessage,
} from "./api.js";

const PAGE_SIZE = 20;

let page = 0;

function appendCell(row, value) {
    const cell = document.createElement("td");

    cell.textContent = value;
    row.appendChild(cell);

    return cell;
}

function renderIncidents(incidents) {
    const rows = document.getElementById("incident-rows");

    rows.replaceChildren();

    for (const incident of incidents) {
        const row = document.createElement("tr");

        appendCell(row, incident.title);

        appendCell(
            row,
            incident.severity
        );

        appendCell(
            row,
            incident.status
        );

        appendCell(
            row,
            new Date(
                incident.created_at
            ).toLocaleString()
        );

        rows.appendChild(row);
    }

    document.getElementById(
        "empty-state"
    ).hidden = incidents.length !== 0;

    document.getElementById(
        "total-count"
    ).textContent = incidents.length;

    document.getElementById(
        "critical-count"
    ).textContent = incidents.filter(
        item => item.severity === "P1"
    ).length;

    document.getElementById(
        "progress-count"
    ).textContent = incidents.filter(
        item => item.status === "IN_PROGRESS"
    ).length;

    document.getElementById(
        "resolved-count"
    ).textContent = incidents.filter(
        item => item.status === "RESOLVED"
    ).length;
}

async function loadIncidents() {
    const params = new URLSearchParams({
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
    });

    const { data, headers } = await api(
        `/incidents?${params}`
    );

    renderIncidents(data);

    document.getElementById(
        "previous-page"
    ).disabled = page === 0;

    document.getElementById(
        "next-page"
    ).disabled = headers.get("X-Has-More") !== "true";

    document.getElementById(
        "page-label"
    ).textContent = `Page ${page + 1}`;
}

async function changePage(direction) {
    const previousPage = page;

    page = Math.max(0, page + direction);

    try {
        await loadIncidents();
    } catch (error) {
        page = previousPage;
        showMessage(error.message, true);
    }
}

document.getElementById("previous-page")
    .addEventListener("click", () => changePage(-1));

document.getElementById("next-page")
    .addEventListener("click", () => changePage(1));

async function initialize() {
    try {
        await loadCurrentUser();
        await loadIncidents();
    } catch (error) {
        showMessage(error.message, true);
    }
}

initialize();