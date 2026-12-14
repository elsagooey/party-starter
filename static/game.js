// Party Starter - client side.
// Flow: setup (players, vibe, theme, critic, discussion timer) -> game menu -> loading -> game.
// Who's the Imposter: pass the laptop to each player in order, tap to reveal their
// card, hide and pass on, then a discussion (timed or untimed) and a vote. A wrong vote
// removes that player without revealing anything and the game continues; the imposter
// only gets away once FINAL_VOTE_PLAYERS or fewer players are left. Two Truths and a Lie:
// three numbered statements, a 60-second timer, one row of
// 1/2/3 buttons per player, and a Reveal that shows the lie and the explanations and
// awards points. Custom Trivia: five multiple-choice questions, one at a time, one row of
// A-D buttons per player, and a Reveal that shows the right answer and the fun fact and
// awards points, then a results screen.
// A failed request shows an error screen whose Back button returns to the menu.
// A successful response is kept in `partyState` and announced with a "round-ready" event.

const MIN_PLAYERS = 2;
const MAX_USED_ITEMS = 60;
// The imposter gets away when a vote picks the wrong person while this many players (or
// fewer) are still in. With more players left, a wrong vote just puts that player out.
const FINAL_VOTE_PLAYERS = 3;
const POINTS_CAUGHT = 1; // each non-imposter when the imposter is caught
const POINTS_ESCAPED = 2; // the imposter when they are not caught
const TRUTHS_SECONDS = 60;
const POINTS_LIE_SPOTTED = 1; // each player who picked the lie
const MIN_FIT_FONT_PX = 12; // fitToViewport never shrinks the text below this
const TRIVIA_QUESTIONS = 5;
const POINTS_TRIVIA_CORRECT = 1; // each player who picked the right answer
const OPTION_LETTERS = ["A", "B", "C", "D"];

// While the laptop is passed around, a double-tap on one button must not also press the
// button that appears under the finger on the next screen. Game buttons ignore taps
// that arrive this soon after their screen was shown.
const TAP_GUARD_MS = 700;

const SCREENS = [
    "setup", "menu", "loading", "failed",
    "pass", "card", "discussion", "vote", "eliminated", "result",
    "truths", "trivia", "triviaend",
];

// Screens that take over the whole display: the page title is hidden so they fit a projector.
const GAME_SCREENS = [
    "pass", "card", "discussion", "vote", "eliminated", "result",
    "truths", "trivia", "triviaend",
];

// Screens whose height depends on the content, so their text is sized to fit the window.
const FIT_SCREENS = ["truths", "trivia"];

// settings: {players, vibe, theme, critic_on, discussionSeconds}
// (discussionSeconds is the imposter discussion timer; 0 means no timer. It is only used
// in the browser and is not sent to the server.)
// mode / result: the last requested game and its full /api/round response
//   ({ round, trace, scores, critic_on, drafts, seconds })
// usedItems: words/topics already used this session, sent with every request
//   so the generator does not repeat them.
// scores: points per player name for the whole session (kept when the player list
//   changes, for players who are still in it).
const partyState = { settings: null, mode: null, result: null, usedItems: [], scores: {} };

const els = {};
let busy = false;

// State of the Who's the Imposter game in progress: players, round, whose turn it is,
// the discussion deadline, and whether the vote has been cast.
let imposterGame = null;
let screenShownAt = 0;
let clockTimer = null; // the one running countdown (imposter discussion or two truths)

// State of the Two Truths game in progress: players, round, each player's pick, deadline.
let truthsGame = null;

// State of the Trivia game in progress: players, round, current question, each player's
// answer to it, and how many questions each player has got right.
let triviaGame = null;

document.addEventListener("DOMContentLoaded", () => {
    for (const id of [
        ...SCREENS, "hero", "players", "player-count", "theme", "critic-on", "critic-state",
        "error", "menu-summary", "used-note", "edit-setup", "loading-review",
        "loading-detail", "failed-message", "failed-back",
        "pass-step", "pass-name", "reveal", "card-for", "card-box", "card-role",
        "card-category", "card-detail-label", "card-detail", "hide-pass",
        "discussion-label", "discussion-category", "discussion-question", "discussion-out",
        "discussion-timer", "discussion-note", "discussion-free",
        "discussion-vote", "vote-hint", "vote-grid", "vote-back", "scores-note",
        "eliminated-headline", "eliminated-line", "eliminated-left", "eliminated-board",
        "eliminated-next",
        "result-headline", "result-voted", "result-imposter", "result-word", "result-points",
        "scoreboard", "result-back",
        "truths-topic", "truths-timer", "truths-note", "truths-prompt", "truth-cards",
        "vote-rows", "truths-reveal", "truths-back",
        "trivia-theme", "trivia-step", "trivia-question", "trivia-options", "trivia-fact",
        "trivia-prompt", "trivia-rows", "trivia-reveal", "trivia-next",
        "triviaend-headline", "triviaend-sub", "triviaend-board", "triviaend-back",
    ]) {
        els[id] = document.getElementById(id);
    }

    els.players.addEventListener("input", updatePlayerCount);
    els["critic-on"].addEventListener("change", updateCriticLabel);
    els.setup.addEventListener("submit", onSetupSubmit);
    els.menu.addEventListener("click", onMenuClick);
    els["edit-setup"].addEventListener("click", () => showScreen("setup"));
    els["failed-back"].addEventListener("click", () => showScreen("menu"));
    els.reveal.addEventListener("click", revealCard);
    els["hide-pass"].addEventListener("click", hideAndPass);
    els["discussion-vote"].addEventListener("click", showVote);
    els["vote-grid"].addEventListener("click", onVoteClick);
    els["vote-back"].addEventListener("click", backToDiscussion);
    els["eliminated-next"].addEventListener("click", keepTalking);
    els["result-back"].addEventListener("click", onResultBack);
    els["vote-rows"].addEventListener("click", onPickClick);
    els["truths-reveal"].addEventListener("click", revealTruths);
    els["truths-back"].addEventListener("click", onResultBack);
    els["trivia-rows"].addEventListener("click", onTriviaPick);
    els["trivia-reveal"].addEventListener("click", revealTrivia);
    els["trivia-next"].addEventListener("click", nextTrivia);
    els["triviaend-back"].addEventListener("click", onResultBack);
    window.addEventListener("resize", () => {
        if (FIT_SCREENS.some((id) => !els[id].hidden)) fitToViewport();
    });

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
        discussionSeconds: Number(els.setup.elements.timer.value),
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
    if (name === "triviaend") return els["triviaend-back"];
    if (name === "pass") return els.reveal;
    if (name === "card") return els["hide-pass"];
    if (name === "discussion") return els["discussion-vote"];
    if (name === "eliminated") return els["eliminated-next"];
    if (name === "result") return els["result-back"];
    // The vote screen takes no automatic focus, so a stray Enter cannot cast a vote.
    return null;
}

function showScreen(name) {
    screenShownAt = Date.now();
    if (name !== "discussion" && name !== "truths") {
        stopClock();
    }
    if (!FIT_SCREENS.includes(name)) {
        document.documentElement.style.fontSize = ""; // undo fitToViewport
    }
    for (const id of SCREENS) {
        els[id].hidden = id !== name;
    }
    els.hero.hidden = GAME_SCREENS.includes(name);
    window.scrollTo(0, 0);
    focusTarget(name)?.focus({ preventScroll: true });
}

function tooSoon() {
    return Date.now() - screenShownAt < TAP_GUARD_MS;
}

function isText(value) {
    return typeof value === "string" && value.trim() !== "";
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
    syncScores(settings.players);
    renderMenu();
    showScreen("menu");
}

// Keep the points of players who are still in the game; new players start at 0.
function syncScores(players) {
    const next = {};
    for (const name of players) {
        next[name] = partyState.scores[name] || 0;
    }
    partyState.scores = next;
}

function describeTimer(seconds) {
    if (!seconds) return "no timer";
    return seconds % 60 === 0 ? `${seconds / 60} min` : `${seconds} sec`;
}

function renderMenu() {
    const s = partyState.settings;
    const parts = [`${s.players.length} players`, `${s.vibe} vibe`];
    if (s.theme) {
        parts.push(`theme: ${s.theme}`);
    }
    parts.push(`discussion: ${describeTimer(s.discussionSeconds)}`);
    parts.push(`critic ${s.critic_on ? "on" : "off"}`);
    els["menu-summary"].textContent = parts.join(" \u00b7 ");

    const n = partyState.usedItems.length;
    els["used-note"].textContent = n
        ? `${n} ${n === 1 ? "item" : "items"} used so far this session. They won't be repeated.`
        : "";

    const anyScore = s.players.some((name) => partyState.scores[name] > 0);
    els["scores-note"].textContent = anyScore
        ? "Scores: " + s.players.map((name) => `${name} ${partyState.scores[name] || 0}`).join(" \u00b7 ")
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
        // Listed explicitly: discussionSeconds is a browser-only setting.
        const data = await postRound({
            players: settings.players,
            vibe: settings.vibe,
            theme: settings.theme,
            critic_on: settings.critic_on,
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
        } else if (mode === "two_truths") {
            startTwoTruths(data.round);
        } else if (mode === "trivia") {
            startTrivia(data.round);
        } else {
            throw new Error(`Unknown game: ${mode}`);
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
        typeof round.discussion_question === "string" &&
        Number.isInteger(round.imposter_index) &&
        round.imposter_index >= 0 &&
        round.imposter_index < players.length;
    if (!ok) {
        throw new Error("The round came back incomplete. Please try again.");
    }
    imposterGame = {
        players,
        round,
        turn: 0, // whose card is being passed
        seconds: partyState.settings.discussionSeconds, // discussion length; 0 = no timer
        alive: players.map(() => true), // false once a player has been voted out
        out: [], // indexes of the players voted out, in order
        roundNo: 1, // which discussion and vote this is
        deadline: null, // end of the current discussion
        voted: false, // the current vote has been cast
    };
    showPassScreen();
}

function showPassScreen() {
    const { players, turn } = imposterGame;
    els["pass-step"].textContent = `Player ${turn + 1} of ${players.length}`;
    els["pass-name"].textContent = players[turn];
    showScreen("pass");
}

function revealCard() {
    // tooSoon(): the tap that hid the previous card must not also reveal the next one.
    if (!imposterGame || tooSoon()) return;
    const { players, round, turn } = imposterGame;
    const isImposter = turn === round.imposter_index;

    els["card-for"].textContent = players[turn];
    els["card-box"].classList.toggle("imposter", isImposter);
    els["card-role"].hidden = !isImposter;
    els["card-role"].textContent = isImposter ? "You are the IMPOSTER" : "";
    els["card-category"].textContent = round.category;
    els["card-detail-label"].textContent = isImposter ? "Your hint" : "Secret word";
    els["card-detail"].textContent = isImposter ? round.imposter_hint : round.secret_word;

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
    // tooSoon(): a double-tap on "Tap to reveal" must not hide the card before it is read.
    if (!imposterGame || tooSoon()) return;

    clearCard();
    imposterGame.turn += 1;
    if (imposterGame.turn >= imposterGame.players.length) {
        showDiscussion();
    } else {
        showPassScreen();
    }
}

// ---------- Imposter: discussion, vote, result ----------

function formatClock(totalSeconds) {
    const minutes = Math.floor(totalSeconds / 60);
    return `${minutes}:${String(totalSeconds % 60).padStart(2, "0")}`;
}

function stopClock() {
    clearInterval(clockTimer);
    clockTimer = null;
}

// Counts down to `deadline` in `timerEl`, showing `noteEl` once it hits 0:00. It is
// computed from the deadline (not by counting ticks) so it stays right even if the
// browser throttles timers in a background tab. `isActive` stops the clock as soon as
// the game it belongs to is over.
function runClock(deadline, timerEl, noteEl, isActive) {
    stopClock();
    const tick = () => {
        if (!isActive()) {
            stopClock();
            return;
        }
        const left = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
        timerEl.textContent = formatClock(left);
        timerEl.classList.toggle("timeup", left === 0);
        noteEl.hidden = left > 0;
        if (left === 0) {
            stopClock();
        }
    };
    clockTimer = setInterval(tick, 250);
    tick();
}

function aliveCount(game) {
    return game.alive.filter(Boolean).length;
}

function showDiscussion() {
    const game = imposterGame;
    const timed = game.seconds > 0;

    els["discussion-label"].textContent =
        game.roundNo > 1 ? `Discussion \u00b7 Round ${game.roundNo}` : "Discussion";
    els["discussion-category"].textContent = game.round.category;
    els["discussion-question"].textContent = game.round.discussion_question;

    // Who is out so far. This says nothing about who the imposter is.
    const out = game.out.map((i) => game.players[i]);
    els["discussion-out"].textContent = out.length
        ? `Out: ${out.join(", ")} \u00b7 ${aliveCount(game)} players still in`
        : "";
    els["discussion-out"].hidden = out.length === 0;

    els["discussion-timer"].hidden = !timed;
    els["discussion-note"].hidden = true;
    els["discussion-free"].hidden = timed;
    showScreen("discussion");

    if (!timed) {
        // No timer: the group presses "Ready to vote" whenever it is ready.
        stopClock();
        return;
    }
    // The deadline lives on the game, so coming back from the vote screen does not give
    // the group extra time. Each new round (after someone is voted out) starts fresh.
    if (!game.deadline) {
        game.deadline = Date.now() + game.seconds * 1000;
    }
    runClock(game.deadline, els["discussion-timer"], els["discussion-note"], () => imposterGame === game);
}

function showVote() {
    const game = imposterGame;
    if (!game || tooSoon()) return;
    game.voted = false;

    // Only players who are still in can be voted for.
    const buttons = [];
    game.players.forEach((name, index) => {
        if (!game.alive[index]) return;
        const button = document.createElement("button");
        button.type = "button";
        button.className = "vote-btn";
        button.dataset.index = String(index);
        button.textContent = name; // textContent: names are user input
        buttons.push(button);
    });
    els["vote-grid"].replaceChildren(...buttons);
    els["vote-hint"].textContent =
        aliveCount(game) <= FINAL_VOTE_PLAYERS
            ? "Final vote! If you pick the wrong person, the imposter gets away."
            : "Talk it over, then pick one player.";
    showScreen("vote");
}

function backToDiscussion() {
    if (!imposterGame || tooSoon()) return;
    showDiscussion();
}

function onVoteClick(event) {
    const button = event.target.closest(".vote-btn");
    if (!button || !imposterGame || imposterGame.voted || tooSoon()) return;
    imposterGame.voted = true;
    finishVote(Number(button.dataset.index));
}

// A wrong vote while more than FINAL_VOTE_PLAYERS are still in: that player is out, the
// imposter and the secret word stay hidden, and the group talks again.
function voteOut(votedIndex) {
    const game = imposterGame;
    const name = game.players[votedIndex];
    game.alive[votedIndex] = false;
    game.out.push(votedIndex);

    const left = game.players.filter((_, i) => game.alive[i]);
    els["eliminated-headline"].textContent = `\u{1F6AA} ${name} is out`;
    els["eliminated-line"].textContent = `${name} was not the imposter.`;
    els["eliminated-left"].textContent =
        `${left.length} players left. The imposter is still among you.`;
    els["eliminated-board"].replaceChildren(
        ...left.map((who) => {
            const item = document.createElement("li");
            const label = document.createElement("span");
            label.textContent = who; // textContent: names are user input
            item.append(label);
            return item;
        }),
    );
    showScreen("eliminated");
}

function keepTalking() {
    // tooSoon(): the tap that cast the vote must not also dismiss this screen.
    const game = imposterGame;
    if (!game || tooSoon()) return;
    game.roundNo += 1;
    game.deadline = null; // a fresh timer for the new discussion
    game.voted = false;
    showDiscussion();
}

// The vote is over: reveal the imposter and the word, award points, show the scoreboard.
// Caught: every other player (including anyone voted out earlier) gets POINTS_CAUGHT.
// Got away: the imposter gets POINTS_ESCAPED. A wrong vote with more than
// FINAL_VOTE_PLAYERS still in does not end the game; see voteOut().
function finishVote(votedIndex) {
    const game = imposterGame;
    const { players, round } = game;
    const imposterIndex = round.imposter_index;
    const imposterName = players[imposterIndex];
    const caught = votedIndex === imposterIndex;

    if (!caught && aliveCount(game) > FINAL_VOTE_PLAYERS) {
        voteOut(votedIndex);
        return;
    }

    const gains = players.map((_, i) => {
        if (caught) return i === imposterIndex ? 0 : POINTS_CAUGHT;
        return i === imposterIndex ? POINTS_ESCAPED : 0;
    });
    players.forEach((name, i) => {
        partyState.scores[name] = (partyState.scores[name] || 0) + gains[i];
    });

    const headline = els["result-headline"];
    headline.textContent = caught ? "\u{1F389} Caught!" : "\u{1F608} The imposter got away!";
    headline.classList.toggle("caught", caught);
    headline.classList.toggle("escaped", !caught);
    const earlier = game.out.map((i) => players[i]);
    els["result-voted"].textContent =
        `The group voted for ${players[votedIndex]}.` +
        (earlier.length ? ` Voted out earlier: ${earlier.join(", ")}.` : "");
    els["result-imposter"].textContent = imposterName;
    els["result-word"].textContent = round.secret_word;
    els["result-points"].textContent = caught
        ? `Every other player gets +${POINTS_CAUGHT}.`
        : `${imposterName} gets +${POINTS_ESCAPED}.`;

    els.scoreboard.replaceChildren(
        ...players.map((name, i) => {
            const item = document.createElement("li");
            const label = document.createElement("span");
            label.textContent = name;
            const total = document.createElement("span");
            total.className = "score-total";
            total.textContent = String(partyState.scores[name]);
            item.append(label, total);
            if (gains[i] > 0) {
                const gain = document.createElement("span");
                gain.className = "score-gain";
                gain.textContent = `+${gains[i]}`;
                item.append(gain);
            }
            return item;
        }),
    );

    imposterGame = null;
    renderMenu(); // so the menu shows the new scores
    showScreen("result");
}

function onResultBack() {
    // tooSoon(): a double-tap on a vote button must not skip straight past the reveal.
    if (tooSoon()) return;
    showScreen("menu");
}

// ---------- Two Truths and a Lie ----------
// The lie's position and the explanations stay in JS state until Reveal: while players
// vote, the page only holds the three statements.

// This screen's height depends on the player count and the text length, so it can't be
// sized with fixed breakpoints. Start from the normal responsive text size and shrink it
// one pixel at a time until the page stops scrolling (or the minimum is reached).
// Every size is in rem, so changing the root font size scales the whole screen.
function fitToViewport() {
    const root = document.documentElement;
    root.style.fontSize = "";
    let size = parseFloat(getComputedStyle(root).fontSize);
    while (root.scrollHeight > window.innerHeight && size > MIN_FIT_FONT_PX) {
        size -= 1;
        root.style.fontSize = `${size}px`;
    }
}

function startTwoTruths(round) {
    const players = [...partyState.settings.players];
    const threeTexts = (v) => Array.isArray(v) && v.length === 3 && v.every(isText);
    const ok =
        round &&
        isText(round.topic) &&
        threeTexts(round.statements) &&
        threeTexts(round.explanations) &&
        Number.isInteger(round.lie_index) &&
        round.lie_index >= 0 &&
        round.lie_index <= 2;
    if (!ok) {
        throw new Error("The round came back incomplete. Please try again.");
    }

    const game = {
        players,
        round,
        votes: players.map(() => null), // each player's pick (0-2), or null if none yet
        deadline: Date.now() + TRUTHS_SECONDS * 1000,
    };
    truthsGame = game;

    els["truths-topic"].textContent = round.topic;
    els["truth-cards"].replaceChildren(...round.statements.map(buildTruthCard));
    els["vote-rows"].replaceChildren(
        ...players.map((name, i) => buildVoteRow(name, i, ["1", "2", "3"], "which statement is the lie?")),
    );
    els["truths-timer"].hidden = false;
    els["truths-timer"].classList.remove("timeup");
    els["truths-note"].hidden = true;
    els["truths-reveal"].hidden = false;
    els["truths-back"].hidden = true;
    updateTruthsPrompt();

    showScreen("truths");
    fitToViewport();
    runClock(game.deadline, els["truths-timer"], els["truths-note"], () => truthsGame === game);
}

// Statements and names come from the model and the user, so they go in as text only.
function buildTruthCard(statement, index) {
    const card = document.createElement("article");
    card.className = "truth-card";

    const num = document.createElement("span");
    num.className = "truth-num";
    num.textContent = String(index + 1);

    const text = document.createElement("p");
    text.className = "truth-text";
    text.textContent = statement;

    // Filled in (and shown) only on Reveal.
    const verdict = document.createElement("p");
    verdict.className = "truth-verdict";
    verdict.hidden = true;
    const why = document.createElement("p");
    why.className = "truth-why";
    why.hidden = true;

    card.append(num, text, verdict, why);
    return card;
}

// One row per player with a button for each answer (`labels`). Used by Two Truths (1-3)
// and Trivia (A-D); `ask` completes the screen-reader label for the button group.
function buildVoteRow(name, playerIndex, labels, ask) {
    const row = document.createElement("div");
    row.className = "vote-row";
    row.dataset.player = String(playerIndex);

    const who = document.createElement("div");
    who.className = "vote-who";
    const label = document.createElement("span");
    label.className = "vote-name";
    label.textContent = name;
    const status = document.createElement("span");
    status.className = "vote-status";
    status.hidden = true;
    who.append(label, status);

    const group = document.createElement("div");
    group.className = "pick-group";
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", `${name}: ${ask}`);
    for (let pick = 0; pick < labels.length; pick++) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "pick-btn";
        button.dataset.pick = String(pick);
        button.textContent = labels[pick];
        button.setAttribute("aria-pressed", "false");
        group.append(button);
    }

    row.append(who, group);
    return row;
}

function updateTruthsPrompt() {
    const { votes } = truthsGame;
    const voted = votes.filter((v) => v !== null).length;
    els["truths-prompt"].textContent = `Which one is the lie? ${voted} of ${votes.length} voted.`;
}

// A player taps 1, 2 or 3 on their own row. They can change their pick until Reveal.
function onPickClick(event) {
    const button = event.target.closest(".pick-btn");
    const game = truthsGame;
    if (!button || !game) return;

    const row = button.closest(".vote-row");
    game.votes[Number(row.dataset.player)] = Number(button.dataset.pick);
    for (const other of row.querySelectorAll(".pick-btn")) {
        const on = other === button;
        other.classList.toggle("picked", on);
        other.setAttribute("aria-pressed", String(on));
    }
    updateTruthsPrompt();
}

// Show the lie (red) and the truths (green) with their explanations, and give
// POINTS_LIE_SPOTTED to every player who picked the lie. Players who did not vote get 0.
function revealTruths() {
    const game = truthsGame;
    // tooSoon(): a double-tap must not reveal before the screen has been seen.
    if (!game || tooSoon()) return;
    truthsGame = null; // also makes a second Reveal tap, or a late pick, do nothing
    stopClock();

    const { players, round, votes } = game;
    const lie = round.lie_index;
    const spotted = players.filter((_, i) => votes[i] === lie).length;
    players.forEach((name, i) => {
        if (votes[i] === lie) {
            partyState.scores[name] = (partyState.scores[name] || 0) + POINTS_LIE_SPOTTED;
        }
    });

    [...els["truth-cards"].children].forEach((card, i) => {
        const isLie = i === lie;
        card.classList.add(isLie ? "lie" : "truth");
        const verdict = card.querySelector(".truth-verdict");
        verdict.textContent = isLie ? "\u2717 The lie" : "\u2713 Truth"; // text, not just colour
        verdict.hidden = false;
        const why = card.querySelector(".truth-why");
        why.textContent = round.explanations[i];
        why.hidden = false;
    });

    [...els["vote-rows"].children].forEach((row, i) => {
        const pick = votes[i];
        const total = partyState.scores[players[i]] || 0;
        const right = pick === lie;
        row.classList.add(pick === null ? "novote" : right ? "right" : "wrong");
        for (const button of row.querySelectorAll(".pick-btn")) {
            button.disabled = true;
        }
        const status = row.querySelector(".vote-status");
        status.textContent =
            pick === null
                ? `No vote \u00b7 ${total} total`
                : right
                  ? `\u2713 +${POINTS_LIE_SPOTTED} \u00b7 ${total} total`
                  : `\u2717 +0 \u00b7 ${total} total`;
        status.hidden = false;
    });

    els["truths-prompt"].textContent =
        `The lie was statement ${lie + 1}. ${spotted} of ${players.length} players spotted it.`;
    els["truths-timer"].hidden = true;
    els["truths-note"].hidden = true;
    els["truths-reveal"].hidden = true;
    els["truths-back"].hidden = false;

    // Restart the tap guard so a double-tap on Reveal cannot also press Back to menu.
    screenShownAt = Date.now();
    renderMenu(); // so the menu shows the new scores
    fitToViewport(); // the explanations make the cards taller
    els["truths-back"].focus({ preventScroll: true });
}

// ---------- Custom Trivia ----------
// Five multiple-choice questions, one at a time. Each player taps A-D on their own row.
// Reveal shows the right answer and the fun fact and gives POINTS_TRIVIA_CORRECT to every
// player who picked it. The right answer stays in JS state until Reveal.

function startTrivia(round) {
    const players = [...partyState.settings.players];
    const choices = OPTION_LETTERS.length;
    const ok =
        round &&
        isText(round.theme) &&
        Array.isArray(round.questions) &&
        round.questions.length === TRIVIA_QUESTIONS &&
        round.questions.every(
            (q) =>
                q &&
                isText(q.question) &&
                Array.isArray(q.options) &&
                q.options.length === choices &&
                q.options.every(isText) &&
                Number.isInteger(q.correct_index) &&
                q.correct_index >= 0 &&
                q.correct_index < choices,
        );
    if (!ok) {
        throw new Error("The round came back incomplete. Please try again.");
    }

    triviaGame = {
        players,
        round,
        index: 0, // which question is showing
        answers: [], // each player's pick (0-3) for the current question, or null
        revealed: false,
        correct: players.map(() => 0), // questions each player has got right this round
    };
    showTriviaQuestion();
}

function showTriviaQuestion() {
    const game = triviaGame;
    const question = game.round.questions[game.index];
    game.answers = game.players.map(() => null);
    game.revealed = false;

    els["trivia-theme"].textContent = game.round.theme;
    els["trivia-step"].textContent = `${game.index + 1} of ${game.round.questions.length}`;
    els["trivia-question"].textContent = question.question;
    els["trivia-options"].replaceChildren(...question.options.map(buildOptionCard));
    els["trivia-rows"].replaceChildren(
        ...game.players.map((name, i) => buildVoteRow(name, i, OPTION_LETTERS, "which answer is correct?")),
    );
    els["trivia-fact"].hidden = true;
    els["trivia-fact"].textContent = "";
    els["trivia-reveal"].hidden = false;
    els["trivia-next"].hidden = true;
    updateTriviaPrompt();

    // showScreen restarts the tap guard, so the tap that pressed "Next question" cannot
    // also press Reveal on the new question.
    showScreen("trivia");
    fitToViewport();
}

// Answer text comes from the model, so it goes in as text only.
function buildOptionCard(text, index) {
    const card = document.createElement("article");
    card.className = "truth-card option-card";

    const letter = document.createElement("span");
    letter.className = "truth-num";
    letter.textContent = OPTION_LETTERS[index];

    const label = document.createElement("p");
    label.className = "truth-text";
    label.textContent = text;

    // Filled in (and shown) only on Reveal.
    const verdict = document.createElement("p");
    verdict.className = "truth-verdict";
    verdict.hidden = true;

    card.append(letter, label, verdict);
    return card;
}

function updateTriviaPrompt() {
    const answered = triviaGame.answers.filter((a) => a !== null).length;
    els["trivia-prompt"].textContent = `${answered} of ${triviaGame.players.length} answered.`;
}

// A player taps A-D on their own row. They can change their answer until Reveal.
function onTriviaPick(event) {
    const button = event.target.closest(".pick-btn");
    const game = triviaGame;
    if (!button || !game || game.revealed) return;

    const row = button.closest(".vote-row");
    game.answers[Number(row.dataset.player)] = Number(button.dataset.pick);
    for (const other of row.querySelectorAll(".pick-btn")) {
        const on = other === button;
        other.classList.toggle("picked", on);
        other.setAttribute("aria-pressed", String(on));
    }
    updateTriviaPrompt();
}

// Show the right answer (green, the rest dimmed) and the fun fact, and give
// POINTS_TRIVIA_CORRECT to every player who picked it. Players who did not answer get 0.
function revealTrivia() {
    const game = triviaGame;
    // tooSoon(): a double-tap on Next must not also reveal the next question's answer.
    if (!game || game.revealed || tooSoon()) return;
    game.revealed = true;

    const { players, round, answers } = game;
    const question = round.questions[game.index];
    const right = question.correct_index;
    let gotIt = 0;
    players.forEach((name, i) => {
        if (answers[i] === right) {
            partyState.scores[name] = (partyState.scores[name] || 0) + POINTS_TRIVIA_CORRECT;
            game.correct[i] += 1;
            gotIt += 1;
        }
    });

    [...els["trivia-options"].children].forEach((card, i) => {
        const isRight = i === right;
        card.classList.add(isRight ? "truth" : "dim");
        if (isRight) {
            const verdict = card.querySelector(".truth-verdict");
            verdict.textContent = "\u2713 Correct"; // text, not just colour
            verdict.hidden = false;
        }
    });

    [...els["trivia-rows"].children].forEach((row, i) => {
        const pick = answers[i];
        const total = partyState.scores[players[i]] || 0;
        const correct = pick === right;
        row.classList.add(pick === null ? "novote" : correct ? "right" : "wrong");
        for (const button of row.querySelectorAll(".pick-btn")) {
            button.disabled = true;
        }
        const status = row.querySelector(".vote-status");
        status.textContent =
            pick === null
                ? `No answer \u00b7 ${total} total`
                : correct
                  ? `\u2713 +${POINTS_TRIVIA_CORRECT} \u00b7 ${total} total`
                  : `\u2717 +0 \u00b7 ${total} total`;
        status.hidden = false;
    });

    if (isText(question.fun_fact)) {
        els["trivia-fact"].textContent = `\u{1F4A1} ${question.fun_fact}`;
        els["trivia-fact"].hidden = false;
    }
    els["trivia-prompt"].textContent =
        `The answer was ${OPTION_LETTERS[right]}. ${gotIt} of ${players.length} got it.`;

    const last = game.index === round.questions.length - 1;
    els["trivia-reveal"].hidden = true;
    els["trivia-next"].textContent = last ? "See results" : "Next question";
    els["trivia-next"].hidden = false;

    // Restart the tap guard so a double-tap on Reveal cannot also press Next.
    screenShownAt = Date.now();
    renderMenu(); // so the menu shows the new scores
    fitToViewport(); // the fun fact makes the screen taller
    els["trivia-next"].focus({ preventScroll: true });
}

function nextTrivia() {
    const game = triviaGame;
    if (!game || !game.revealed || tooSoon()) return;
    game.index += 1;
    if (game.index >= game.round.questions.length) {
        finishTrivia();
    } else {
        showTriviaQuestion();
    }
}

function finishTrivia() {
    const { players, round, correct } = triviaGame;
    const total = round.questions.length;
    const best = Math.max(...correct);
    const winners = players.filter((_, i) => correct[i] === best);

    let headline;
    if (best === 0) {
        headline = "Nobody got one right!";
    } else if (winners.length === 1) {
        headline = `\u{1F3C6} ${winners[0]} wins!`;
    } else {
        const lastWinner = winners[winners.length - 1];
        headline = `\u{1F3C6} ${winners.slice(0, -1).join(", ")} & ${lastWinner} tie!`;
    }
    els["triviaend-headline"].textContent = headline;
    els["triviaend-sub"].textContent =
        best === 0
            ? "Better luck next round."
            : `Top score: ${best} of ${total} correct. Totals include earlier rounds; +n is this round.`;

    // Best round first; players with the same score keep their original order.
    const order = players.map((_, i) => i).sort((a, b) => correct[b] - correct[a]);
    els["triviaend-board"].replaceChildren(
        ...order.map((i) => {
            const item = document.createElement("li");
            const name = document.createElement("span");
            name.textContent = players[i];
            const sessionTotal = document.createElement("span");
            sessionTotal.className = "score-total";
            sessionTotal.textContent = String(partyState.scores[players[i]] || 0);
            item.append(name, sessionTotal);
            if (correct[i] > 0) {
                const gain = document.createElement("span");
                gain.className = "score-gain";
                gain.textContent = `+${correct[i]}`;
                item.append(gain);
            }
            return item;
        }),
    );

    triviaGame = null;
    renderMenu();
    showScreen("triviaend");
}
