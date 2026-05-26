const form = document.querySelector("#taskForm");
const sourceType = document.querySelector("#sourceType");
const sourceValues = document.querySelector("#sourceValues");
const linksField = document.querySelector("#linksField");
const uploadField = document.querySelector("#uploadField");
const uploadFiles = document.querySelector("#uploadFiles");
const engine = document.querySelector("#engine");
const languageCode = document.querySelector("#languageCode");
const transcriptPrefix = document.querySelector("#transcriptPrefix");
const audioPrefix = document.querySelector("#audioPrefix");
const saveMp3 = document.querySelector("#saveMp3");
const formMessage = document.querySelector("#formMessage");
const taskList = document.querySelector("#taskList");
const taskTemplate = document.querySelector("#taskTemplate");
const lastUpdated = document.querySelector("#lastUpdated");
const uploadHint = document.querySelector("#uploadHint");

const statusCounts = {
  queued: document.querySelector("#queuedCount"),
  running: document.querySelector("#runningCount"),
  done: document.querySelector("#doneCount"),
  failed: document.querySelector("#failedCount"),
};

function setMessage(text) {
  formMessage.textContent = text;
}

function toggleSourceMode() {
  const uploading = sourceType.value === "upload";
  linksField.classList.toggle("hidden", uploading);
  uploadField.classList.toggle("hidden", !uploading);
  uploadHint.textContent = uploading ? "Uploads are stored in GCS first" : "";
}

async function loadConfig() {
  const response = await fetch("/api/config");
  const config = await response.json();
  if (config.defaults.audio_prefix) audioPrefix.value = config.defaults.audio_prefix;
  if (config.defaults.transcript_prefix) transcriptPrefix.value = config.defaults.transcript_prefix;
}

async function submitLinks() {
  const values = sourceValues.value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  if (!values.length) {
    throw new Error("Add at least one link or folder path.");
  }
  const response = await fetch("/api/tasks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      source_type: sourceType.value,
      source_values: values,
      engine: engine.value,
      transcript_prefix: transcriptPrefix.value,
      audio_prefix: audioPrefix.value,
      language_code: languageCode.value,
      save_mp3: saveMp3.checked,
    }),
  });
  if (!response.ok) throw new Error((await response.json()).detail || "Could not queue task.");
  return response.json();
}

async function submitUploads() {
  if (!uploadFiles.files.length) {
    throw new Error("Choose at least one video.");
  }
  const data = new FormData();
  for (const file of uploadFiles.files) data.append("files", file);
  data.append("engine", engine.value);
  data.append("transcript_prefix", transcriptPrefix.value);
  data.append("audio_prefix", audioPrefix.value);
  data.append("language_code", languageCode.value);
  data.append("save_mp3", saveMp3.checked ? "true" : "false");

  const response = await fetch("/api/uploads", { method: "POST", body: data });
  if (!response.ok) throw new Error((await response.json()).detail || "Could not upload videos.");
  return response.json();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  setMessage("Adding task...");
  try {
    const result = sourceType.value === "upload" ? await submitUploads() : await submitLinks();
    setMessage(`Queued ${result.task_ids.length} task(s).`);
    sourceValues.value = "";
    uploadFiles.value = "";
    await loadTasks();
  } catch (error) {
    setMessage(error.message);
  }
});

sourceType.addEventListener("change", toggleSourceMode);
document.querySelector("#refreshButton").addEventListener("click", loadTasks);

function linkOrDash(uri) {
  if (!uri) return "—";
  if (uri.startsWith("gs://")) return uri;
  return `<a href="${uri}" target="_blank" rel="noreferrer">${uri}</a>`;
}

function renderTask(task) {
  const node = taskTemplate.content.firstElementChild.cloneNode(true);
  node.querySelector('[data-field="source"]').textContent = task.source_value;
  node.querySelector('[data-field="message"]').textContent = task.error || task.message || "";
  const status = node.querySelector('[data-field="status"]');
  status.textContent = task.status;
  status.classList.add(task.status);
  node.querySelector('[data-field="progress"]').style.width = `${task.progress || 0}%`;
  node.querySelector('[data-field="engine"]').textContent = task.engine;
  node.querySelector('[data-field="transcript"]').innerHTML = linkOrDash(task.transcript_uri || task.text_uri);
  node.querySelector('[data-field="mp3"]').innerHTML = linkOrDash(task.mp3_uri);
  return node;
}

async function loadTasks() {
  const response = await fetch("/api/tasks");
  const data = await response.json();
  for (const key of Object.keys(statusCounts)) {
    statusCounts[key].textContent = data.counts[key] || 0;
  }
  taskList.replaceChildren(...data.tasks.map(renderTask));
  lastUpdated.textContent = new Date().toLocaleTimeString();
}

toggleSourceMode();
loadConfig();
loadTasks();
setInterval(loadTasks, 4000);
