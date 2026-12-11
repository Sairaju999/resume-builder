(() => {
  const state = {
    mode: "update", // "update" | "create"
    lastResult: null,
    provider: "auto",
    modelName: "",
    apiKey: "",
  };

  // DOM refs
  const tabUpdate = document.getElementById("tabUpdate");
  const tabCreate = document.getElementById("tabCreate");
  const updateSection = document.getElementById("updateSection");
  const createSection = document.getElementById("createSection");

  const dropZone = document.getElementById("dropZone");
  const fileInput = document.getElementById("fileInput");
  const browseFileBtn = document.getElementById("browseFileBtn");
  const uploadStatus = document.getElementById("uploadStatus");
  const resumeText = document.getElementById("resumeText");
  const clearResumeBtn = document.getElementById("clearResumeBtn");

  const candName = document.getElementById("candName");
  const candEmail = document.getElementById("candEmail");
  const candLocation = document.getElementById("candLocation");
  const candYears = document.getElementById("candYears");
  const candSkills = document.getElementById("candSkills");
  const candNotes = document.getElementById("candNotes");
  const candEducation = document.getElementById("candEducation");

  const jobDescription = document.getElementById("jobDescription");
  const jdCharCount = document.getElementById("jdCharCount");
  const toneSelect = document.getElementById("toneSelect");
  const templateSelect = document.getElementById("templateSelect");
  const generateBtn = document.getElementById("generateBtn");
  const errorBanner = document.getElementById("errorBanner");

  const emptyState = document.getElementById("emptyState");
  const resultContainer = document.getElementById("resultContainer");
  const scoreRing = document.getElementById("scoreRing");
  const atsScoreValue = document.getElementById("atsScoreValue");
  const scoreDeltaBadge = document.getElementById("scoreDeltaBadge");
  const targetRoleLabel = document.getElementById("targetRoleLabel");
  const providerUsedLabel = document.getElementById("providerUsedLabel");
  const matchedChips = document.getElementById("matchedChips");
  const missingChips = document.getElementById("missingChips");
  const changesList = document.getElementById("changesList");
  const recommendationsList = document.getElementById("recommendationsList");

  const viewVisualBtn = document.getElementById("viewVisualBtn");
  const viewMarkdownBtn = document.getElementById("viewMarkdownBtn");
  const visualPreviewWrap = document.getElementById("visualPreviewWrap");
  const markdownWrap = document.getElementById("markdownWrap");
  const resumeSheet = document.getElementById("resumeSheet");
  const markdownOutput = document.getElementById("markdownOutput");

  const rescoreBtn = document.getElementById("rescoreBtn");
  const copyMdBtn = document.getElementById("copyMdBtn");
  const exportPdfBtn = document.getElementById("exportPdfBtn");
  const exportDocxBtn = document.getElementById("exportDocxBtn");
  const exportMdBtn = document.getElementById("exportMdBtn");
  const printBtn = document.getElementById("printBtn");

  // Settings Modal refs
  const loadSampleBtn = document.getElementById("loadSampleBtn");
  const settingsToggleBtn = document.getElementById("settingsToggleBtn");
  const settingsModal = document.getElementById("settingsModal");
  const closeSettingsBtn = document.getElementById("closeSettingsBtn");
  const saveSettingsBtn = document.getElementById("saveSettingsBtn");
  const providerSelect = document.getElementById("providerSelect");
  const modelNameInput = document.getElementById("modelNameInput");
  const apiKeyInput = document.getElementById("apiKeyInput");
  const envStatusBox = document.getElementById("envStatusBox");
  const providerStatusDot = document.getElementById("providerStatusDot");
  const providerStatusLabel = document.getElementById("providerStatusLabel");

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showError(msg) {
    if (!msg) {
      errorBanner.classList.add("hidden");
      errorBanner.textContent = "";
      return;
    }
    errorBanner.textContent = msg;
    errorBanner.classList.remove("hidden");
  }

  function setMode(mode) {
    state.mode = mode;
    tabUpdate.classList.toggle("active", mode === "update");
    tabCreate.classList.toggle("active", mode === "create");
    updateSection.classList.toggle("hidden", mode !== "update");
    createSection.classList.toggle("hidden", mode !== "create");
    generateBtn.textContent =
      mode === "update"
        ? "Tailor Resume to Job Description"
        : "Create Resume from Job Description";
    showError("");
  }

  tabUpdate.addEventListener("click", () => setMode("update"));
  tabCreate.addEventListener("click", () => setMode("create"));

  clearResumeBtn.addEventListener("click", () => {
    resumeText.value = "";
    uploadStatus.textContent = "";
  });

  jobDescription.addEventListener("input", () => {
    jdCharCount.textContent = `${jobDescription.value.length} chars`;
  });

  templateSelect.addEventListener("change", () => {
    resumeSheet.className = `resume-sheet template-${templateSelect.value}`;
  });

  // File upload & drag-drop
  browseFileBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    fileInput.click();
  });
  dropZone.addEventListener("click", () => fileInput.click());
  dropZone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });
  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("dragover");
  });
  dropZone.addEventListener("dragleave", () => dropZone.classList.remove("dragover"));
  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("dragover");
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFileUpload(e.dataTransfer.files[0]);
    }
  });
  fileInput.addEventListener("change", () => {
    if (fileInput.files && fileInput.files[0]) {
      handleFileUpload(fileInput.files[0]);
    }
  });

  async function handleFileUpload(file) {
    showError("");
    uploadStatus.textContent = `Parsing ${file.name}...`;
    const form = new FormData();
    form.append("file", file);

    try {
      const resp = await fetch("/api/parse-resume", { method: "POST", body: form });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.detail || "Failed to parse resume file.");
      }
      resumeText.value = data.extracted_text;
      const secs = data.detected_sections.length ? data.detected_sections.join(", ") : "text extracted";
      uploadStatus.textContent = `Loaded ${data.filename} (${secs})`;
    } catch (err) {
      uploadStatus.textContent = "";
      showError(err.message);
    } finally {
      fileInput.value = "";
    }
  }

  // Generate / Tailor
  generateBtn.addEventListener("click", async () => {
    showError("");
    const jd = jobDescription.value.trim();
    if (jd.length < 20) {
      showError("Please paste a Job Description (at least 20 characters).");
      return;
    }

    if (state.mode === "update" && !resumeText.value.trim()) {
      showError("Paste or upload your existing resume, or switch to 'Create From Job Description'.");
      return;
    }

    const payload = {
      job_description: jd,
      existing_resume_text: state.mode === "update" ? resumeText.value.trim() : null,
      candidate_profile:
        state.mode === "create"
          ? {
              full_name: candName.value.trim(),
              email: candEmail.value.trim(),
              location: candLocation.value.trim(),
              years_experience: candYears.value.trim(),
              skills: candSkills.value
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean),
              background_notes: candNotes.value.trim(),
              education_notes: candEducation.value.trim(),
            }
          : null,
      tone: toneSelect.value,
      provider: state.provider,
      model_name: state.modelName || null,
      api_key: state.apiKey || null,
      template: templateSelect.value,
    };

    generateBtn.disabled = true;
    const origLabel = generateBtn.textContent;
    generateBtn.textContent = state.mode === "update" ? "Tailoring Resume..." : "Generating Resume...";

    try {
      const resp = await fetch("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.detail || "Failed to generate resume.");
      }
      state.lastResult = data;
      renderResult(data);
    } catch (err) {
      showError(err.message);
    } finally {
      generateBtn.disabled = false;
      generateBtn.textContent = origLabel;
    }
  });

  function renderResult(data) {
    emptyState.classList.add("hidden");
    resultContainer.classList.remove("hidden");

    const { ats, resume, markdown, changes_made, provider_used } = data;
    scoreRing.style.setProperty("--pct", ats.score);
    atsScoreValue.textContent = `${ats.score}%`;

    if (ats.before_score !== null && ats.before_score !== undefined) {
      const diff = ats.score - ats.before_score;
      const sign = diff >= 0 ? "+" : "";
      scoreDeltaBadge.textContent = `${ats.before_score}% → ${ats.score}% (${sign}${diff}%)`;
      scoreDeltaBadge.classList.remove("hidden");
    } else {
      scoreDeltaBadge.classList.add("hidden");
    }

    targetRoleLabel.textContent = `Target: ${ats.target_role || "Role"}`;
    providerUsedLabel.textContent = `Engine: ${provider_used}`;

    const addedSet = new Set((ats.added_or_highlighted_keywords || []).map((k) => k.toLowerCase()));
    matchedChips.innerHTML = ats.matched_keywords.length
      ? ats.matched_keywords
          .map((kw) => {
            const cls = addedSet.has(kw.toLowerCase()) ? "chip chip-added" : "chip chip-match";
            const suffix = addedSet.has(kw.toLowerCase()) ? " ★" : "";
            return `<span class="${cls}">${esc(kw)}${suffix}</span>`;
          })
          .join("")
      : `<span class="muted">No direct keyword matches yet</span>`;

    missingChips.innerHTML = ats.missing_keywords.length
      ? ats.missing_keywords.map((kw) => `<span class="chip chip-miss">${esc(kw)}</span>`).join("")
      : `<span class="chip chip-match">All top keywords covered!</span>`;

    changesList.innerHTML = (changes_made || []).map((c) => `<li>${esc(c)}</li>`).join("");
    recommendationsList.innerHTML = (ats.recommendations || [])
      .map((r) => `<li>${esc(r)}</li>`)
      .join("");

    renderResumeSheet(resume);
    markdownOutput.value = markdown;
  }

  function renderResumeSheet(r) {
    const c = r.contact || {};
    const contactLine = [c.email, c.phone, c.location, c.linkedin, c.github, c.portfolio]
      .filter(Boolean)
      .map(esc)
      .join(" &nbsp;|&nbsp; ");

    let html = `<h1>${esc(c.full_name || "Candidate Name")}</h1>`;
    if (r.headline) html += `<div class="r-headline">${esc(r.headline)}</div>`;
    if (contactLine) html += `<div class="r-contact">${contactLine}</div>`;

    if (r.summary) {
      html += `<h2>Professional Summary</h2><p>${esc(r.summary)}</p>`;
    }
    if (r.skills && r.skills.length) {
      html += `<h2>Core Skills</h2><p>${r.skills.map(esc).join(" &bull; ")}</p>`;
    }
    if (r.experience && r.experience.length) {
      html += `<h2>Experience</h2>`;
      for (const exp of r.experience) {
        const dates = [exp.start_date, exp.end_date].filter(Boolean).join(" – ");
        const sub = [exp.company, exp.location].filter(Boolean).join(" | ");
        html += `<div class="r-item">
          <div class="r-item-head"><span>${esc(exp.role)}</span><span>${esc(dates)}</span></div>
          ${sub ? `<div class="r-item-sub">${esc(sub)}</div>` : ""}
          <ul>${(exp.bullets || []).map((b) => `<li>${esc(b)}</li>`).join("")}</ul>
        </div>`;
      }
    }
    if (r.projects && r.projects.length) {
      html += `<h2>Projects</h2>`;
      for (const proj of r.projects) {
        const stack = (proj.tech_stack || []).join(", ");
        html += `<div class="r-item">
          <div class="r-item-head"><span>${esc(proj.name)}</span><span>${esc(stack)}</span></div>
          <ul>${(proj.bullets || []).map((b) => `<li>${esc(b)}</li>`).join("")}</ul>
        </div>`;
      }
    }
    if (r.education && r.education.length) {
      html += `<h2>Education</h2>`;
      for (const edu of r.education) {
        const sub = [edu.institution, edu.location, edu.graduation_date].filter(Boolean).join(" | ");
        html += `<div class="r-item">
          <div class="r-item-head"><span>${esc(edu.degree)}</span></div>
          ${sub ? `<div class="r-item-sub">${esc(sub)}</div>` : ""}
          ${edu.details ? `<p>${esc(edu.details)}</p>` : ""}
        </div>`;
      }
    }
    if (r.certifications && r.certifications.length) {
      html += `<h2>Certifications</h2><ul>${r.certifications.map((cert) => `<li>${esc(cert)}</li>`).join("")}</ul>`;
    }

    resumeSheet.className = `resume-sheet template-${templateSelect.value}`;
    resumeSheet.innerHTML = html;
  }

  // Extract edited content from contenteditable sheet back into StructuredResume before export/rescore
  function syncEditedResume() {
    if (!state.lastResult) return null;
    const clone = JSON.parse(JSON.stringify(state.lastResult.resume));
    const h1 = resumeSheet.querySelector("h1");
    if (h1) clone.contact.full_name = h1.textContent.trim();
    const hl = resumeSheet.querySelector(".r-headline");
    if (hl) clone.headline = hl.textContent.trim();

    // Update summary & skills paragraphs if present right after their h2
    const headings = Array.from(resumeSheet.querySelectorAll("h2"));
    for (const h2 of headings) {
      const title = h2.textContent.trim().toLowerCase();
      const next = h2.nextElementSibling;
      if (title.includes("summary") && next && next.tagName === "P") {
        clone.summary = next.textContent.trim();
      } else if (title.includes("skills") && next && next.tagName === "P") {
        clone.skills = next.textContent
          .split(/•|,/)
          .map((s) => s.trim())
          .filter(Boolean);
      }
    }
    return clone;
  }

  rescoreBtn.addEventListener("click", async () => {
    const edited = syncEditedResume();
    if (!edited || !jobDescription.value.trim()) return;
    try {
      const resp = await fetch("/api/analyze-ats", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ job_description: jobDescription.value.trim(), resume: edited }),
      });
      if (!resp.ok) return;
      const ats = await resp.json();
      state.lastResult.resume = edited;
      state.lastResult.ats = ats;
      renderResult(state.lastResult);
    } catch (_) {
      // ignore transient error
    }
  });

  // View toggle
  viewVisualBtn.addEventListener("click", () => {
    viewVisualBtn.classList.add("active");
    viewMarkdownBtn.classList.remove("active");
    visualPreviewWrap.classList.remove("hidden");
    markdownWrap.classList.add("hidden");
  });
  viewMarkdownBtn.addEventListener("click", () => {
    viewMarkdownBtn.classList.add("active");
    viewVisualBtn.classList.remove("active");
    markdownWrap.classList.remove("hidden");
    visualPreviewWrap.classList.add("hidden");
  });

  copyMdBtn.addEventListener("click", async () => {
    if (!markdownOutput.value) return;
    await navigator.clipboard.writeText(markdownOutput.value);
    const orig = copyMdBtn.textContent;
    copyMdBtn.textContent = "Copied!";
    setTimeout(() => (copyMdBtn.textContent = orig), 1400);
  });

  async function downloadExport(format) {
    const edited = syncEditedResume();
    if (!edited) return;
    const resp = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        resume: edited,
        format,
        template: templateSelect.value,
      }),
    });
    if (!resp.ok) {
      showError("Export failed.");
      return;
    }
    const blob = await resp.blob();
    const disp = resp.headers.get("Content-Disposition") || "";
    const match = disp.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : `resume.${format === "markdown" ? "md" : format}`;

    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  exportPdfBtn.addEventListener("click", () => downloadExport("pdf"));
  exportDocxBtn.addEventListener("click", () => downloadExport("docx"));
  exportMdBtn.addEventListener("click", () => downloadExport("markdown"));
  printBtn.addEventListener("click", () => window.print());

  // Sample loader
  loadSampleBtn.addEventListener("click", () => {
    jobDescription.value = `Senior Backend Engineer (Python / Cloud)
Location: Remote

About the Role:
We are seeking a Senior Backend Engineer to design and scale distributed APIs and data pipelines powering our customer analytics platform.

Responsibilities:
- Architect and maintain high-throughput REST APIs and microservices using Python and FastAPI.
- Optimize PostgreSQL queries, Redis caching, and asynchronous event processing with Apache Kafka.
- Containerize and deploy workloads on AWS using Docker, Kubernetes, and Terraform.
- Partner with product and ML teams to integrate LLM and RAG workflows into production services.
- Champion unit testing (pytest), CI/CD via GitHub Actions, and observability with Prometheus and Grafana.

Qualifications:
- 4+ years of backend engineering experience in Python or Go.
- Strong experience with SQL, PostgreSQL, Docker, Kubernetes, and AWS.
- Track record of improving system latency, reliability, and developer velocity.`;
    jdCharCount.textContent = `${jobDescription.value.length} chars`;

    if (state.mode === "update") {
      resumeText.value = `Jordan Lee
Software Engineer
jordan.lee@example.com | (555) 234-8910 | Austin, TX | linkedin.com/in/jordanlee | github.com/jordanlee

Summary
Backend-focused engineer with 5 years of experience building web applications, database integrations, and cloud deployments.

Skills
Python, Flask, SQL, PostgreSQL, Docker, Git, Linux, REST APIs, Redis

Experience
Software Engineer | Nimbus Data Corp | Jan 2022 - Present
- Worked on customer analytics APIs in Python and FastAPI, handling 15M+ daily requests.
- Responsible for optimizing PostgreSQL schemas and Redis caching, cutting p95 latency by 42%.
- Helped with migrating legacy services to Docker containers on AWS and automating GitHub Actions CI/CD.
- Built unit testing suites in pytest achieving 90% coverage across core billing modules.

Junior Developer | BrightPath Labs | Jun 2020 - Dec 2021
- Developed internal reporting dashboards and ETL scripts using Python and SQL.
- Collaborated with frontend engineers to ship REST API endpoints on schedule.

Education
B.S. in Computer Science, University of Texas at Austin, 2020`;
      uploadStatus.textContent = "Sample resume loaded";
    } else {
      candName.value = "Jordan Lee";
      candEmail.value = "jordan.lee@example.com";
      candLocation.value = "Austin, TX";
      candYears.value = "5 years";
      candSkills.value = "Python, FastAPI, PostgreSQL, Redis, Docker, AWS, pytest";
      candNotes.value = "Built high-throughput Python APIs serving 15M requests/day\nOptimized PostgreSQL and Redis caching reducing latency by 42%\nDeployed containerized services on AWS with GitHub Actions CI/CD";
      candEducation.value = "B.S. in Computer Science, UT Austin";
    }
  });

  // Settings Modal & Health Check
  settingsToggleBtn.addEventListener("click", () => settingsModal.classList.remove("hidden"));
  closeSettingsBtn.addEventListener("click", () => settingsModal.classList.add("hidden"));
  saveSettingsBtn.addEventListener("click", () => {
    state.provider = providerSelect.value;
    state.modelName = modelNameInput.value.trim();
    state.apiKey = apiKeyInput.value.trim();
    const labelMap = {
      auto: "Engine: Auto",
      gemini: "Engine: Gemini",
      openai: "Engine: OpenAI",
      anthropic: "Engine: Claude",
      offline: "Engine: Offline ATS",
    };
    providerStatusLabel.textContent = labelMap[state.provider] || "Engine: Auto";
    settingsModal.classList.add("hidden");
  });

  async function checkHealth() {
    try {
      const resp = await fetch("/api/health");
      const data = await resp.json();
      const env = data.env_providers || {};
      const active = Object.entries(env)
        .filter(([, v]) => v)
        .map(([k]) => k.toUpperCase());
      if (active.length) {
        providerStatusDot.classList.add("ready");
        envStatusBox.textContent = `Server .env keys detected for: ${active.join(", ")}.`;
      } else {
        envStatusBox.textContent =
          "No server .env API keys detected. Using built-in Offline ATS Engine unless you enter a key above.";
      }
    } catch (_) {
      envStatusBox.textContent = "Could not reach backend health endpoint.";
    }
  }

  checkHealth();
})();
