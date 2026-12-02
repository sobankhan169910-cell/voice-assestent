const recordButton = document.querySelector("#record-button");
const recordIcon = document.querySelector("#record-icon");
const recordLabel = document.querySelector("#record-label");
const tokenInput = document.querySelector("#api-token");
const statusMessage = document.querySelector("#status");
const transcription = document.querySelector("#transcription");
const copyButton = document.querySelector("#copy-button");
const characterCount = document.querySelector("#character-count");
const installButton = document.querySelector("#install-button");

let mediaRecorder = null;
let mediaStream = null;
let audioChunks = [];
let isRecording = false;
let isProcessing = false;
let installPrompt = null;
let maximumDurationTimer = null;

function setStatus(message, isError = false) {
  statusMessage.textContent = message;
  statusMessage.classList.toggle("error", isError);
}

function updateButtons() {
  recordButton.disabled = isProcessing || (!tokenInput.value.trim() && !isRecording);
  recordButton.classList.toggle("recording", isRecording);
  recordButton.classList.toggle("busy", isProcessing);
  recordButton.setAttribute("aria-pressed", String(isRecording));
  recordIcon.textContent = isRecording ? "■" : isProcessing ? "…" : "🎙";
  recordLabel.textContent = isRecording
    ? "ریکارڈنگ روکیں"
    : isProcessing
      ? "تحریر تیار ہو رہی ہے"
      : "ریکارڈنگ شروع کریں";
  copyButton.disabled = !transcription.value.trim();
}

function releaseMicrophone() {
  if (mediaStream) {
    mediaStream.getTracks().forEach((track) => track.stop());
    mediaStream = null;
  }
}

function encodeWav(audioBuffer) {
  const sampleCount = audioBuffer.length;
  const bytesPerSample = 2;
  const buffer = new ArrayBuffer(44 + sampleCount * bytesPerSample);
  const view = new DataView(buffer);

  function writeText(offset, value) {
    for (let index = 0; index < value.length; index += 1) {
      view.setUint8(offset + index, value.charCodeAt(index));
    }
  }

  writeText(0, "RIFF");
  view.setUint32(4, 36 + sampleCount * bytesPerSample, true);
  writeText(8, "WAVE");
  writeText(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, 16000, true);
  view.setUint32(28, 16000 * bytesPerSample, true);
  view.setUint16(32, bytesPerSample, true);
  view.setUint16(34, 16, true);
  writeText(36, "data");
  view.setUint32(40, sampleCount * bytesPerSample, true);

  const samples = audioBuffer.getChannelData(0);
  for (let index = 0; index < sampleCount; index += 1) {
    const sample = Math.max(-1, Math.min(1, samples[index]));
    const pcm = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
    view.setInt16(44 + index * bytesPerSample, pcm, true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}

async function convertToWav(recordingBlob) {
  const AudioContextConstructor = window.AudioContext || window.webkitAudioContext;
  const OfflineAudioContextConstructor =
    window.OfflineAudioContext || window.webkitOfflineAudioContext;
  if (!AudioContextConstructor || !OfflineAudioContextConstructor) {
    throw new Error("اس براؤزر میں آڈیو تبدیلی دستیاب نہیں۔");
  }

  const audioContext = new AudioContextConstructor();
  try {
    const encodedAudio = await recordingBlob.arrayBuffer();
    const decodedAudio = await audioContext.decodeAudioData(encodedAudio);
    const frameCount = Math.ceil(decodedAudio.duration * 16000);
    if (!frameCount || frameCount > 16000 * 60) {
      throw new Error("ریکارڈنگ ۶۰ سیکنڈ سے زیادہ نہیں ہو سکتی۔");
    }

    const offlineContext = new OfflineAudioContextConstructor(1, frameCount, 16000);
    const source = offlineContext.createBufferSource();
    source.buffer = decodedAudio;
    source.connect(offlineContext.destination);
    source.start();
    const resampledAudio = await offlineContext.startRendering();
    return encodeWav(resampledAudio);
  } finally {
    await audioContext.close();
  }
}

async function sendForTranscription(wavBlob) {
  const formData = new FormData();
  formData.append("audio", wavBlob, "recording.wav");

  const response = await fetch("/api/transcribe", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${tokenInput.value.trim()}`
    },
    body: formData,
    cache: "no-store"
  });

  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(result.detail || "آواز کی شناخت مکمل نہیں ہو سکی۔");
  }
  if (typeof result.text !== "string" || !result.text.trim()) {
    throw new Error("سرور سے قابلِ استعمال اردو متن موصول نہیں ہوا۔");
  }

  const existingText = transcription.value.trim();
  transcription.value = existingText
    ? `${existingText}\n${result.text}`
    : result.text;
  transcription.dispatchEvent(new Event("input", { bubbles: true }));
}

async function startRecording() {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    setStatus("مائیکروفون کے لیے محفوظ HTTPS ویب سائٹ درکار ہے۔", true);
    return;
  }
  if (!window.MediaRecorder) {
    setStatus("اس براؤزر میں آڈیو ریکارڈنگ دستیاب نہیں۔", true);
    return;
  }

  isProcessing = true;
  updateButtons();
  setStatus("مائیکروفون کی اجازت کا انتظار ہے…");

  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true
      }
    });

    const audioMimeType = [
      "audio/webm;codecs=opus",
      "audio/ogg;codecs=opus",
      "audio/mp4"
    ].find((type) => MediaRecorder.isTypeSupported(type));
    mediaRecorder = audioMimeType
      ? new MediaRecorder(mediaStream, { mimeType: audioMimeType })
      : new MediaRecorder(mediaStream);
    audioChunks = [];
    mediaRecorder.addEventListener("dataavailable", (event) => {
      if (event.data.size) {
        audioChunks.push(event.data);
      }
    });
    mediaRecorder.start();
    isRecording = true;
    isProcessing = false;
    maximumDurationTimer = window.setTimeout(() => {
      if (isRecording) {
        setStatus("ایک منٹ مکمل ہو گیا؛ ریکارڈنگ بند کی جا رہی ہے۔");
        void stopRecording();
      }
    }, 60_000);
    updateButtons();
    setStatus("ریکارڈنگ جاری ہے۔ مکمل ہونے پر بٹن دبائیں۔");
  } catch (error) {
    releaseMicrophone();
    isProcessing = false;
    updateButtons();
    setStatus(error.message || "مائیکروفون شروع نہیں ہو سکا۔", true);
  }
}

async function stopRecording() {
  if (!mediaRecorder || !isRecording) {
    return;
  }

  isRecording = false;
  isProcessing = true;
  window.clearTimeout(maximumDurationTimer);
  maximumDurationTimer = null;
  updateButtons();
  setStatus("آواز سے اردو تحریر بنائی جا رہی ہے…");

  const recorder = mediaRecorder;
  const stopped = new Promise((resolve, reject) => {
    recorder.addEventListener(
      "stop",
      () => resolve(new Blob(audioChunks, { type: recorder.mimeType })),
      { once: true }
    );
    recorder.addEventListener(
      "error",
      (event) => reject(event.error || new Error("ریکارڈنگ محفوظ نہیں ہو سکی۔")),
      { once: true }
    );
  });

  try {
    recorder.stop();
    const recordingBlob = await stopped;
    releaseMicrophone();
    const wavBlob = await convertToWav(recordingBlob);
    await sendForTranscription(wavBlob);
    setStatus("اردو متن تیار ہے۔ اسے تبدیل یا نقل کر سکتے ہیں۔");
  } catch (error) {
    releaseMicrophone();
    setStatus(error.message || "آواز کی شناخت مکمل نہیں ہو سکی۔", true);
  } finally {
    mediaRecorder = null;
    audioChunks = [];
    isProcessing = false;
    updateButtons();
  }
}

recordButton.addEventListener("click", () => {
  if (isRecording) {
    void stopRecording();
  } else {
    void startRecording();
  }
});

tokenInput.addEventListener("input", () => {
  updateButtons();
  if (tokenInput.value.trim()) {
    setStatus("تیار ہیں۔ ریکارڈنگ شروع کریں۔");
  }
});

transcription.addEventListener("input", () => {
  characterCount.textContent = `${transcription.value.length.toLocaleString("ur-PK")} حروف`;
  copyButton.disabled = !transcription.value.trim();
});

copyButton.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(transcription.value);
    setStatus("اردو متن نقل ہو گیا۔");
  } catch {
    setStatus("نقل نہیں ہو سکا۔ براؤزر کی کلپ بورڈ اجازت دیکھیں۔", true);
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
    navigator.serviceWorker.register("/sw.js").catch(() => {
      setStatus("آف لائن ایپ کی تیاری نہیں ہو سکی۔ دوبارہ لوڈ کریں۔", true);
    });
  });
}

window.addEventListener("pagehide", releaseMicrophone);

updateButtons();
