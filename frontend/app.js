(() => {
  const STORAGE_KEY = "lms_rag_sessions_v1";
  const SETTINGS_KEY = "lms_rag_settings_v1";
  const THEME_KEY = "lms_rag_theme_v1";

  const defaultBaseUrl =
    window.location.protocol === "file:" ? "http://127.0.0.1:8000" : window.location.origin;

  const els = {
    healthDot: document.getElementById("healthDot"),
    healthText: document.getElementById("healthText"),
    chatTitle: document.getElementById("chatTitle"),
    sessionMeta: document.getElementById("sessionMeta"),
    tabLearningHub: document.getElementById("tabLearningHub"),
    tabFullChat: document.getElementById("tabFullChat"),
    courseProgressPct: document.getElementById("courseProgressPct"),
    themeToggleBtn: document.getElementById("themeToggleBtn"),
    themeIcon: document.getElementById("themeIcon"),
    themeLabel: document.getElementById("themeLabel"),
    switchCourseBtn: document.getElementById("switchCourseBtn"),
    openKbDrawerBtn: document.getElementById("openKbDrawerBtn"),
    userBadge: document.getElementById("userBadge"),
    mobilePaneBar: document.getElementById("mobilePaneBar"),
    learningHubView: document.getElementById("learningHubView"),
    fullChatView: document.getElementById("fullChatView"),

    // Learning Hub panes
    roadmapPanel: document.getElementById("roadmapPanel"),
    lessonPane: document.getElementById("lessonPane"),
    hubChatCard: document.getElementById("hubChatCard"),

    // Roadmap rail
    roadmapCountLabel: document.getElementById("roadmapCountLabel"),
    roadmapPanelBar: document.getElementById("roadmapPanelBar"),
    weakOnlyToggle: document.getElementById("weakOnlyToggle"),
    roadmapTree: document.getElementById("roadmapTree"),

    // Center Lesson stage
    activeNodeCategory: document.getElementById("activeNodeCategory"),
    courseSubtitle: document.getElementById("courseSubtitle"),
    activeNodeTitle: document.getElementById("activeNodeTitle"),
    activeNodeDesc: document.getElementById("activeNodeDesc"),
    markCompleteBtn: document.getElementById("markCompleteBtn"),
    activeNodeStatusSelect: document.getElementById("activeNodeStatusSelect"),
    assessmentAlert: document.getElementById("assessmentAlert"),
    assessmentAlertText: document.getElementById("assessmentAlertText"),
    practiceWeakBtn: document.getElementById("practiceWeakBtn"),
    videoStage: document.getElementById("videoStage"),
    notesTabSummary: document.getElementById("notesTabSummary"),
    notesTabFiles: document.getElementById("notesTabFiles"),
    resourcesCountBadge: document.getElementById("resourcesCountBadge"),
    notesSummaryPanel: document.getElementById("notesSummaryPanel"),
    notesFilesPanel: document.getElementById("notesFilesPanel"),
    courseOverview: document.getElementById("courseOverview"),
    groundedSummaryBox: document.getElementById("groundedSummaryBox"),
    groundedSummaryText: document.getElementById("groundedSummaryText"),
    videoLinksSection: document.getElementById("videoLinksSection"),
    videoLinksBox: document.getElementById("videoLinksBox"),
    s3ResourcesSection: document.getElementById("s3ResourcesSection"),
    s3ResourcesBox: document.getElementById("s3ResourcesBox"),
    noResourcesMsg: document.getElementById("noResourcesMsg"),

    // AI Tutor right rail
    newChatBtn: document.getElementById("newChatBtn"),
    hubSessionSelect: document.getElementById("hubSessionSelect"),
    tutorScopeLabel: document.getElementById("tutorScopeLabel"),
    hubMessages: document.getElementById("hubMessages"),
    hubChatForm: document.getElementById("hubChatForm"),
    hubQueryInput: document.getElementById("hubQueryInput"),
    hubCharCount: document.getElementById("hubCharCount"),
    hubSendBtn: document.getElementById("hubSendBtn"),
    hubStopBtn: document.getElementById("hubStopBtn"),

    // Full Chat view
    chatHistoryRail: document.getElementById("chatHistoryRail"),
    fullNewChatBtn: document.getElementById("fullNewChatBtn"),
    closeHistoryBtn: document.getElementById("closeHistoryBtn"),
    toggleHistoryBtn: document.getElementById("toggleHistoryBtn"),
    fullChatSessionTitle: document.getElementById("fullChatSessionTitle"),
    sessionList: document.getElementById("sessionList"),
    messages: document.getElementById("messages"),
    emptyState: document.getElementById("emptyState"),
    chatForm: document.getElementById("chatForm"),
    queryInput: document.getElementById("queryInput"),
    charCount: document.getElementById("charCount"),
    sendBtn: document.getElementById("sendBtn"),
    stopBtn: document.getElementById("stopBtn"),

    // KB Drawer & Settings
    kbDrawer: document.getElementById("kbDrawer"),
    closeKbDrawerBtn: document.getElementById("closeKbDrawerBtn"),
    uploadForm: document.getElementById("uploadForm"),
    uploadCourseName: document.getElementById("uploadCourseName"),
    fileInput: document.getElementById("fileInput"),
    fileNameDisplay: document.getElementById("fileNameDisplay"),
    uploadBtn: document.getElementById("uploadBtn"),
    extractBtn: document.getElementById("extractBtn"),
    generateCourseInput: document.getElementById("generateCourseInput"),
    generateRoadmapBtn: document.getElementById("generateRoadmapBtn"),
    generateAllRoadmapsBtn: document.getElementById("generateAllRoadmapsBtn"),
    deleteCollectionBtn: document.getElementById("deleteCollectionBtn"),
    kbStatus: document.getElementById("kbStatus"),
    apiBaseInput: document.getElementById("apiBaseInput"),
    userIdInput: document.getElementById("userIdInput"),
    lmsNameInput: document.getElementById("lmsNameInput"),
    languageInput: document.getElementById("languageInput"),

    // Onboarding modal
    onboardingModal: document.getElementById("onboardingModal"),
    loginStep: document.getElementById("loginStep"),
    courseQuestionStep: document.getElementById("courseQuestionStep"),
    loginForm: document.getElementById("loginForm"),
    loginUserId: document.getElementById("loginUserId"),
    loginUserName: document.getElementById("loginUserName"),
    onboardingForm: document.getElementById("onboardingForm"),
    courseSearchInput: document.getElementById("courseSearchInput"),
    courseSuggestionChips: document.getElementById("courseSuggestionChips"),
    skillLevelPills: document.getElementById("skillLevelPills"),
    learningGoalInput: document.getElementById("learningGoalInput"),
    closeOnboardingBtn: document.getElementById("closeOnboardingBtn"),
    onboardingSubmitBtn: document.getElementById("onboardingSubmitBtn"),
    onboardingStatus: document.getElementById("onboardingStatus"),
  };

  let state = {
    sessions: loadJson(STORAGE_KEY, []),
    activeSessionId: null,
    mode: "hub",
    mobilePane: "lesson",
    settings: loadJson(SETTINGS_KEY, {
      apiBase: defaultBaseUrl,
      userId: "",
      userName: "",
      lmsName: "",
      language: "English",
    }),
    sending: false,
    abortController: null,
    roadmap: null,
    activeNodeId: null,
    weakOnly: false,
    suggestions: [],
    selectedSkillLevel: "beginner",
  };

  function loadJson(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  }

  function saveSessions() {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state.sessions));
  }

  function saveSettings() {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(state.settings));
  }

  function getApiBase() {
    return (state.settings.apiBase || defaultBaseUrl).replace(/\/+$/, "");
  }

  function generateUuid() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
      return window.crypto.randomUUID();
    }
    return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
      const r = (Math.random() * 16) | 0;
      const v = c === "x" ? r : (r & 0x3) | 0x8;
      return v.toString(16);
    });
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatInlineMarkdown(text) {
    let html = escapeHtml(text);
    html = html.replace(/`([^`]+)`/g, '<code class="rag-code">$1</code>');
    html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a class="rag-link" href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    return html;
  }

  function formatRagContent(rawText) {
    const lines = String(rawText || "").split(/\r?\n/);
    const out = [];
    let inList = false;
    let inSubList = false;
    let inCodeBlock = false;
    let codeLines = [];

    const closeSubList = () => {
      if (inSubList) {
        out.push("</ul>");
        inSubList = false;
      }
    };
    const closeList = () => {
      closeSubList();
      if (inList) {
        out.push("</ul>");
        inList = false;
      }
    };

    for (const rawLine of lines) {
      const trimmed = rawLine.trim();

      if (trimmed.startsWith("```")) {
        closeList();
        if (!inCodeBlock) {
          inCodeBlock = true;
          codeLines = [];
        } else {
          out.push(`<pre class="rag-pre"><code>${escapeHtml(codeLines.join("\n"))}</code></pre>`);
          inCodeBlock = false;
          codeLines = [];
        }
        continue;
      }

      if (inCodeBlock) {
        codeLines.push(rawLine);
        continue;
      }

      if (!trimmed) {
        closeList();
        continue;
      }

      const mdHeading = trimmed.match(/^#{1,3}\s+(.+)$/);
      const boldHeading = trimmed.match(/^\*{2,3}(.+?)\*{2,3}$/);

      if (trimmed.startsWith("## ") && inList) {
        if (!inSubList) {
          out.push('<ul class="rag-sublist">');
          inSubList = true;
        }
        out.push(`<li>${formatInlineMarkdown(trimmed.slice(3).trim())}</li>`);
      } else if (mdHeading) {
        closeList();
        out.push(`<h4 class="rag-heading">${formatInlineMarkdown(mdHeading[1].trim())}</h4>`);
      } else if (boldHeading) {
        closeList();
        out.push(`<h4 class="rag-heading">${formatInlineMarkdown(boldHeading[1].trim())}</h4>`);
      } else if (trimmed.startsWith("-- ") || /^[-*]\s+/.test(trimmed) || /^\d+\.\s+/.test(trimmed)) {
        closeSubList();
        if (!inList) {
          out.push('<ul class="rag-list">');
          inList = true;
        }
        const itemText = trimmed.replace(/^(--|[-*]|\d+\.)\s+/, "");
        out.push(`<li>${formatInlineMarkdown(itemText)}</li>`);
      } else {
        closeList();
        out.push(`<p class="rag-para">${formatInlineMarkdown(trimmed)}</p>`);
      }
    }

    if (inCodeBlock && codeLines.length) {
      out.push(`<pre class="rag-pre"><code>${escapeHtml(codeLines.join("\n"))}</code></pre>`);
    }
    closeList();
    return out.join("") || `<p class="rag-para">${escapeHtml(rawText)}</p>`;
  }

  function getActiveSession() {
    return state.sessions.find((s) => s.sessionId === state.activeSessionId) || null;
  }

  function createSession() {
    if (state.sending && state.abortController) {
      state.abortController.abort();
    }
    const session = {
      sessionId: generateUuid(),
      title: "New Conversation",
      messages: [],
      createdAt: new Date().toISOString(),
    };
    state.sessions.unshift(session);
    state.activeSessionId = session.sessionId;
    saveSessions();
    renderSessions();
    renderChat();
  }

  function setMode(mode) {
    state.mode = mode === "chat" ? "chat" : "hub";
    const isHub = state.mode === "hub";
    els.learningHubView.hidden = !isHub;
    els.fullChatView.hidden = isHub;
    els.mobilePaneBar.hidden = !isHub;
    els.tabLearningHub.classList.toggle("active", isHub);
    els.tabFullChat.classList.toggle("active", !isHub);
    els.tabLearningHub.setAttribute("aria-selected", String(isHub));
    els.tabFullChat.setAttribute("aria-selected", String(!isHub));

    const session = getActiveSession();
    els.chatTitle.textContent = isHub
      ? (state.roadmap ? state.roadmap.title : "Learning Hub")
      : (session ? session.title : "New Conversation");
    renderChat();
  }

  function setMobilePane(pane) {
    state.mobilePane = pane;
    const map = {
      roadmap: els.roadmapPanel,
      lesson: els.lessonPane,
      tutor: els.hubChatCard,
    };
    Object.entries(map).forEach(([key, el]) => {
      if (el) el.classList.toggle("active-mobile-pane", key === pane);
    });
    els.mobilePaneBar.querySelectorAll(".mobile-pane-tab").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.pane === pane);
    });
  }

  function setNotesTab(tabName) {
    const isSummary = tabName === "summary";
    els.notesSummaryPanel.hidden = !isSummary;
    els.notesFilesPanel.hidden = isSummary;
    els.notesTabSummary.classList.toggle("active", isSummary);
    els.notesTabFiles.classList.toggle("active", !isSummary);
    els.notesTabSummary.setAttribute("aria-selected", String(isSummary));
    els.notesTabFiles.setAttribute("aria-selected", String(!isSummary));
  }

  function renderSessions() {
    els.sessionList.innerHTML = "";
    els.hubSessionSelect.innerHTML = "";

    for (const session of state.sessions) {
      const title = session.title || "New Conversation";

      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "session-item" + (session.sessionId === state.activeSessionId ? " active" : "");
      btn.textContent = title;
      btn.title = title;
      btn.addEventListener("click", () => {
        if (state.sending) return;
        state.activeSessionId = session.sessionId;
        els.chatHistoryRail.classList.remove("open");
        renderSessions();
        renderChat();
      });
      li.appendChild(btn);
      els.sessionList.appendChild(li);

      const opt = document.createElement("option");
      opt.value = session.sessionId;
      opt.textContent = title.length > 26 ? `${title.slice(0, 24)}…` : title;
      opt.selected = session.sessionId === state.activeSessionId;
      els.hubSessionSelect.appendChild(opt);
    }
  }

  function renderSourcesInto(container, sources) {
    container.innerHTML = "";
    if (!sources || sources.length === 0) {
      container.hidden = true;
      return;
    }
    container.hidden = false;
    for (const src of sources) {
      const label = src.title || src.heading || src.chapter || src.id || "Source";
      const tag = src.id ? `${src.id} ` : "";
      if (src.source_url) {
        const link = document.createElement("a");
        link.className = "source-chip";
        link.href = src.source_url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.innerHTML = `<span>${escapeHtml(tag + label)}</span><span class="source-sub">↗</span>`;
        container.appendChild(link);
      } else {
        const span = document.createElement("span");
        span.className = "source-chip";
        span.textContent = tag + label;
        container.appendChild(span);
      }
    }
  }

  function buildMessageEl(msg) {
    const wrapper = document.createElement("article");
    wrapper.className = `message ${msg.role}` + (msg.isError ? " error" : "");

    const bubble = document.createElement("div");
    bubble.className = "bubble" + (msg.streaming ? " streaming" : "");
    if (msg.role === "user") {
      bubble.textContent = msg.content;
    } else if (msg.streaming && !msg.content) {
      bubble.innerHTML = `<span class="typing">${escapeHtml(msg.statusText || "Thinking...")}</span>`;
    } else {
      bubble.innerHTML = formatRagContent(msg.content);
    }
    wrapper.appendChild(bubble);

    const sourcesBox = document.createElement("div");
    sourcesBox.className = "sources-box";
    renderSourcesInto(sourcesBox, msg.sources);
    wrapper.appendChild(sourcesBox);

    return { wrapper, bubble, sourcesBox };
  }

  function renderMessagesInto(container, messages, emptyPlaceholderEl = null) {
    container.innerHTML = "";
    if (!messages || messages.length === 0) {
      if (emptyPlaceholderEl) {
        container.appendChild(emptyPlaceholderEl);
        emptyPlaceholderEl.hidden = false;
      } else {
        container.innerHTML = '<div class="typing">Ask a question or click Explain Simply / Quiz Me below to start chatting on this topic.</div>';
      }
      return;
    }
    for (const msg of messages) {
      container.appendChild(buildMessageEl(msg).wrapper);
    }
    container.scrollTop = container.scrollHeight;
  }

  function renderChat() {
    const session = getActiveSession();
    const sessionTitle = session ? session.title : "New Conversation";
    els.sessionMeta.textContent = session ? `Session ${session.sessionId.slice(0, 8)}` : "";
    els.fullChatSessionTitle.textContent = sessionTitle;
    if (state.mode === "chat") {
      els.chatTitle.textContent = sessionTitle;
    }
    const msgs = session ? session.messages : [];
    renderMessagesInto(els.messages, msgs, els.emptyState);
    renderMessagesInto(els.hubMessages, msgs, null);
  }

  async function checkHealth() {
    try {
      const res = await fetch(`${getApiBase()}/`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      els.healthDot.className = "dot online";
      els.healthText.textContent = data.status ? `API ${data.status}` : "API Online";
    } catch {
      els.healthDot.className = "dot offline";
      els.healthText.textContent = "API Offline";
    }
  }

  function setKbStatus(text, kind = "") {
    els.kbStatus.textContent = text;
    els.kbStatus.className = `kb-status ${kind}`.trim();
  }

  function getActiveNode() {
    if (!state.roadmap || !Array.isArray(state.roadmap.nodes)) return null;
    return state.roadmap.nodes.find((n) => n.id === state.activeNodeId) || state.roadmap.nodes[0] || null;
  }

  function syncMarkCompleteButton(status) {
    const isDone = status === "completed";
    els.markCompleteBtn.textContent = isDone ? "Completed ✓" : "Mark Complete ✓";
    els.markCompleteBtn.classList.toggle("btn-primary", !isDone);
    els.markCompleteBtn.classList.toggle("btn-secondary", isDone);
  }

  function renderRoadmap() {
    const rm = state.roadmap;
    if (!rm) {
      els.chatTitle.textContent = state.mode === "hub" ? "Learning Hub" : els.chatTitle.textContent;
      els.courseSubtitle.textContent = "Click Switch Course to choose what you want to learn";
      els.courseOverview.textContent = "";
      els.courseProgressPct.textContent = "0%";
      els.roadmapCountLabel.textContent = "0 / 0 completed";
      els.roadmapPanelBar.style.width = "0%";
      els.roadmapTree.innerHTML = "";
      els.assessmentAlert.hidden = true;
      return;
    }

    const details = rm.course_details || {};
    const summary = rm.summary || {
      total_nodes: (rm.nodes || []).length,
      completed_count: 0,
      progress_percent: 0,
      weak_topics: [],
    };
    els.courseSubtitle.textContent = `${details.level || "Beginner"} · ${details.estimated_hours || 12} hrs`;
    els.courseOverview.textContent = details.overview || "";
    els.courseProgressPct.textContent = `${summary.completed_count}/${summary.total_nodes} · ${summary.progress_percent}%`;
    els.roadmapCountLabel.textContent = `${summary.completed_count} of ${summary.total_nodes} completed`;
    els.roadmapPanelBar.style.width = `${summary.progress_percent}%`;
    if (state.mode === "hub") {
      els.chatTitle.textContent = rm.title || "Learning Hub";
    }
    if (!els.generateCourseInput.value.trim() && rm.title) {
      els.generateCourseInput.value = rm.title;
    }

    const weakTopics = summary.weak_topics || [];
    if (weakTopics.length > 0) {
      els.assessmentAlert.hidden = false;
      els.assessmentAlertText.textContent = `Needs Review — Weak topics: ${weakTopics.join(", ")}`;
    } else {
      els.assessmentAlert.hidden = true;
    }

    const nodes = (rm.nodes || []).filter((n) => !state.weakOnly || n.assessment_badge === "needs_review");
    els.roadmapTree.innerHTML = "";
    if (nodes.length === 0) {
      els.roadmapTree.innerHTML = '<p class="muted-empty" style="padding: 12px;">No topics match the current filter.</p>';
      return;
    }

    const sortedNodes = [...nodes].sort((a, b) => {
      const la = Number.isFinite(Number(a.level)) ? Number(a.level) : 999;
      const lb = Number.isFinite(Number(b.level)) ? Number(b.level) : 999;
      return la - lb;
    });

    let lastGroup = "";
    let groupIndex = 0;

    for (const node of sortedNodes) {
      const groupName = (node.category || "Module").trim();
      if (groupName !== lastGroup) {
        groupIndex += 1;
        lastGroup = groupName;
        const lbl = document.createElement("div");
        lbl.className = "roadmap-group-label";
        lbl.textContent = `${String(groupIndex).padStart(2, "0")} · ${groupName}`;
        els.roadmapTree.appendChild(lbl);
      }

      const status = node.status || "pending";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "roadmap-node" + (node.id === state.activeNodeId ? " active" : "");

      const dotGlyph = status === "completed" ? "✓" : status === "skipped" ? "–" : "";
      const statusText = status.replace("_", " ");
      const formattedStatus = statusText.charAt(0).toUpperCase() + statusText.slice(1);

      let rightDot = "";
      if (node.assessment_badge === "needs_review") {
        rightDot = '<span class="step-warn-dot" title="Needs Review"></span>';
      } else if (node.assessment_badge === "mastered") {
        rightDot = '<span class="step-mastered-dot" title="Mastered"></span>';
      }

      btn.innerHTML = `
        <span class="step-dot ${escapeHtml(status)}" aria-hidden="true">${dotGlyph}</span>
        <span class="step-body">
          <div class="roadmap-node-title">${escapeHtml(node.title)}</div>
          <div class="roadmap-node-meta">${escapeHtml(formattedStatus)}</div>
        </span>
        ${rightDot}
      `;
      btn.addEventListener("click", () => {
        selectRoadmapNode(node.id);
        setMobilePane("lesson");
      });
      els.roadmapTree.appendChild(btn);
    }
  }

  function renderNodeDetails(detail) {
    const node = detail ? detail.node : getActiveNode();
    if (!node) return;

    const status = node.status || "pending";
    els.activeNodeCategory.textContent = node.category || "Topic";
    els.activeNodeTitle.textContent = node.title;
    els.activeNodeDesc.textContent = node.description || "";
    els.activeNodeStatusSelect.value = status;
    syncMarkCompleteButton(status);
    els.tutorScopeLabel.textContent = `Scoped to: ${node.title}`;

    // Video player
    const videos = (detail && detail.youtube_videos) || node.youtube_videos || [];
    const primaryVideo = videos.find((v) => v.video_id) || videos[0] || null;
    if (primaryVideo && primaryVideo.video_id) {
      const linkBar = primaryVideo.url
        ? `<div class="video-stage-bar"><span class="video-stage-title">${escapeHtml(primaryVideo.title || node.title)}</span><a class="video-stage-link" href="${escapeHtml(primaryVideo.url)}" target="_blank" rel="noopener noreferrer">Watch on YouTube ↗</a></div>`
        : "";
      els.videoStage.innerHTML = `<iframe src="https://www.youtube-nocookie.com/embed/${encodeURIComponent(primaryVideo.video_id)}" title="${escapeHtml(primaryVideo.title || node.title)}" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe>${linkBar}`;
    } else if (primaryVideo && primaryVideo.url) {
      els.videoStage.innerHTML = `<div class="video-placeholder"><strong>${escapeHtml(primaryVideo.title || node.title)}</strong><a class="source-chip" href="${escapeHtml(primaryVideo.url)}" target="_blank" rel="noopener noreferrer">Open YouTube Tutorial ↗</a></div>`;
    } else {
      els.videoStage.innerHTML = '<div class="video-placeholder">No video attached for this topic yet.</div>';
    }

    // Video & reference links
    els.videoLinksBox.innerHTML = "";
    let refCount = 0;
    for (const vid of videos) {
      if (!vid.url) continue;
      refCount += 1;
      const a = document.createElement("a");
      a.className = "source-chip";
      a.href = vid.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.innerHTML = `<span>▶ ${escapeHtml(vid.title || "Watch Video")}</span><span class="source-sub">${escapeHtml(vid.duration || "YouTube")} ↗</span>`;
      els.videoLinksBox.appendChild(a);
    }
    const extLinks = (detail && detail.external_links) || node.external_links || [];
    for (const link of extLinks) {
      if (!link.url) continue;
      refCount += 1;
      const a = document.createElement("a");
      a.className = "source-chip";
      a.href = link.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.innerHTML = `<span>${escapeHtml(link.title || "Reference")}</span><span class="source-sub">${escapeHtml(link.type || "link")} ↗</span>`;
      els.videoLinksBox.appendChild(a);
    }
    els.videoLinksSection.hidden = refCount === 0;

    // Grounded RAG summary & S3 study files
    const summaryText = (detail && detail.grounded_summary) || "";
    const s3Resources = (detail && detail.resources) || node.resources || [];
    if (summaryText) {
      els.groundedSummaryBox.hidden = false;
      els.groundedSummaryText.textContent = summaryText;
    } else {
      els.groundedSummaryBox.hidden = true;
    }

    if (s3Resources.length > 0) {
      els.s3ResourcesSection.hidden = false;
      renderSourcesInto(els.s3ResourcesBox, s3Resources);
    } else {
      els.s3ResourcesSection.hidden = true;
      els.s3ResourcesBox.innerHTML = "";
    }

    const totalResources = refCount + s3Resources.length;
    els.resourcesCountBadge.textContent = String(totalResources);
    els.noResourcesMsg.hidden = totalResources > 0;
  }

  async function selectRoadmapNode(nodeId) {
    if (!state.roadmap) return;
    state.activeNodeId = nodeId;
    renderRoadmap();
    renderNodeDetails(null);

    try {
      const uid = encodeURIComponent(state.settings.userId || "");
      const res = await fetch(`${getApiBase()}/roadmap/${encodeURIComponent(state.roadmap.roadmap_id)}/node/${encodeURIComponent(nodeId)}?user_id=${uid}`);
      if (res.ok) {
        const detail = await res.json();
        if (state.activeNodeId === nodeId) {
          renderNodeDetails(detail);
        }
      }
    } catch {
      // Fallback already rendered from local node metadata
    }
  }

  async function updateNodeStatus(newStatus) {
    if (!state.roadmap || !state.activeNodeId || !state.settings.userId) return;
    els.activeNodeStatusSelect.value = newStatus;
    syncMarkCompleteButton(newStatus);
    try {
      const res = await fetch(`${getApiBase()}/roadmap/${encodeURIComponent(state.roadmap.roadmap_id)}/progress`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: state.settings.userId,
          node_id: state.activeNodeId,
          status: newStatus,
        }),
      });
      if (res.ok) {
        state.roadmap = await res.json();
        renderRoadmap();
        const active = getActiveNode();
        if (active) syncMarkCompleteButton(active.status || newStatus);
      }
    } catch {
      // Ignore transient network failure
    }
  }

  async function loadRoadmapById(roadmapId) {
    if (!roadmapId) return;
    const uid = encodeURIComponent(state.settings.userId || "");
    const res = await fetch(`${getApiBase()}/roadmap/${encodeURIComponent(roadmapId)}?user_id=${uid}`);
    if (!res.ok) return;
    state.roadmap = await res.json();
    const nodes = state.roadmap.nodes || [];
    const preferred =
      nodes.find((n) => n.assessment_badge === "needs_review") ||
      nodes.find((n) => n.status === "in_progress") ||
      nodes.find((n) => n.status === "pending") ||
      nodes[0];
    state.activeNodeId = preferred ? preferred.id : null;
    renderRoadmap();
    if (state.activeNodeId) {
      await selectRoadmapNode(state.activeNodeId);
    }
  }

  async function sendChatQuery(rawQuery, options = {}) {
    const query = rawQuery.trim();
    if (query.length < 2 || query.length > 500 || state.sending) return;

    let session = getActiveSession();
    if (!session) {
      createSession();
      session = getActiveSession();
    }

    const abortController = new AbortController();
    state.sending = true;
    state.abortController = abortController;
    els.sendBtn.disabled = true;
    els.hubSendBtn.disabled = true;
    els.stopBtn.hidden = false;
    els.hubStopBtn.hidden = false;

    session.messages.push({ role: "user", content: query });
    const assistantMsg = {
      role: "assistant",
      content: "",
      statusText: "Checking guardrails & searching knowledge base...",
      sources: [],
      streaming: true,
      isError: false,
    };
    session.messages.push(assistantMsg);
    saveSessions();
    renderChat();

    const activeContainers = [els.messages, els.hubMessages];
    const getLastBubblePair = (container) => {
      const nodes = container.querySelectorAll(".message.assistant");
      const last = nodes[nodes.length - 1];
      return last
        ? {
            node: last,
            bubble: last.querySelector(".bubble"),
            sources: last.querySelector(".sources-box"),
          }
        : null;
    };

    let rafPending = false;
    const scheduleBubblePaint = () => {
      if (rafPending) return;
      rafPending = true;
      requestAnimationFrame(() => {
        rafPending = false;
        for (const container of activeContainers) {
          const pair = getLastBubblePair(container);
          if (!pair) continue;
          if (assistantMsg.content) {
            pair.bubble.innerHTML = formatRagContent(assistantMsg.content);
          } else {
            pair.bubble.innerHTML = `<span class="typing">${escapeHtml(assistantMsg.statusText || "Thinking...")}</span>`;
          }
          container.scrollTop = container.scrollHeight;
        }
      });
    };

    const activeNode = getActiveNode();
    const payload = {
      query,
      user_id: state.settings.userId || null,
      session_id: session.sessionId,
      request_id: generateUuid(),
      language: state.settings.language || "English",
      lms_name: state.settings.lmsName || null,
      roadmap_id: state.roadmap ? state.roadmap.roadmap_id : null,
      node_id: options.nodeId || (state.mode === "hub" && activeNode ? activeNode.id : null),
      course_slug: state.roadmap ? (state.roadmap.course_slug || null) : null,
      tutor_mode: options.tutorMode || "qa",
      filters: state.mode === "hub" && activeNode && activeNode.metadata_filter && Object.keys(activeNode.metadata_filter).length > 0
        ? activeNode.metadata_filter
        : null,
    };

    let finalized = false;

    try {
      const res = await fetch(`${getApiBase()}/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: abortController.signal,
      });

      if (!res.ok) {
        const errBody = await res.json().catch(() => null);
        const detail = errBody && errBody.detail ? JSON.stringify(errBody.detail) : `HTTP ${res.status}`;
        throw new Error(detail);
      }
      if (!res.body) {
        throw new Error("Streaming response body is unavailable.");
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let sseBuffer = "";

      const handleEvent = (evt) => {
        if (!evt || !evt.type) return;
        if (evt.type === "status") {
          assistantMsg.statusText = evt.message || "Working...";
          if (!assistantMsg.content) scheduleBubblePaint();
        } else if (evt.type === "token") {
          assistantMsg.content += evt.delta || "";
          scheduleBubblePaint();
        } else if (evt.type === "done" || evt.type === "error") {
          finalized = true;
          const data = evt.data || {};
          assistantMsg.streaming = false;
          assistantMsg.isError = evt.type === "error" || evt.status_code !== 200;
          assistantMsg.content = data.content || assistantMsg.content || "No response returned.";
          assistantMsg.sources = Array.isArray(data.source_file) ? data.source_file : [];

          if (data.history_title && session.title === "New Conversation") {
            session.title = data.history_title;
          } else if (session.title === "New Conversation") {
            session.title = query.slice(0, 42);
          }

          for (const container of activeContainers) {
            const pair = getLastBubblePair(container);
            if (!pair) continue;
            pair.bubble.classList.remove("streaming");
            if (assistantMsg.isError) pair.node.classList.add("error");
            pair.bubble.innerHTML = formatRagContent(assistantMsg.content);
            renderSourcesInto(pair.sources, assistantMsg.sources);
          }
          els.fullChatSessionTitle.textContent = session.title;
          if (state.mode === "chat") {
            els.chatTitle.textContent = session.title;
          }
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        sseBuffer += decoder.decode(value, { stream: true });

        let boundaryIdx;
        while ((boundaryIdx = sseBuffer.indexOf("\n\n")) !== -1) {
          const rawEvent = sseBuffer.slice(0, boundaryIdx);
          sseBuffer = sseBuffer.slice(boundaryIdx + 2);
          const dataLines = rawEvent
            .split(/\r?\n/)
            .filter((line) => line.startsWith("data:"))
            .map((line) => line.slice(5).trimStart());
          if (!dataLines.length) continue;
          try {
            handleEvent(JSON.parse(dataLines.join("\n")));
          } catch {
            // Ignore malformed SSE chunk
          }
        }
      }

      if (!finalized) {
        assistantMsg.streaming = false;
        if (!assistantMsg.content) {
          assistantMsg.content = "Stream ended unexpectedly.";
          assistantMsg.isError = true;
        }
        renderChat();
      }
    } catch (err) {
      assistantMsg.streaming = false;
      if (err.name === "AbortError") {
        assistantMsg.content = assistantMsg.content
          ? `${assistantMsg.content}\n\n[Stopped]`
          : "[Generation stopped]";
      } else {
        assistantMsg.isError = true;
        assistantMsg.content = `Streaming failed: ${err.message}`;
      }
      renderChat();
    } finally {
      state.sending = false;
      state.abortController = null;
      els.sendBtn.disabled = false;
      els.hubSendBtn.disabled = false;
      els.stopBtn.hidden = true;
      els.hubStopBtn.hidden = true;
      saveSessions();
      renderSessions();
    }
  }

  // Onboarding & Login logic
  function renderCourseSuggestions(filterText = "") {
    const q = filterText.trim().toLowerCase();
    const list = state.suggestions.filter((s) => !q || s.title.toLowerCase().includes(q) || (s.tags || []).some((t) => t.toLowerCase().includes(q)));
    els.courseSuggestionChips.innerHTML = "";
    const currentVal = els.courseSearchInput.value.trim().toLowerCase();

    for (const item of list) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip" + (currentVal === item.title.toLowerCase() ? " selected" : "");
      btn.textContent = item.title;
      btn.addEventListener("click", () => {
        els.courseSearchInput.value = item.title;
        renderCourseSuggestions(els.courseSearchInput.value);
      });
      els.courseSuggestionChips.appendChild(btn);
    }
  }

  function openOnboardingModal(showCourseStepOnly = false) {
    els.onboardingModal.hidden = false;
    els.loginStep.hidden = showCourseStepOnly;
    els.courseQuestionStep.hidden = !showCourseStepOnly;
    els.closeOnboardingBtn.hidden = !state.roadmap;
    els.loginUserId.value = state.settings.userId || "student_001";
    els.loginUserName.value = state.settings.userName || "";
    if (showCourseStepOnly) {
      loadSuggestions();
    }
  }

  async function loadSuggestions() {
    try {
      const res = await fetch(`${getApiBase()}/courses/suggestions`);
      if (res.ok) {
        const data = await res.json();
        state.suggestions = data.suggestions || [];
        renderCourseSuggestions(els.courseSearchInput.value);
      }
    } catch {
      // Ignore offline suggestion fetch
    }
  }

  async function performLogin(userId, name = "") {
    const cleanUid = (userId || "").trim();
    if (!cleanUid) {
      openOnboardingModal(false);
      return;
    }

    state.settings.userId = cleanUid;
    if (name) state.settings.userName = name.trim();
    els.userIdInput.value = cleanUid;
    els.userBadge.textContent = state.settings.userName ? `${state.settings.userName} (${cleanUid})` : cleanUid;
    saveSettings();

    try {
      const res = await fetch(`${getApiBase()}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: cleanUid, name: state.settings.userName || null }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      state.suggestions = data.suggestions || [];
      if (data.name) {
        state.settings.userName = data.name;
        els.userBadge.textContent = data.name !== cleanUid ? `${data.name} (${cleanUid})` : cleanUid;
        saveSettings();
      }
      if (data.require_onboarding || !data.profile || !data.profile.active_roadmap_id) {
        openOnboardingModal(true);
      } else {
        els.onboardingModal.hidden = true;
        await loadRoadmapById(data.profile.active_roadmap_id);
      }
    } catch {
      openOnboardingModal(true);
    }
  }

  function applyTheme(theme) {
    const resolved = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", resolved);
    try {
      localStorage.setItem(THEME_KEY, resolved);
    } catch {
      // Ignore storage error
    }
    if (els.themeIcon && els.themeLabel) {
      if (resolved === "dark") {
        els.themeIcon.textContent = "☀";
        els.themeLabel.textContent = "Light";
      } else {
        els.themeIcon.textContent = "☾";
        els.themeLabel.textContent = "Dark";
      }
    }
  }

  // Event listeners
  els.themeToggleBtn.addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
    applyTheme(current === "dark" ? "light" : "dark");
  });

  [els.newChatBtn, els.fullNewChatBtn].forEach((btn) => {
    btn.addEventListener("click", createSession);
  });

  els.hubSessionSelect.addEventListener("change", () => {
    if (state.sending) return;
    state.activeSessionId = els.hubSessionSelect.value;
    renderSessions();
    renderChat();
  });

  els.toggleHistoryBtn.addEventListener("click", () => {
    els.chatHistoryRail.classList.toggle("open");
  });

  if (els.closeHistoryBtn) {
    els.closeHistoryBtn.addEventListener("click", () => {
      els.chatHistoryRail.classList.remove("open");
    });
  }

  els.tabLearningHub.addEventListener("click", () => setMode("hub"));
  els.tabFullChat.addEventListener("click", () => setMode("chat"));
  els.switchCourseBtn.addEventListener("click", () => openOnboardingModal(true));

  els.mobilePaneBar.querySelectorAll(".mobile-pane-tab").forEach((btn) => {
    btn.addEventListener("click", () => setMobilePane(btn.dataset.pane || "lesson"));
  });

  els.notesTabSummary.addEventListener("click", () => setNotesTab("summary"));
  els.notesTabFiles.addEventListener("click", () => setNotesTab("files"));

  els.openKbDrawerBtn.addEventListener("click", () => {
    els.kbDrawer.hidden = false;
  });
  els.closeKbDrawerBtn.addEventListener("click", () => {
    els.kbDrawer.hidden = true;
  });
  els.kbDrawer.addEventListener("click", (e) => {
    if (e.target === els.kbDrawer) els.kbDrawer.hidden = true;
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (!els.kbDrawer.hidden) els.kbDrawer.hidden = true;
      if (!els.onboardingModal.hidden && !els.closeOnboardingBtn.hidden) {
        els.onboardingModal.hidden = true;
      }
    }
  });

  els.closeOnboardingBtn.addEventListener("click", () => {
    els.onboardingModal.hidden = true;
  });

  [els.stopBtn, els.hubStopBtn].forEach((btn) => {
    btn.addEventListener("click", () => {
      if (state.abortController) state.abortController.abort();
    });
  });

  const wireComposer = (formEl, inputEl, countEl) => {
    inputEl.addEventListener("input", () => {
      countEl.textContent = `${inputEl.value.length} / 500`;
      inputEl.style.height = "auto";
      inputEl.style.height = `${Math.min(inputEl.scrollHeight, 120)}px`;
    });
    inputEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        formEl.requestSubmit();
      }
    });
    formEl.addEventListener("submit", (e) => {
      e.preventDefault();
      const val = inputEl.value;
      if (val.trim().length < 2) return;
      inputEl.value = "";
      countEl.textContent = "0 / 500";
      inputEl.style.height = "auto";
      sendChatQuery(val);
    });
  };

  wireComposer(els.chatForm, els.queryInput, els.charCount);
  wireComposer(els.hubChatForm, els.hubQueryInput, els.hubCharCount);

  document.querySelectorAll(".tutor-action-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      const node = getActiveNode();
      const topic = node ? node.title : (state.roadmap ? state.roadmap.title : "this course");
      const mode = chip.dataset.tutorMode || "explain";
      const promptMap = {
        explain: `Explain ${topic} simply with key points`,
        example: `Show a practical example for ${topic}`,
        quiz: `Quiz me with 3 MCQs on ${topic}`,
      };
      sendChatQuery(promptMap[mode] || `Explain ${topic}`, { tutorMode: mode });
    });
  });

  els.practiceWeakBtn.addEventListener("click", () => {
    const node = getActiveNode();
    const topic = node ? node.title : (state.roadmap ? state.roadmap.title : "weak topics");
    setMobilePane("tutor");
    sendChatQuery(`Quiz me with 3 MCQs on ${topic}`, { tutorMode: "quiz" });
  });

  els.emptyState.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      sendChatQuery(chip.dataset.query || chip.textContent);
    });
  });

  els.activeNodeStatusSelect.addEventListener("change", () => {
    updateNodeStatus(els.activeNodeStatusSelect.value);
  });

  els.markCompleteBtn.addEventListener("click", () => {
    const node = getActiveNode();
    const current = node ? (node.status || "pending") : els.activeNodeStatusSelect.value;
    const nextStatus = current === "completed" ? "in_progress" : "completed";
    updateNodeStatus(nextStatus);
  });

  els.weakOnlyToggle.addEventListener("change", () => {
    state.weakOnly = els.weakOnlyToggle.checked;
    renderRoadmap();
  });

  els.loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await performLogin(els.loginUserId.value, els.loginUserName.value);
  });

  els.courseSearchInput.addEventListener("input", () => {
    renderCourseSuggestions(els.courseSearchInput.value);
  });

  els.skillLevelPills.querySelectorAll(".skill-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      els.skillLevelPills.querySelectorAll(".skill-pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      state.selectedSkillLevel = pill.dataset.level || "beginner";
    });
  });

  els.onboardingForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const course = els.courseSearchInput.value.trim();
    if (!course) return;
    els.onboardingSubmitBtn.disabled = true;
    els.onboardingStatus.textContent = "Generating your personalized learning path...";
    els.onboardingStatus.className = "kb-status";

    try {
      const res = await fetch(`${getApiBase()}/onboarding`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: state.settings.userId || "student_001",
          name: state.settings.userName || null,
          selected_course: course,
          skill_level: state.selectedSkillLevel,
          learning_goal: els.learningGoalInput.value.trim(),
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      state.roadmap = data.roadmap;
      const firstNode = (state.roadmap && state.roadmap.nodes && state.roadmap.nodes[0]) || null;
      state.activeNodeId = firstNode ? firstNode.id : null;
      els.onboardingModal.hidden = true;
      setMode("hub");
      renderRoadmap();
      if (state.activeNodeId) {
        await selectRoadmapNode(state.activeNodeId);
      }
      els.onboardingStatus.textContent = "";
    } catch (err) {
      els.onboardingStatus.textContent = `Could not start path: ${err.message}`;
      els.onboardingStatus.className = "kb-status err";
    } finally {
      els.onboardingSubmitBtn.disabled = false;
    }
  });

  // File upload -> POST /upload-file
  els.fileInput.addEventListener("change", () => {
    const file = els.fileInput.files[0];
    els.fileNameDisplay.textContent = file ? file.name : "Choose .pdf, .docx, .pptx, .xlsx, or .txt";
    els.uploadBtn.disabled = !file;
  });

  els.uploadForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const file = els.fileInput.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append("file", file);
    const courseName = els.uploadCourseName.value.trim();
    if (courseName) {
      formData.append("course_name", courseName);
    }

    els.uploadBtn.disabled = true;
    setKbStatus("Uploading file to S3...");

    try {
      const res = await fetch(`${getApiBase()}/upload-file`, { method: "POST", body: formData });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      setKbStatus(`Uploaded: ${data.filename || file.name}`, "ok");
      els.fileInput.value = "";
      els.fileNameDisplay.textContent = "Choose .pdf, .docx, .pptx, .xlsx, or .txt";
    } catch (err) {
      setKbStatus(`Upload failed: ${err.message}`, "err");
      els.uploadBtn.disabled = false;
    }
  });

  // Extract S3 files -> POST /extract-file
  els.extractBtn.addEventListener("click", async () => {
    els.extractBtn.disabled = true;
    setKbStatus("Extracting & indexing S3 files into ChromaDB...");
    try {
      const courseName = els.uploadCourseName.value.trim();
      const qs = courseName ? `?course_name=${encodeURIComponent(courseName)}` : "";
      const res = await fetch(`${getApiBase()}/extract-file${qs}`, { method: "POST" });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      await loadSuggestions();
      setKbStatus(data.message || "Indexed successfully.", "ok");
    } catch (err) {
      setKbStatus(`Extraction failed: ${err.message}`, "err");
    } finally {
      els.extractBtn.disabled = false;
    }
  });

  // Generate Roadmap from KB -> POST /roadmap/generate
  els.generateRoadmapBtn.addEventListener("click", async () => {
    const courseName = (els.generateCourseInput.value || (state.roadmap ? state.roadmap.title : "")).trim();
    if (!courseName) {
      setKbStatus("Enter a course title above first.", "err");
      els.generateCourseInput.focus();
      return;
    }
    els.generateRoadmapBtn.disabled = true;
    setKbStatus("Generating roadmap from Knowledge Base TOC...");
    try {
      const res = await fetch(`${getApiBase()}/roadmap/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ course_title: courseName, use_chroma_toc: true, fetch_youtube: true }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      if (data.roadmap && data.roadmap.roadmap_id) {
        await loadRoadmapById(data.roadmap.roadmap_id);
        await loadSuggestions();
        setMode("hub");
      }
      setKbStatus(`Generated roadmap: ${courseName}`, "ok");
    } catch (err) {
      setKbStatus(`Roadmap generation failed: ${err.message}`, "err");
    } finally {
      els.generateRoadmapBtn.disabled = false;
    }
  });

  // Batch Generate All Course Roadmaps -> POST /roadmap/generate-all
  els.generateAllRoadmapsBtn.addEventListener("click", async () => {
    els.generateAllRoadmapsBtn.disabled = true;
    setKbStatus("Generating roadmaps for all indexed courses...");
    try {
      const res = await fetch(`${getApiBase()}/roadmap/generate-all`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ only_missing: true, fetch_youtube: true, status: "published" }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      await loadSuggestions();
      setKbStatus(`Batch complete: ${data.generated_count || 0} generated, ${data.skipped_count || 0} skipped.`, "ok");
    } catch (err) {
      setKbStatus(`Batch generation failed: ${err.message}`, "err");
    } finally {
      els.generateAllRoadmapsBtn.disabled = false;
    }
  });

  // Delete collection -> DELETE /delete-collection (2-click inline confirmation)
  let deleteConfirmArmed = false;
  let deleteConfirmTimer = null;
  els.deleteCollectionBtn.addEventListener("click", async () => {
    if (!deleteConfirmArmed) {
      deleteConfirmArmed = true;
      els.deleteCollectionBtn.textContent = "Click Again to Confirm Delete";
      deleteConfirmTimer = setTimeout(() => {
        deleteConfirmArmed = false;
        els.deleteCollectionBtn.textContent = "Delete Collection";
      }, 4000);
      return;
    }
    clearTimeout(deleteConfirmTimer);
    deleteConfirmArmed = false;
    els.deleteCollectionBtn.textContent = "Delete Collection";
    els.deleteCollectionBtn.disabled = true;
    setKbStatus("Deleting collection...");
    try {
      const res = await fetch(`${getApiBase()}/delete-collection`, { method: "DELETE" });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      setKbStatus(data.message || "Collection deleted.", "ok");
    } catch (err) {
      setKbStatus(`Delete failed: ${err.message}`, "err");
    } finally {
      els.deleteCollectionBtn.disabled = false;
    }
  });

  // Settings binding
  els.apiBaseInput.value = state.settings.apiBase;
  els.userIdInput.value = state.settings.userId;
  els.lmsNameInput.value = state.settings.lmsName;
  els.languageInput.value = state.settings.language;

  const syncSettings = () => {
    state.settings = {
      ...state.settings,
      apiBase: els.apiBaseInput.value.trim() || defaultBaseUrl,
      userId: els.userIdInput.value.trim(),
      lmsName: els.lmsNameInput.value.trim(),
      language: els.languageInput.value.trim() || "English",
    };
    saveSettings();
    checkHealth();
    if (state.settings.userId) {
      performLogin(state.settings.userId, state.settings.userName);
    }
  };

  [els.apiBaseInput, els.userIdInput, els.lmsNameInput, els.languageInput].forEach((input) => {
    input.addEventListener("change", syncSettings);
  });

  // Init
  const savedTheme = (() => {
    try {
      return localStorage.getItem(THEME_KEY);
    } catch {
      return null;
    }
  })();
  applyTheme(savedTheme === "light" ? "light" : "dark");

  if (state.sessions.length > 0) {
    state.activeSessionId = state.sessions[0].sessionId;
  } else {
    createSession();
  }
  renderSessions();
  setNotesTab("summary");
  setMobilePane("lesson");
  setMode("hub");
  checkHealth();
  if (state.settings.userId) {
    performLogin(state.settings.userId, state.settings.userName);
  } else {
    openOnboardingModal(false);
  }
})();
