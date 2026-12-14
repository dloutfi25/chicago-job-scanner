// Chicago Job Scanner PWA front-end.
// Reads docs/jobs.json (written daily by main.py) and renders a mobile
// card list with search + focus filters. No scraping/backend calls happen
// here - this is a pure static viewer over data the Python scanner already
// collected from licensed APIs / employer ATS feeds.

let ALL_JOBS = [];
let activeFilter = "all";

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function jobMatchesFilter(job, filter) {
  if (filter === "all") return true;
  if (filter === "new") return !!job.is_new;
  return job.focus === filter;
}

function renderJobs() {
  const container = document.getElementById("jobList");
  const query = document.getElementById("search").value.trim().toLowerCase();

  const filtered = ALL_JOBS.filter((job) => {
    if (!jobMatchesFilter(job, activeFilter)) return false;
    if (!query) return true;
    const haystack = `${job.title} ${job.company}`.toLowerCase();
    return haystack.includes(query);
  });

  if (filtered.length === 0) {
    container.innerHTML = '<p class="empty">No jobs match right now. Try a different filter.</p>';
    return;
  }

  container.innerHTML = filtered
    .map((job) => {
      const tags = [];
      if (job.focus === "hybrid_chicago") tags.push('<span class="tag hybrid">&#9733; Hybrid Chicago</span>');
      else if (job.focus === "remote_midwest") tags.push('<span class="tag remote-mw">Remote (Midwest)</span>');
      else if (job.focus === "remote_us") tags.push('<span class="tag remote-mw">Remote (US)</span>');
      if (job.is_new) tags.push('<span class="tag new">New</span>');
      if (job.has_growth_signal) tags.push('<span class="tag growth">&#9733; Growth/Training</span>');
      if (job.tools && job.tools.length) {
        tags.push(`<span class="tag">${escapeHtml(job.tools.join(", "))}</span>`);
      }
      tags.push(`<span class="tag">${escapeHtml(job.source || "")}</span>`);

      return `<a class="job-card" href="${escapeHtml(job.url)}" target="_blank" rel="noopener">
        <div class="title">${escapeHtml(job.title)}</div>
        <div class="company">${escapeHtml(job.company)} &middot; ${escapeHtml(job.location || "")}</div>
        <div class="job-meta">${tags.join("")}</div>
      </a>`;
    })
    .join("");
}

function setActiveChip(filter) {
  activeFilter = filter;
  document.querySelectorAll(".chip").forEach((chip) => {
    chip.classList.toggle("active", chip.dataset.filter === filter);
  });
  renderJobs();
}

async function loadJobs() {
  const updatedEl = document.getElementById("updated");
  try {
    const resp = await fetch(`jobs.json?t=${Date.now()}`, { cache: "no-store" });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    ALL_JOBS = data.jobs || [];
    const generated = data.generated_at ? new Date(data.generated_at) : null;
    const newCount = ALL_JOBS.filter((j) => j.is_new).length;
    updatedEl.textContent = generated
      ? `Updated ${generated.toLocaleString()} · ${ALL_JOBS.length} jobs (${newCount} new)`
      : `${ALL_JOBS.length} jobs (${newCount} new)`;
    renderJobs();
  } catch (err) {
    updatedEl.textContent = "Could not load today's jobs - check connection.";
    document.getElementById("jobList").innerHTML =
      '<p class="empty">Unable to load job data right now.</p>';
    console.error(err);
  }
}

document.getElementById("search").addEventListener("input", renderJobs);
document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => setActiveChip(chip.dataset.filter));
});

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("service-worker.js").catch(() => {});
}

loadJobs();
