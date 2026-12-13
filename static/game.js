// Party Starter - client side.
// Setup screen: collects the group settings and requests a round from /api/round.
// The game display itself is not built yet; a successful response is kept in
// `partyState` and announced with a "round-ready" event.

const MIN_PLAYERS = 2;

const GAME_NAMES = {
    imposter: "Who's the Imposter",
    two_truths: "Two Truths and a Lie",
    trivia: "Trivia",
};

// Latest settings and the full /api/round response
// ({ round, trace, scores, critic_on, drafts, seconds }).
const partyState = { settings: null, result: null };

const els = {};

document.addEventListener("DOMContentLoaded", () => {
    for (const id of [
        "setup", "players", "player-count", "theme", "critic-on", "critic-state",
        "error", "start", "loading", "loading-text", "loading-detail",
        "ready", "ready-summary", "back",
    ]) {
        els[id] = document.getElementById(id);
    }

    els.players.addEventListener("input", updatePlayerCount);
    els["critic-on"].addEventListener("change", updateCriticLabel);
    els.setup.addEventListener("submit", onSubmit);
    els.back.addEventListener("click", () => showScreen("setup"));

    updatePlayerCount();
    updateCriticLabel();
    els.players.focus();
});

// ---------- Setup form ----------

function parsePlayers(text) {
    return text
        .split(/\r?\n/)
        .map((line) => line.trim())
        .filter(Boolean);
}

function updatePlayerCount() {
    const n = parsePlayers(els.players.value).length;
    els["player-count"].textContent = `${n} ${n === 1 ? "player" : "players"}`;
}

function updateCriticLabel() {
    els["critic-state"].textContent = els["critic-on"].checked ? "ON" : "OFF";
}

function readSettings() {
    return {
        mode: els.setup.elements.mode.value,
        players: parsePlayers(els.players.value),
        vibe: els.setup.elements.vibe.value,
        theme: els.theme.value.trim(),
        critic_on: els["critic-on"].checked,
    };
}

function validate(settings) {
    if (settings.players.length < MIN_PLAYERS) {
        return `Add at least ${MIN_PLAYERS} players, one name per line.`;
    }
    const seen = new Set();
    for (const name of settings.players) {
        const key = name.toLowerCase();
        if (seen.has(key)) {
            return `"${name}" is listed twice. Give each player a different name.`;
        }
        seen.add(key);
    }
    return null;
}

function showError(message) {
    els.error.textContent = message;
    els.error.hidden = !message;
}

function showScreen(name) {
    els.setup.hidden = name !== "setup";
    els.loading.hidden = name !== "loading";
    els.ready.hidden = name !== "ready";
}

// ---------- Requesting a round ----------

async function onSubmit(event) {
    event.preventDefault();
    showError("");

    const settings = readSettings();
    const problem = validate(settings);
    if (problem) {
        showError(problem);
        if (settings.players.length < MIN_PLAYERS) {
            els.players.focus();
        }
        return;
    }

    els.start.disabled = true;
    showScreen("loading");
    const stopTimer = startLoadingTimer(settings.critic_on);

    try {
        const response = await fetch("/api/round", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(settings),
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(data.error || `Server error (${response.status})`);
        }

        partyState.settings = settings;
        partyState.result = data;
        document.dispatchEvent(new CustomEvent("round-ready", { detail: partyState }));
        showReady(settings, data);
    } catch (err) {
        showScreen("setup");
        const message = err instanceof TypeError ? "Could not reach the server. Is it running?" : err.message;
        showError(`Couldn't create a round: ${message}`);
    } finally {
        stopTimer();
        els.start.disabled = false;
    }
}

function startLoadingTimer(criticOn) {
    const started = Date.now();
    els["loading-text"].textContent = "Cooking up a round...";
    els["loading-detail"].textContent = criticOn
        ? "The critic is reviewing drafts, so this can take a minute or more."
        : "Critic is off, so this should be quick.";

    const timer = setInterval(() => {
        const seconds = Math.round((Date.now() - started) / 1000);
        els["loading-text"].textContent = `Cooking up a round... ${seconds}s`;
    }, 1000);
    return () => clearInterval(timer);
}

function showReady(settings, data) {
    const drafts = data.drafts === 1 ? "1 draft" : `${data.drafts} drafts`;
    els["ready-summary"].textContent =
        `${GAME_NAMES[settings.mode]} for ${settings.players.length} players. ` +
        `${drafts} in ${data.seconds}s, critic ${data.critic_on ? "on" : "off"}.`;
    showScreen("ready");
}
