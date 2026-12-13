// Ends an answer by itself, in a fair way, when the candidate stops talking.
// It only presses Done answering for her. Everything else stays in interview.js,
// and it uses names from there: stream, room, doneButton and STATES.
//
// The rules:
// - It starts watching only after she has spoken for 1 second, so thinking time is hers.
// - After 4 seconds of silence, a countdown shows over her camera: 3, 2, 1.
// - Any sound during the countdown cancels it.
// - Done answering and the 2:00 limit still work as before.

const SPEECH_LEVEL = 0.15; // louder than this counts as speaking (0 is silence, 1 is very loud)
const SPOKE_SECONDS = 1; // she must speak this long before we watch for silence
const SILENCE_SECONDS = 4; // silence before the countdown starts
const ENDS_IN_SECONDS = 3; // the countdown itself
const CHECK_MS = 100; // how often we listen to the microphone

let silenceAnalyser = null;
let silenceSamples = null;
let silenceTimer = null;

// How loud the microphone is right now, from 0 to 1, the same way the level bar measures it
function micLevel() {
  silenceAnalyser.getByteTimeDomainData(silenceSamples);
  let loudest = 0;
  for (const sample of silenceSamples) {
    loudest = Math.max(loudest, Math.abs(sample - 128));
  }
  return Math.min(1, loudest / 50);
}

// Show the countdown over the camera, and say it in the bar at the bottom too
function showEnding(left) {
  const number = document.getElementById("auto-stop-number");
  if (room.classList.contains("ending-soon") && number.textContent === String(left)) {
    return; // this number is already on the screen
  }
  room.classList.add("ending-soon");
  number.textContent = String(left);
  document.getElementById("status-sub").textContent =
    "Your answer ends in " + left + "… Keep talking to go on, or press Done answering.";
}

// She spoke again: hide the countdown and go back to the normal words
function hideEnding() {
  if (room.classList.contains("ending-soon")) {
    room.classList.remove("ending-soon");
    document.getElementById("status-sub").textContent = STATES.recording.sub;
  }
}

function watchForSilence() {
  if (!silenceAnalyser) {
    const audioContext = new AudioContext();
    audioContext.resume();
    silenceAnalyser = audioContext.createAnalyser();
    audioContext.createMediaStreamSource(stream).connect(silenceAnalyser);
    silenceSamples = new Uint8Array(silenceAnalyser.fftSize);
  }

  let spoke = 0; // seconds she has spoken in this answer
  let quiet = 0; // seconds of silence since she last spoke
  silenceTimer = setInterval(() => {
    if (micLevel() > SPEECH_LEVEL) {
      spoke += CHECK_MS / 1000;
      quiet = 0;
    } else {
      quiet += CHECK_MS / 1000;
    }

    if (spoke < SPOKE_SECONDS || quiet < SILENCE_SECONDS) {
      hideEnding();
      return;
    }
    const left = Math.ceil(SILENCE_SECONDS + ENDS_IN_SECONDS - quiet);
    if (left > 0) {
      showEnding(left);
    } else {
      stopWatching();
      doneButton.click();
    }
  }, CHECK_MS);
}

// Stop listening. The words at the bottom are already set by the next state.
function stopWatching() {
  clearInterval(silenceTimer);
  silenceTimer = null;
  room.classList.remove("ending-soon");
}

// Watch only while the page is recording an answer
new MutationObserver(() => {
  if (room.dataset.state === "recording" && !silenceTimer) {
    watchForSilence();
  } else if (room.dataset.state !== "recording") {
    stopWatching();
  }
}).observe(room, { attributes: true, attributeFilter: ["data-state"] });