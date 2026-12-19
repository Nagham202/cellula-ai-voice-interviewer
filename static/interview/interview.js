// The interview id is the last part of the page address, for example /interview/demo1
const interviewId = location.pathname.split("/").pop();
const interviewI18n = window.INTERVIEW_I18N || {};
const tr = (text) => interviewI18n[text] || text;

function trf(text, values) {
  return Object.entries(values).reduce(
    (result, [key, value]) => result.replace(`{${key}}`, value),
    tr(text),
  );
}

// Camera and microphone. Every screen uses the same stream.
let stream = null;
let micHeard = false;

const devicesButton = document.getElementById("devices-button");
const devicesError = document.getElementById("devices-error");
const consent = document.getElementById("consent");
const startButton = document.getElementById("start-button");
const startError = document.getElementById("start-error");
const cameraWarning = document.getElementById("camera-warning");

// Show how loud the microphone is, many times a second, in a bar.
// onSound runs the first time we hear something clear.
function showLevel(levelBar, onSound) {
  const audioContext = new AudioContext();
  const analyser = audioContext.createAnalyser();
  audioContext.createMediaStreamSource(stream).connect(analyser);
  const samples = new Uint8Array(analyser.fftSize);

  function update() {
    analyser.getByteTimeDomainData(samples);
    let loudest = 0;
    for (const sample of samples) {
      loudest = Math.max(loudest, Math.abs(sample - 128));
    }
    const level = Math.min(1, loudest / 50);
    levelBar.style.width = Math.round(level * 100) + "%";
    if (level > 0.2 && onSound) {
      onSound();
      onSound = null;
    }
    requestAnimationFrame(update);
  }
  update();
}

async function turnOnDevices() {
  devicesError.hidden = true;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { width: 640, height: 480, frameRate: 15 },
      audio: true,
    });
  } catch (error) {
    if (error.name === "NotAllowedError") {
      devicesError.textContent = tr("The camera or microphone is blocked. Allow them from the icon in the address bar, then press Try again.");
    } else if (error.name === "NotFoundError") {
      devicesError.textContent = tr("We could not find a camera or microphone. Connect one, then press Try again.");
    } else {
      devicesError.textContent = tr("We could not turn on the camera and microphone. Close other apps that use them, then press Try again.");
    }
    devicesError.hidden = false;
    devicesButton.textContent = tr("Try again");
    return;
  }

  document.getElementById("lobby-video").srcObject = stream;
  devicesButton.hidden = true;
  setStatus("camera-status", tr("Working"));
  watchCamera(document.getElementById("lobby-video"));
  showLevel(document.getElementById("lobby-level"), () => {
    micHeard = true;
    setStatus("mic-status", tr("We can hear you"));
    updateStartButton();
  });
}

function setStatus(id, text) {
  const status = document.getElementById(id);
  status.textContent = text;
  status.classList.add("ok");
}

// A small copy of the camera picture, enough to judge if the camera is covered
const cameraCanvas = document.createElement("canvas");
cameraCanvas.width = 64;
cameraCanvas.height = 48;
const cameraContext = cameraCanvas.getContext("2d", { willReadFrequently: true });
cameraContext.imageSmoothingQuality = "high"; // shrink smoothly, so camera noise does not look like details

// A covered camera gives a picture that is very dark, or flat: one color with no details,
// whatever the color of the thing that covers it.
function cameraLooksCovered(video) {
  if (video.readyState < 2) return false; // no picture yet

  cameraContext.drawImage(video, 0, 0, cameraCanvas.width, cameraCanvas.height);
  const pixels = cameraContext.getImageData(0, 0, cameraCanvas.width, cameraCanvas.height).data;

  // How light each pixel is, from 0 (black) to 255 (white)
  const light = [];
  for (let i = 0; i < pixels.length; i += 4) {
    light.push((pixels[i] + pixels[i + 1] + pixels[i + 2]) / 3); // red, green and blue of one pixel
  }

  // Brightness: the average light of the whole picture
  let total = 0;
  for (const value of light) {
    total += value;
  }
  const brightness = total / light.length;

  // Details: how much each pixel differs from the pixel next to it.
  // A face and a room have edges everywhere. A covered lens looks almost the same everywhere.
  let change = 0;
  for (let i = 1; i < light.length; i++) {
    change += Math.abs(light[i] - light[i - 1]);
  }
  const details = change / (light.length - 1);

  return brightness < 15 || details < 3;
}

// Before the interview: check the camera once a second and warn the candidate.
// We only warn. We never stop them from starting.
function watchCamera(video) {
  const cameraStatus = document.getElementById("camera-status");
  const timer = setInterval(() => {
    if (document.getElementById("lobby").hidden) {
      clearInterval(timer); // the interview started, so stop checking here
      return;
    }
    const covered = cameraLooksCovered(video);
    cameraWarning.hidden = !covered;
    cameraStatus.textContent = tr(covered ? "Looks covered" : "Working");
    cameraStatus.className = covered ? "status warn" : "status ok";
  }, 1000);
}

// Start is allowed only when the camera works, we heard the microphone,
// and the candidate agreed to be recorded.
function updateStartButton() {
  startButton.disabled = !(stream && micHeard && consent.checked);
}

devicesButton.addEventListener("click", turnOnDevices);
consent.addEventListener("change", updateStartButton);
startButton.addEventListener("click", startInterview);
// ---------- Screen 2: the interview ----------

const room = document.getElementById("room");
const doneButton = document.getElementById("done-button");

const ANSWER_SECONDS = 120;
const COUNTDOWN_SECONDS = 5;
const ENDING_SECONDS = 10;

// What the bottom bar says in each state
const STATES = {
  speaking: { ai: tr("Speaking"), title: tr("Listen to the interviewer"), sub: tr("Didn't catch it? When it's your turn, just ask the interviewer to repeat or explain.") },
  countdown: { ai: tr("Listening"), title: tr("Get ready to answer"), sub: tr("Recording starts by itself in a few seconds.") },
  recording: { ai: tr("Listening"), title: tr("Your turn · Recording"), sub: tr("Speak naturally. Press Done answering when you finish. Up to 2:00.") },
  thinking: { ai: tr("Thinking"), title: tr("The interviewer is thinking"), sub: tr("This takes a few seconds.") },
  problem: { ai: tr("Waiting"), title: tr("Something went wrong"), sub: tr("Check your internet connection, then press Try again.") },
  ending: { ai: tr("Finished"), title: tr("The interview is ending"), sub: tr("Thank you. It will close by itself in a few seconds.") },
};

let recorder = null;
let chunks = [];
let answerTimer = null;
let fillerUrl = null;
let fillerEnded = Promise.resolve();
let currentAudio = null;
let interviewOver = false;
let pendingTurn = Promise.resolve();
let secondsUsed = 0; // how long the candidate has been answering
let secondsCovered = 0; // how many of those seconds the camera looked covered
let cameraCovered = 0; // the share of the last answer with the camera covered, from 0 to 1
let lastAnswer = null; // the last recording, kept so we can send it again
let answerId = ""; // a name for that recording, so the server never takes it twice
let retryAction = null; // what the Try again button does right now

// Draw the rays of the interviewer's ring once
const ring = document.getElementById("ring");
for (let i = 0; i < 56; i++) {
  const ray = document.createElement("span");
  ray.style.setProperty("--angle", (i * 360 / 56) + "deg");
  ray.style.setProperty("--length", (10 + (i * 37) % 25) + "px");
  ray.style.setProperty("--delay", ((i % 7) * 0.13) + "s");
  ring.appendChild(ray);
}

function setState(state) {
  room.dataset.state = state;
  document.getElementById("ai-state").textContent = STATES[state].ai;
  document.getElementById("status-title").textContent = STATES[state].title;
  document.getElementById("status-sub").textContent = STATES[state].sub;
  doneButton.disabled = state !== "recording";
}

function showProgress(turn) {
  const bars = document.getElementById("progress-bars");
  if (bars.children.length === 0) {
    for (let i = 0; i < turn.total; i++) {
      bars.appendChild(document.createElement("span"));
    }
  }
  for (let i = 0; i < turn.total; i++) {
    bars.children[i].className = i < turn.number - 1 || turn.done ? "done" : i === turn.number - 1 ? "now" : "";
  }
  const text = trf("Question {number} of {total}", { number: turn.number, total: turn.total });
  document.getElementById("progress-text").textContent = text;
  document.getElementById("ai-caption").textContent = text;
}

// Count down from `seconds`, show each number, then call `whenDone`
function countDown(seconds, whenDone) {
  if (interviewOver) return;
  document.getElementById("countdown-number").textContent = seconds;
  document.getElementById("indicator-number").textContent = seconds;
  if (seconds === 0) {
    whenDone();
    return;
  }
  setTimeout(() => countDown(seconds - 1, whenDone), 1000);
}

async function startInterview() {
  startButton.disabled = true;
  startButton.textContent = tr("Getting ready…");
  startError.hidden = true;

  let response = null;
  try {
    response = await fetch(`/interview/${interviewId}/start`, { method: "POST" });
  } catch (error) {
    // No reply at all: no internet, or the server is off. response stays null.
  }
  if (!response || !response.ok) {
    // The server's reply says why, for example "The interview link has expired"
    const detail = response ? await response.json().then((data) => data.detail).catch(() => "") : "";
    showStartProblem(response, detail);
    return;
  }

  const turn = await response.json();
  fillerUrl = turn.filler_url;
  document.getElementById("lobby").hidden = true;
  room.hidden = false;
  document.getElementById("room-video").srcObject = stream;
  showLevel(document.getElementById("room-level"));
  play(turn);
}

// Say why the interview did not start. Only a connection problem is fixed by trying again.
function showStartProblem(response, detail) {
  startButton.textContent = tr("Start interview");
  if (response && response.status === 404) {
    startError.textContent = tr("We could not find this interview. Open the full link from your email again.");
  } else if (response && response.status === 409 && String(detail).includes("expired")) {
    // 409 means the interview can't start: either its time is over, or it already ended
    startError.textContent = tr("This interview link has expired. Please contact the hiring team if you still want to interview.");
  } else if (response && response.status === 409) {
    startError.textContent = tr("This interview has already ended. You can close this page.");
  } else {
    startError.textContent = tr("We could not start the interview. Check your internet connection, then press Try again.");
    startButton.textContent = tr("Try again");
    startButton.disabled = false;
  }
  startError.hidden = false;
}
// Play what the interviewer says. Then the candidate answers, or the interview ends.
function play(turn) {
  if (interviewOver) return;
  showProgress(turn);
  setState("speaking");
  const audio = new Audio(turn.audio_url);
  currentAudio = audio;
  audio.onended = () => {
    if (turn.done) {
      setState("ending");
      countDown(ENDING_SECONDS, showFinished);
    } else {
      setState("countdown");
      countDown(COUNTDOWN_SECONDS, startRecording);
    }
  };
  // If the voice does not load or does not play, the candidate can try again
  const playFailed = () => showProblem(
    tr("The interviewer's voice did not play"),
    tr("Check your internet connection and your speakers, then press Try again."),
    () => play(turn),
  );
  audio.onerror = playFailed;
  // Play only when the whole file is loaded, so the first words are not cut
  audio.addEventListener("canplaythrough", () => audio.play().catch(playFailed), { once: true });
}

// A short "One moment." right after the candidate finishes, while the server works.
// fillerEnded lets us wait for it, so the next question never talks over it.
function sayFiller() {
  const filler = new Audio(fillerUrl);
  fillerEnded = new Promise((resolve) => {
    filler.onended = resolve;
    filler.onerror = resolve;
    filler.play().catch(resolve);
  });
}

function startRecording() {
  if (interviewOver) return;
  chunks = [];
  recorder = new MediaRecorder(stream, { videoBitsPerSecond: 250000 });
  recorder.ondataavailable = (event) => chunks.push(event.data);
  recorder.onstop = sendAnswer;
  recorder.start();
  setState("recording");

  secondsUsed = 0;
  secondsCovered = 0;
  showAnswerTime(secondsUsed);
  answerTimer = setInterval(() => {
    secondsUsed += 1;
    if (cameraLooksCovered(document.getElementById("room-video"))) {
      secondsCovered += 1;
    }
    showAnswerTime(secondsUsed);
    if (secondsUsed >= ANSWER_SECONDS) {
      stopRecording();
    }
  }, 1000);
}

function showAnswerTime(used) {
  const time = Math.floor(used / 60) + ":" + String(used % 60).padStart(2, "0");
  document.getElementById("rec-time").textContent = time;
  document.getElementById("status-title").textContent = trf("Your turn · Recording {time}", { time });
  document.getElementById("answer-used").style.width = (used / ANSWER_SECONDS * 100) + "%";
}

function stopRecording() {
  clearInterval(answerTimer);
  if (recorder.state === "recording") {
    sayFiller();
    recorder.stop(); // this calls sendAnswer when the file is ready
  }
}

// The recording is ready: keep it, give it a name, and send it
function sendAnswer() {
  lastAnswer = new Blob(chunks, { type: recorder.mimeType });
  answerId = String(Date.now());
  // For example 0.25 means the camera looked covered for a quarter of the answer
  cameraCovered = secondsUsed > 0 ? Math.round(secondsCovered / secondsUsed * 100) / 100 : 0;
  sendTurn();
}

// Send the kept recording. Try again calls this again with the same recording.
async function sendTurn() {
  setState("thinking");
  const form = new FormData();
  // Chrome records webm and Safari records mp4, so the file name says which one it really is
  const extension = lastAnswer.type.includes("mp4") ? ".mp4" : ".webm";
  form.append("file", lastAnswer, "answer" + extension);
  form.append("answer_id", answerId);
  form.append("camera_covered", cameraCovered);
  const request = fetch(`/interview/${interviewId}/turn`, { method: "POST", body: form });
  pendingTurn = request.catch(() => {});

  let response = null;
  try {
    response = await request;
  } catch (error) {
    // No reply at all: no internet, or the server is off. response stays null.
  }
  await fillerEnded;
  if (interviewOver) return;

  if (response && response.status === 409) {
    showFinished(); // the interview was already ended, for example in another tab
  } else if (!response || !response.ok) {
    showProblem(
      tr("Your answer was not sent"),
      tr("Check your internet connection, then press Try again. Your answer is kept, so you don't need to say it again."),
      sendTurn,
    );
  } else {
    play(await response.json());
  }
}

// Something went wrong: say what happened, and let the candidate try again
function showProblem(title, sub, retry) {
  if (interviewOver) return;
  setState("problem");
  document.getElementById("status-title").textContent = title;
  document.getElementById("status-sub").textContent = sub;
  retryAction = retry;
}

doneButton.addEventListener("click", stopRecording);
document.getElementById("retry-button").addEventListener("click", () => retryAction());

// ---------- Ending early, and help ----------

const endDialog = document.getElementById("end-dialog");
const helpDialog = document.getElementById("help-dialog");

// End now: stop the voice, the countdown and the recording, then tell the server
async function endInterview() {
  endDialog.close();
  interviewOver = true;
  if (currentAudio) currentAudio.pause();
  clearInterval(answerTimer);
  if (recorder && recorder.state === "recording") {
    recorder.onstop = null; // do not send half an answer
    recorder.stop();
  }
  // If an answer is still on its way to the server, let it arrive first,
  // so the server does not save it after the interview has ended
  await pendingTurn;
  // If the internet is off here, we still close the page.
  // The answers that were already sent stay saved.
  await fetch(`/interview/${interviewId}/end`, { method: "POST" }).catch(() => {});
  showFinished();
}

document.getElementById("end-button").addEventListener("click", () => {
  // After the closing words there is nothing left to lose, so we don't ask
  if (room.dataset.state === "ending") {
    endInterview();
  } else {
    endDialog.showModal();
  }
});
document.getElementById("keep-going").addEventListener("click", () => endDialog.close());
document.getElementById("confirm-end").addEventListener("click", endInterview);

document.getElementById("help-button").addEventListener("click", () => helpDialog.showModal());
document.getElementById("close-help").addEventListener("click", () => helpDialog.close());

// ---------- Screen 3: the end ----------

function showFinished() {
  interviewOver = true;
  stream.getTracks().forEach((track) => track.stop()); // turn the camera off
  room.hidden = true;
  document.getElementById("finished").hidden = false;
}
