const micToggle = document.querySelector("#mic-toggle");
const micIcon = document.querySelector("#mic-icon");
const micLabel = document.querySelector("#mic-label");
const statusMessage = document.querySelector("#status");
const transcription = document.querySelector("#transcription");
const copyButton = document.querySelector("#copy-button");
const clearButton = document.querySelector("#clear-button");
const characterCount = document.querySelector("#character-count");
const installButton = document.querySelector("#install-button");

const SpeechRecognition =
  window.SpeechRecognition || window.webkitSpeechRecognition;
const recognition = SpeechRecognition ? new SpeechRecognition() : null;
let isListening = false;
let shouldListen = false;
let baseText = "";
let finalTranscript = "";
let interimTranscript = "";
let lastRecognitionError = "";
let installPrompt = null;

function setStatus(message, isError = false) {
  statusMessage.textContent = message;
  statusMessage.classList.toggle("error", isError);
}

function updateControls() {
  micToggle.classList.toggle("recording", isListening);
  micToggle.setAttribute("aria-pressed", String(isListening));
  micIcon.textContent = isListening ? "■" : "🎙";
  micLabel.textContent = isListening ? "Mic Off" : "Mic On";
  copyButton.disabled = !transcription.value.trim();
}

function joinText(...parts) {
  return parts.map((part) => part.trim()).filter(Boolean).join(" ");
}

function updateTranscription() {
  transcription.value = joinText(
    baseText,
    finalTranscript,
    interimTranscript
  );
  transcription.dispatchEvent(new Event("input", { bubbles: true }));
}

transcription.addEventListener("input", () => {
  characterCount.textContent = `${transcription.value.length.toLocaleString("ur-PK")} حروف`;
  copyButton.disabled = !transcription.value.trim();
});

if (recognition) {
  recognition.lang = "ur-PK";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;

  recognition.addEventListener("start", () => {
    isListening = true;
    lastRecognitionError = "";
    updateControls();
    setStatus("سن رہے ہیں… اردو میں بولیں۔");
  });

  recognition.addEventListener("result", (event) => {
    const results = Array.from(event.results);
    finalTranscript = results
      .filter((result) => result.isFinal)
      .map((result) => result[0].transcript)
      .join(" ");
    interimTranscript = results
      .filter((result) => !result.isFinal)
      .map((result) => result[0].transcript)
      .join(" ");
    updateTranscription();
    setStatus("سن رہے ہیں… اردو میں بولیں۔");
  });

  recognition.addEventListener("error", (event) => {
    const messages = {
      "not-allowed": "مائیکروفون کی اجازت نہیں ملی۔ براؤزر کی اجازتیں دیکھیں۔",
      "service-not-allowed": "اس براؤزر میں تقریر کی شناخت کی اجازت نہیں ہے۔",
      "audio-capture": "مائیکروفون نہیں ملا یا دستیاب نہیں ہے۔",
      network:
        "انٹرنیٹ یا تقریر کی شناخت کی سروس دستیاب نہیں۔ کنکشن چیک کریں، پھر Mic On دبائیں۔",
      "no-speech": "آواز نہیں ملی۔ دوبارہ کوشش کریں۔",
      "language-not-supported": "اس براؤزر میں اردو تقریر کی شناخت دستیاب نہیں۔"
    };
    lastRecognitionError =
      messages[event.error] || "تقریر کی شناخت شروع نہیں ہو سکی۔";
    if (
      event.error === "not-allowed" ||
      event.error === "service-not-allowed" ||
      event.error === "audio-capture" ||
      event.error === "network" ||
      event.error === "language-not-supported"
    ) {
      shouldListen = false;
    }
    setStatus(lastRecognitionError, true);
  });

  recognition.addEventListener("end", () => {
    isListening = false;
    interimTranscript = "";
    transcription.value = joinText(baseText, finalTranscript);
    transcription.dispatchEvent(new Event("input", { bubbles: true }));
    if (shouldListen) {
      try {
        recognition.start();
        return;
      } catch (error) {
        shouldListen = false;
        lastRecognitionError =
          error.name === "InvalidStateError"
            ? "تقریر کی شناخت پہلے سے چل رہی ہے۔"
            : "مائیکروفون دوبارہ شروع نہیں ہو سکا۔ براؤزر کی اجازتیں دیکھیں۔";
        setStatus(lastRecognitionError, true);
      }
    }
    updateControls();
    if (!lastRecognitionError) {
      setStatus(
        finalTranscript
          ? "سننا مکمل ہوا۔ متن تبدیل یا نقل کر سکتے ہیں۔"
          : "سننا بند ہو گیا۔ دوبارہ کوشش کرنے کے لیے Mic On دبائیں۔"
      );
    }
  });
} else {
  micToggle.disabled = true;
  setStatus(
    "اس براؤزر میں Web Speech API دستیاب نہیں۔ Chrome یا Edge کا تازہ ورژن آزمائیں۔",
    true
  );
}

micToggle.addEventListener("click", () => {
  if (!recognition) {
    return;
  }
  if (!window.isSecureContext) {
    setStatus("مائیکروفون کے لیے HTTPS یا localhost درکار ہے۔", true);
    return;
  }
  if (shouldListen) {
    shouldListen = false;
    recognition.stop();
    return;
  }

  shouldListen = true;
  baseText = transcription.value.trim();
  finalTranscript = "";
  interimTranscript = "";
  lastRecognitionError = "";
  try {
    recognition.start();
    setStatus("مائیکروفون شروع ہو رہا ہے…");
  } catch (error) {
    shouldListen = false;
    setStatus(
      error.name === "InvalidStateError"
        ? "تقریر کی شناخت پہلے سے چل رہی ہے۔"
        : "مائیکروفون شروع نہیں ہو سکا۔ براؤزر کی اجازتیں دیکھیں۔",
      true
    );
  }
});

copyButton.addEventListener("click", async () => {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(transcription.value);
    } else {
      transcription.select();
      if (!document.execCommand("copy")) {
        throw new Error("Copy command failed.");
      }
      transcription.setSelectionRange(
        transcription.value.length,
        transcription.value.length
      );
    }
    setStatus("اردو متن نقل ہو گیا۔");
  } catch {
    setStatus("نقل نہیں ہو سکا۔ براؤزر کی کلپ بورڈ اجازت دیکھیں۔", true);
  }
});

clearButton.addEventListener("click", () => {
  transcription.value = "";
  transcription.dispatchEvent(new Event("input", { bubbles: true }));
  setStatus("متن صاف کر دیا گیا۔");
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
      setStatus("آف لائن ایپ کی تیاری نہیں ہو سکی۔ دوبارہ لوڈ کریں۔", true);
    });
  });
}

updateControls();
