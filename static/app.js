const micToggle = document.querySelector("#mic-toggle");
const micIcon = document.querySelector("#mic-icon");
const micLabel = document.querySelector("#mic-label");
const micStatus = document.querySelector("#status");
const lastCommand = document.querySelector("#last-command");
const parsedAction = document.querySelector("#parsed-action");
const parsedTarget = document.querySelector("#parsed-target");
const parsedDetails = document.querySelector("#parsed-details");
const actionStatus = document.querySelector("#action-status");
const actionLink = document.querySelector("#action-link");
const speechStatus = document.querySelector("#speech-status");
const responseAudio = document.querySelector("#response-audio");
const actionLog = document.querySelector("#action-log-list");
const textCommandForm = document.querySelector("#text-command-form");
const textCommandInput = document.querySelector("#text-command-input");
const installButton = document.querySelector("#install-button");

const SpeechRecognition =
  window.SpeechRecognition || window.webkitSpeechRecognition;
const recognition = SpeechRecognition ? new SpeechRecognition() : null;
const MAX_LOG_ENTRIES = 12;
const COMMAND_DEBOUNCE_MS = 700;

let isListening = false;
let shouldListen = false;
let lastRecognitionError = "";
let installPrompt = null;
let pendingFinalSegments = [];
let processedFinalIndexes = new Set();
let commandTimer = null;
let latestRequestId = 0;

function setMicStatus(message, isError = false) {
  micStatus.textContent = message;
  micStatus.classList.toggle("error", isError);
}

function setActionStatus(message, isError = false) {
  actionStatus.textContent = message;
  actionStatus.classList.toggle("error", isError);
}

function updateMicControls() {
  micToggle.classList.toggle("recording", isListening);
  micToggle.setAttribute("aria-pressed", String(isListening));
  micIcon.textContent = isListening ? "■" : "🎙";
  micLabel.textContent = isListening ? "Stop listening" : "Start listening";
}

function appendLog(message, level = "info") {
  const entry = document.createElement("li");
  const time = document.createElement("time");
  const detail = document.createElement("span");

  time.textContent = new Date().toLocaleTimeString("en-US", {
    hour: "2-digit",
    minute: "2-digit"
  });
  detail.textContent = message;
  entry.className = `log-entry log-${level}`;
  entry.append(time, detail);
  actionLog.append(entry);

  while (actionLog.children.length > MAX_LOG_ENTRIES) {
    actionLog.firstElementChild.remove();
  }
  actionLog.scrollTop = actionLog.scrollHeight;
}

function actionName(action) {
  const labels = {
    search_file: "Search file",
    mobile_control: "Mobile control",
    open_app: "Open app",
    manage_file: "Manage file",
    send_whatsapp: "WhatsApp message",
    play_youtube: "Search YouTube",
    close_app: "Close app",
    system_control: "System control",
    greeting_status: "Greeting or status",
    unrecognized: "Command not recognized",
  };
  return labels[action] || "Unknown action";
}

function actionLinkFor(result) {
  const isAndroid = /Android/i.test(navigator.userAgent);
  if (isAndroid && result.android_intent) {
    return result.android_intent;
  }
  return result.url || "";
}

function showActionLink(result) {
  const href = actionLinkFor(result);
  actionLink.hidden = true;
  actionLink.removeAttribute("href");
  if (!href) {
    return;
  }

  actionLink.href = href;
  if (result.action === "send_whatsapp") {
    actionLink.textContent = "Open WhatsApp message helper";
  } else if (result.action === "open_app") {
    actionLink.textContent = `Open ${result.app_name}`;
  } else if (result.action === "play_youtube") {
    actionLink.textContent = "Open YouTube results";
  } else {
    actionLink.textContent = `Open ${result.target} search`;
  }
  actionLink.hidden = false;
}

function executeSupportedAction(result) {
  if (result.requires_confirmation || typeof result.url !== "string") {
    return;
  }

  const url = result.url;
  if (!url.startsWith("https://")) {
    setActionStatus("Only HTTPS action links can be opened automatically.", true);
    return;
  }

  const status =
    result.action === "play_youtube"
      ? "Opening YouTube..."
      : "Opening requested page...";
  setActionStatus(status);
  window.location.assign(url);
}

function renderCommandResult(result) {
  const action = actionName(result.action);
  const target = result.target || "—";
  const details = [];
  const entityLabels = {
    file_name: "File",
    app_name: "App",
    folder: "Folder",
    contact: "Contact",
    message: "Message",
    query: "Search",
    new_name: "New name",
    action_level: "Level",
    file_type: "File type",
    toggle_state: "State"
  };
  for (const [name, value] of Object.entries(result.entities || {})) {
    details.push(`${entityLabels[name] || name}: ${value}`);
  }
  if (typeof result.confidence === "number") {
    details.push(`Confidence: ${Math.round(result.confidence * 100)}%`);
  }
  if (result.requires_confirmation) {
    details.push("Confirmation required");
  }

  lastCommand.textContent = result.command || "Unclear command";
  parsedAction.textContent = action;
  parsedTarget.textContent = `Target device: ${target}`;
  parsedDetails.textContent = details.join(" · ");
  setActionStatus(
    result.status || "Action ready.",
    result.action === "unrecognized"
  );
  showActionLink(result);
  showVoiceResponse(result);
  appendLog(
    `${action} · ${target} — ${result.status || "Action ready."}`,
    result.action === "unrecognized" ? "warning" : "success"
  );
  executeSupportedAction(result);
}

function clearVoiceResponse() {
  responseAudio.pause();
  responseAudio.removeAttribute("src");
  responseAudio.load();
  responseAudio.hidden = true;
  speechStatus.hidden = true;
  speechStatus.classList.remove("error");
  speechStatus.textContent = "";
}

function showVoiceResponse(result) {
  if (result.audio_base64) {
    responseAudio.src = `data:audio/mpeg;base64,${result.audio_base64}`;
    responseAudio.hidden = false;
    speechStatus.classList.remove("error");
    speechStatus.textContent = "Preparing voice response...";
    speechStatus.hidden = false;
    responseAudio.play().then(
      () => {
        speechStatus.textContent = "Playing the voice response.";
      },
      () => {
        speechStatus.textContent = "Voice response ready. Press Play to listen.";
      }
    );
    return;
  }

  if (result.audio_error) {
    speechStatus.textContent = `Voice output unavailable: ${result.audio_error}`;
    speechStatus.hidden = false;
    speechStatus.classList.add("error");
    appendLog(speechStatus.textContent, "warning");
  }
}

responseAudio.addEventListener("error", () => {
  speechStatus.textContent = "The browser could not play the voice response.";
  speechStatus.hidden = false;
  speechStatus.classList.add("error");
});

async function submitCommand(command) {
  const requestId = ++latestRequestId;
  clearVoiceResponse();
  lastCommand.textContent = "Processing command locally...";
  parsedAction.textContent = "Local classifier";
  parsedTarget.textContent = "Target device: pending";
  parsedDetails.textContent = "";
  actionLink.hidden = true;
  setActionStatus("Classifying intent and extracting entities locally.");
  appendLog("Command sent to the local processor.", "pending");

  let failureMessage = "Could not process the command locally.";
  try {
    const response = await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command })
    });
    const result = await response.json();
    if (!response.ok) {
      failureMessage = result.error || failureMessage;
      throw new Error("The request failed.");
    }
    if (requestId === latestRequestId) {
      renderCommandResult(result);
    }
  } catch {
    if (requestId === latestRequestId) {
      lastCommand.textContent = "Command processing failed.";
      parsedAction.textContent = "Request error";
      parsedTarget.textContent = "Target device: local processor";
      setActionStatus(failureMessage, true);
      actionLink.hidden = true;
    }
    appendLog(failureMessage, "error");
  }
}

textCommandForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const command = textCommandInput.value.trim();
  if (!command) {
    return;
  }
  textCommandInput.value = "";
  submitCommand(command);
});

function flushPendingCommand() {
  if (commandTimer !== null) {
    window.clearTimeout(commandTimer);
    commandTimer = null;
  }
  const command = pendingFinalSegments.join(" ").trim();
  pendingFinalSegments = [];
  if (command) {
    submitCommand(command);
  }
}

function queueFinalizedSpeech(text) {
  const segment = text.trim();
  if (!segment) {
    return;
  }
  pendingFinalSegments.push(segment);
  if (commandTimer !== null) {
    window.clearTimeout(commandTimer);
  }
  commandTimer = window.setTimeout(flushPendingCommand, COMMAND_DEBOUNCE_MS);
}

if (recognition) {
  recognition.lang = "en-US";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;

  recognition.addEventListener("start", () => {
    isListening = true;
    lastRecognitionError = "";
    processedFinalIndexes = new Set();
    updateMicControls();
    setMicStatus("Listening. Speak in English or Roman Urdu.");
  });

  recognition.addEventListener("result", (event) => {
    const firstChangedIndex = Number.isInteger(event.resultIndex)
      ? event.resultIndex
      : 0;
    for (let index = firstChangedIndex; index < event.results.length; index += 1) {
      const result = event.results[index];
      if (!result.isFinal || processedFinalIndexes.has(index)) {
        continue;
      }
      processedFinalIndexes.add(index);
      queueFinalizedSpeech(result[0].transcript);
    }
  });

  recognition.addEventListener("error", (event) => {
    const messages = {
      "not-allowed": "Microphone permission was denied.",
      "service-not-allowed": "Speech recognition is not allowed in this browser.",
      "audio-capture": "No microphone is available.",
      network: "The speech-recognition network service is unavailable.",
      "no-speech": "No speech was detected. Try again.",
      "language-not-supported": "English speech recognition is not supported."
    };
    lastRecognitionError =
      messages[event.error] || "Speech recognition could not continue.";
    if (
      event.error === "not-allowed" ||
      event.error === "service-not-allowed" ||
      event.error === "audio-capture" ||
      event.error === "network" ||
      event.error === "language-not-supported"
    ) {
      shouldListen = false;
    }
    setMicStatus(lastRecognitionError, true);
  });

  recognition.addEventListener("end", () => {
    flushPendingCommand();
    isListening = false;
    if (shouldListen) {
      try {
        recognition.start();
        return;
      } catch (error) {
        shouldListen = false;
        lastRecognitionError =
          error.name === "InvalidStateError"
            ? "Speech recognition is already running."
            : "The microphone could not be restarted.";
        setMicStatus(lastRecognitionError, true);
      }
    }
    updateMicControls();
    if (lastRecognitionError) {
      setMicStatus(lastRecognitionError, true);
    } else {
      setMicStatus("Microphone is off. Press the button to listen.");
    }
  });
} else {
  micToggle.disabled = true;
  setMicStatus(
    "English speech recognition is unavailable in this browser.",
    true
  );
}

micToggle.addEventListener("click", () => {
  if (!recognition) {
    return;
  }
  if (!window.isSecureContext) {
    setMicStatus("A secure website address is required for the microphone.", true);
    return;
  }
  if (shouldListen) {
    shouldListen = false;
    recognition.stop();
    return;
  }

  shouldListen = true;
  processedFinalIndexes = new Set();
  lastRecognitionError = "";
  try {
    recognition.start();
    setMicStatus("Starting microphone...");
  } catch (error) {
    shouldListen = false;
    setMicStatus(
      error.name === "InvalidStateError"
        ? "Speech recognition is already running."
        : "The microphone could not start.",
      true
    );
  }
});

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
  installButton.hidden = false;
});

installButton.addEventListener("click", async () => {
  if (!installPrompt) {
    return;
  }
  installPrompt.prompt();
  await installPrompt.userChoice;
  installPrompt = null;
  installButton.hidden = true;
});

if ("serviceWorker" in navigator && window.isSecureContext) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/service-worker.js").catch(() => {
      setMicStatus("The offline app could not be prepared. Reload the page.", true);
    });
  });
}

updateMicControls();
