// Party Starter - client side.
// Flow: setup (players, vibe, theme, critic) -> game menu -> loading -> game.
// Who's the Imposter: pass the laptop to each player in order, tap to reveal their
// card, hide and pass on, then a discussion placeholder. The other games still end on
// a "round ready" placeholder.
// A failed request shows an error screen whose Back button returns to the menu.
// A successful response is kept in `partyState` and announced with a "round-ready" event.

const MIN_PLAYERS = 2;
const MAX_USED_ITEMS = 60;
const HIDE_LOCK_MS = 700; // ignore "Hide & pass on" right after a reveal (double-tap guard)

const GAME_NAMES = {
    imposter: "Who's the Imposter",
    two_truths: "AI Two Truths & a Lie",
    trivia: "Custom Trivia",
};

const SCREENS = ["setup", "menu", "loading", "ready", "failed", "pass", "card", "discussion"];

// Screens that take over the whole display: the page title is hidden so they fit a projector.
const GAME_SCREENS = ["pass", "card", "discussion"];

// settings: {players, vibe, theme, critic_on}
// mode / result: the last requested game and its full /api/round response
//   ({ round, trace, scores, critic_on, drafts, seconds })
// usedItems: words/topics already used this session, sent with every request
//   so the generator does not repeat them.
const partyState = { settings: null, mode: null, result: null, usedItems: [] };

const els = {};
let busy = false;

// State of the Who's the Imposter game in progress: whose turn it is and the round.
let imposterGame = null;
let revealedAt = 0;

document.addEventListener("DOMContentLoaded", () => {
    for (const id of [
        ...SCREENS, "hero", "players", "player-count", "theme", "critic-on", "critic-state",
        "error", "menu-summary", "used-note", "edit-setup", "loading-review",
        "loading-detail", "ready-summary", "ready-back", "failed-message", "failed-back",
        "pass-step", "pass-name", "reveal", "card-for", "card-box", "card-role",
        "card-category", "card-detail-label", "card-detail", "hide-pass", "discussion-back",
    ]) {
        els[id] = document.getElementById(id);
    }

    els.players.addEventListener("input", updatePlayerCount);
    els["critic-on"].addEventListener("change", updateCriticLabel);
    els.setup.addEventListener("submit", onSetupSubmit);
    els.menu.addEventListener("click", onMenuClick);
    els["edit-setup"].addEventListener("click", () => showScreen("setup"));
    els["ready-back"].addEventListener("click", () => showScreen("menu"));
    els["failed-back"].addEventListener("click", () => showScreen("menu"));
    els.reveal.addEventListener("click", revealCard);
    els["hide-pass"].addEventListener("click", hideAndPass);
    els["discussion-back"].addEventListener("click", () => showScreen("menu"));

    updatePlayerCount();
    updateCriticLabel();
    showScreen("setup");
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

// Which element gets keyboard focus when a screen appears.
function focusTarget(name) {
    if (name === "setup") return els.players;
    if (name === "menu") return els.menu.querySelector(".game-card");
    if (name === "failed") return els["failed-back"];
    if (name === "ready") return els["ready-back"];
    if (name === "pass") return els.reveal;
    if (name === "card") return els["hide-pass"];
    if (name === "discussion") return els["discussion-back"];
    return null;
}

function showScreen(name) {
    for (const id of SCREENS) {
        els[id].hidden = id !== name;
    }
    els.hero.hidden = GAME_SCREENS.includes(name);
    window.scrollTo(0, 0);
    focusTarget(name)?.focus({ preventScroll: true });
}

// ---------- Setup -> menu ----------

function onSetupSubmit(event) {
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

    // The used-items list belongs to the whole session, so it survives a settings change.
    partyState.settings = settings;
    renderMenu();
    showScreen("menu");
}

function renderMenu() {
    const s = partyState.settings;
    const parts = [`${s.players.length} players`, `${s.vibe} vibe`];
    if (s.theme) {
        parts.push(`theme: ${s.theme}`);
    }
    parts.push(`critic ${s.critic_on ? "on" : "off"}`);
    els["menu-summary"].textContent = parts.join(" \u00b7 ");

    const n = partyState.usedItems.length;
    els["used-note"].textContent = n
        ? `${n} ${n === 1 ? "item" : "items"} used so far this session. They won't be repeated.`
        : "";
}

// ---------- Menu -> round ----------

function onMenuClick(event) {
    const card = event.target.closest(".game-card");
    if (card && !busy) {
        requestRound(card.dataset.mode);
    }
}

async function postRound(body) {
    let response;
    try {
        response = await fetch("/api/round", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        });
    } catch {
        throw new Error("Could not reach the server. Is it running?");
    }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.error || `Server error (${response.status})`);
    }
    return data;
}

async function requestRound(mode) {
    busy = true;
    const settings = partyState.settings;
    showScreen("loading");
    const stopTimer = startLoadingTimer(settings.critic_on);

    try {
        const data = await postRound({
            ...settings,
            mode,
            used_items: partyState.usedItems,
        });

        partyState.mode = mode;
        partyState.result = data;
        rememberUsed(mode, data.round);
        renderMenu(); // keeps the used-items note current for when the user goes back
        document.dispatchEvent(new CustomEvent("round-ready", { detail: partyState }));
        if (mode === "imposter") {
            startImposter(data.round);
        } else {
            showReady(mode, data);
        }
    } catch (err) {
        showFailed(err.message);
    } finally {
        stopTimer();
        busy = false;
    }
}

// What counts as "used" for each game. Two Truths uses the statements (not the
// topic) so a theme the group picked on purpose can be reused with fresh facts.
function usedItemsFrom(mode, round) {
    if (!round) return [];
    if (mode === "imposter") return [round.secret_word];
    if (mode === "two_truths") return round.statements || [];
    if (mode === "trivia") return (round.questions || []).map((q) => q.question);
    return [];
}

function rememberUsed(mode, round) {
    const merged = [...partyState.usedItems];
    for (const item of usedItemsFrom(mode, round)) {
        if (typeof item === "string" && item.trim() && !merged.includes(item)) {
            merged.push(item);
        }
    }
    partyState.usedItems = merged.slice(-MAX_USED_ITEMS);
}

function startLoadingTimer(criticOn) {
    const started = Date.now();
    els["loading-review"].hidden = !criticOn;
    const note = criticOn
        ? "This can take a minute or more."
        : "The critic is off, so this should be quick.";

    const tick = () => {
        const seconds = Math.round((Date.now() - started) / 1000);
        els["loading-detail"].textContent = `${note} (${seconds}s)`;
    };
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
}

function showReady(mode, data) {
    const drafts = data.drafts === 1 ? "1 draft" : `${data.drafts} drafts`;
    els["ready-summary"].textContent =
        `${GAME_NAMES[mode]} for ${partyState.settings.players.length} players. ` +
        `${drafts} in ${data.seconds}s, critic ${data.critic_on ? "on" : "off"}.`;
    showScreen("ready");
}

function showFailed(message) {
    els["failed-message"].textContent = message;
    showScreen("failed");
}

// ---------- Who's the Imposter ----------
// Secrets are only written into the page while a card is showing, and cleared the
// moment it is hidden, so nothing sensitive sits in the DOM while the laptop is passed.

function startImposter(round) {
    const players = [...partyState.settings.players];
    const ok =
        round &&
        typeof round.category === "string" &&
        typeof round.secret_word === "string" &&
        typeof round.imposter_hint === "string" &&
        Number.isInteger(round.imposter_index) &&
        round.imposter_index >= 0 &&
        round.imposter_index < players.length;
    if (!ok) {
        throw new Error("The round came back incomplete. Please try again.");
    }
    imposterGame = { players, round, turn: 0 };
    showPassScreen();
}

function showPassScreen() {
    const { players, turn } = imposterGame;
    els["pass-step"].textContent = `Player ${turn + 1} of ${players.length}`;
    els["pass-name"].textContent = players[turn];
    showScreen("pass");
}

function revealCard() {
    if (!imposterGame) return;
    const { players, round, turn } = imposterGame;
    const isImposter = turn === round.imposter_index;

    els["card-for"].textContent = players[turn];
    els["card-box"].classList.toggle("imposter", isImposter);
    els["card-role"].hidden = !isImposter;
    els["card-role"].textContent = isImposter ? "You are the IMPOSTER" : "";
    els["card-category"].textContent = round.category;
    els["card-detail-label"].textContent = isImposter ? "Your hint" : "Secret word";
    els["card-detail"].textContent = isImposter ? round.imposter_hint : round.secret_word;

    revealedAt = Date.now();
    showScreen("card");
}

function clearCard() {
    els["card-for"].textContent = "";
    els["card-box"].classList.remove("imposter");
    els["card-role"].hidden = true;
    els["card-role"].textContent = "";
    els["card-category"].textContent = "";
    els["card-detail-label"].textContent = "";
    els["card-detail"].textContent = "";
}

function hideAndPass() {
    if (!imposterGame) return;
    // A double-tap on "Tap to reveal" would otherwise hide the card before it is read.
    if (Date.now() - revealedAt < HIDE_LOCK_MS) return;

    clearCard();
    imposterGame.turn += 1;
    if (imposterGame.turn >= imposterGame.players.length) {
        imposterGame = null;
        showScreen("discussion");
    } else {
        showPassScreen();
    }
}
