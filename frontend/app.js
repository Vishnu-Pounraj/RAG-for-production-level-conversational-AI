(() => {
  const STORAGE_KEY = "lms_rag_sessions_v1";
  const SETTINGS_KEY = "lms_rag_settings_v1";
  const THEME_KEY = "lms_rag_theme_v1";
  const TOKEN_KEY = "lms_rag_jwt_v1";

  const defaultBaseUrl =
    window.location.protocol === "file:" ? "http://127.0.0.1:8000" : window.location.origin;
  const isAdminRoute = window.location.pathname.replace(/\/+$/, "") === "/admin";

  const els = {
    appShell: document.getElementById("appShell"),
    healthPill: document.getElementById("healthPill"),
    healthDot: document.getElementById("healthDot"),
    healthText: document.getElementById("healthText"),
    chatTitle: document.getElementById("chatTitle"),
    sessionMeta: document.getElementById("sessionMeta"),
    courseProgressPct: document.getElementById("courseProgressPct"),
    hubMasteryRingArc: document.getElementById("hubMasteryRingArc"),
    themeToggleBtn: document.getElementById("themeToggleBtn"),
    themeIcon: document.getElementById("themeIcon"),
    themeLabel: document.getElementById("themeLabel"),
    gateThemeToggleBtn: document.getElementById("gateThemeToggleBtn"),
    gateThemeIcon: document.getElementById("gateThemeIcon"),
    gateThemeLabel: document.getElementById("gateThemeLabel"),
    switchCourseBtn: document.getElementById("switchCourseBtn"),
    openKbDrawerBtn: document.getElementById("openKbDrawerBtn"),
    userBadge: document.getElementById("userBadge"),
    signOutBtn: document.getElementById("signOutBtn"),
    mobilePaneBar: document.getElementById("mobilePaneBar"),
    learningHubView: document.getElementById("learningHubView"),

    // Learning Hub panes
    roadmapPanel: document.getElementById("roadmapPanel"),
    lessonPane: document.getElementById("lessonPane"),
    hubChatCard: document.getElementById("hubChatCard"),

    // Roadmap rail
    openMindMapBtn: document.getElementById("openMindMapBtn"),
    roadmapCountLabel: document.getElementById("roadmapCountLabel"),
    roadmapPanelBar: document.getElementById("roadmapPanelBar"),
    weakOnlyToggle: document.getElementById("weakOnlyToggle"),
    roadmapTree: document.getElementById("roadmapTree"),

    // Center Lesson stage
    activeNodeCategory: document.getElementById("activeNodeCategory"),
    courseSubtitle: document.getElementById("courseSubtitle"),
    activeSubtopicPill: document.getElementById("activeSubtopicPill"),
    activeNodeTitle: document.getElementById("activeNodeTitle"),
    activeNodeDesc: document.getElementById("activeNodeDesc"),
    markCompleteBtn: document.getElementById("markCompleteBtn"),
    activeNodeStatusSelect: document.getElementById("activeNodeStatusSelect"),
    assessmentAlert: document.getElementById("assessmentAlert"),
    assessmentAlertText: document.getElementById("assessmentAlertText"),
    weakTopicChips: document.getElementById("weakTopicChips"),
    practiceWeakBtn: document.getElementById("practiceWeakBtn"),
    toggleVideoBtn: document.getElementById("toggleVideoBtn"),
    videoStage: document.getElementById("videoStage"),
    notesTabSummary: document.getElementById("notesTabSummary"),
    notesTabFiles: document.getElementById("notesTabFiles"),
    resourcesCountBadge: document.getElementById("resourcesCountBadge"),
    notesSummaryPanel: document.getElementById("notesSummaryPanel"),
    notesFilesPanel: document.getElementById("notesFilesPanel"),
    courseOverview: document.getElementById("courseOverview"),
    lessonSubtopicsBox: document.getElementById("lessonSubtopicsBox"),
    lessonSubtopicsGrid: document.getElementById("lessonSubtopicsGrid"),
    groundedSummaryBox: document.getElementById("groundedSummaryBox"),
    groundedSummaryText: document.getElementById("groundedSummaryText"),
    videoLinksSection: document.getElementById("videoLinksSection"),
    videoLinksBox: document.getElementById("videoLinksBox"),
    s3ResourcesSection: document.getElementById("s3ResourcesSection"),
    s3ResourcesBox: document.getElementById("s3ResourcesBox"),
    noResourcesMsg: document.getElementById("noResourcesMsg"),

    // AI Tutor right rail
    tutorMenuBtn: document.getElementById("tutorMenuBtn"),
    tutorMenuPopover: document.getElementById("tutorMenuPopover"),
    clearChatBtn: document.getElementById("clearChatBtn"),
    clearAllChatsBtn: document.getElementById("clearAllChatsBtn"),
    deleteChatTabBtn: document.getElementById("deleteChatTabBtn"),
    newChatBtn: document.getElementById("newChatBtn"),
    hubLanguageSelect: document.getElementById("hubLanguageSelect"),
    voiceAutoSpeakBtn: document.getElementById("voiceAutoSpeakBtn"),
    hubSessionSelect: document.getElementById("hubSessionSelect"),
    tutorScopeLabel: document.getElementById("tutorScopeLabel"),
    hubMessages: document.getElementById("hubMessages"),
    hubChatForm: document.getElementById("hubChatForm"),
    hubQueryInput: document.getElementById("hubQueryInput"),
    hubCharCount: document.getElementById("hubCharCount"),
    hubMicBtn: document.getElementById("hubMicBtn"),
    voiceWaveBar: document.getElementById("voiceWaveBar"),
    voiceWaveLabel: document.getElementById("voiceWaveLabel"),
    hubSendBtn: document.getElementById("hubSendBtn"),
    hubStopBtn: document.getElementById("hubStopBtn"),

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
    adminCoursesSection: document.getElementById("adminCoursesSection"),
    refreshAdminCoursesBtn: document.getElementById("refreshAdminCoursesBtn"),
    adminCoursesSearch: document.getElementById("adminCoursesSearch"),
    adminCourseList: document.getElementById("adminCourseList"),
    adminManageStatus: document.getElementById("adminManageStatus"),
    adminRoadmapEditor: document.getElementById("adminRoadmapEditor"),
    editRmHeading: document.getElementById("editRmHeading"),
    cancelAdminRoadmapBtn: document.getElementById("cancelAdminRoadmapBtn"),
    editRmTitle: document.getElementById("editRmTitle"),
    editRmLevel: document.getElementById("editRmLevel"),
    editRmStatus: document.getElementById("editRmStatus"),
    editRmNodesBox: document.getElementById("editRmNodesBox"),
    saveAdminRoadmapBtn: document.getElementById("saveAdminRoadmapBtn"),
    apiBaseInput: document.getElementById("apiBaseInput"),
    userIdInput: document.getElementById("userIdInput"),
    lmsNameInput: document.getElementById("lmsNameInput"),
    languageInput: document.getElementById("languageInput"),

    // Onboarding modal
    onboardingModal: document.getElementById("onboardingModal"),
    loginModalCard: document.querySelector("#onboardingModal .modal-card"),
    modalStepper: document.getElementById("modalStepper"),
    loginStep: document.getElementById("loginStep"),
    courseQuestionStep: document.getElementById("courseQuestionStep"),
    loginForm: document.getElementById("loginForm"),
    loginBadge: document.getElementById("loginBadge"),
    onboardingTitle: document.getElementById("onboardingTitle"),
    loginSubtitle: document.getElementById("loginSubtitle"),
    loginIdLabel: document.getElementById("loginIdLabel"),
    loginUserId: document.getElementById("loginUserId"),
    loginUserName: document.getElementById("loginUserName"),
    adminKeyRow: document.getElementById("adminKeyRow"),
    loginPassLabel: document.getElementById("loginPassLabel"),
    loginAdminKey: document.getElementById("loginAdminKey"),
    closeLoginBtn: document.getElementById("closeLoginBtn"),
    loginStatus: document.getElementById("loginStatus"),
    onboardingForm: document.getElementById("onboardingForm"),
    courseSearchInput: document.getElementById("courseSearchInput"),
    courseSuggestionChips: document.getElementById("courseSuggestionChips"),
    skillLevelPills: document.getElementById("skillLevelPills"),
    learningGoalInput: document.getElementById("learningGoalInput"),
    closeOnboardingBtn: document.getElementById("closeOnboardingBtn"),
    onboardingSubmitBtn: document.getElementById("onboardingSubmitBtn"),
    onboardingStatus: document.getElementById("onboardingStatus"),
    assessmentStep: document.getElementById("assessmentStep"),
    assessmentTitle: document.getElementById("assessmentTitle"),
    assessmentSub: document.getElementById("assessmentSub"),
    assessmentProgressText: document.getElementById("assessmentProgressText"),
    assessmentProgressFill: document.getElementById("assessmentProgressFill"),
    assessmentRingArc: document.getElementById("assessmentRingArc"),
    assessmentForm: document.getElementById("assessmentForm"),
    assessmentQuestionsBox: document.getElementById("assessmentQuestionsBox"),
    assessmentBackBtn: document.getElementById("assessmentBackBtn"),
    assessmentSubmitBtn: document.getElementById("assessmentSubmitBtn"),
    assessmentStatus: document.getElementById("assessmentStatus"),

    // Graphical Mind-Map overlay
    mindMapModal: document.getElementById("mindMapModal"),
    closeMindMapBtn: document.getElementById("closeMindMapBtn"),
    mindMapTitle: document.getElementById("mindMapTitle"),
    mindMapProgressPill: document.getElementById("mindMapProgressPill"),
    mmProgressRingArc: document.getElementById("mmProgressRingArc"),
    mindMapWeakFilter: document.getElementById("mindMapWeakFilter"),
    mmThemeToggleBtn: document.getElementById("mmThemeToggleBtn"),
    mmThemeIcon: document.getElementById("mmThemeIcon"),
    mmThemeLabel: document.getElementById("mmThemeLabel"),
    mindMapViewport: document.getElementById("mindMapViewport"),
    mindMapStage: document.getElementById("mindMapStage"),
    mindMapEdgesSvg: document.getElementById("mindMapEdgesSvg"),
    mindMapColumns: document.getElementById("mindMapColumns"),
    mindMapMiniSvg: document.getElementById("mindMapMiniSvg"),
    mmZoomOutBtn: document.getElementById("mmZoomOutBtn"),
    mmZoomInBtn: document.getElementById("mmZoomInBtn"),
    mmZoomFitBtn: document.getElementById("mmZoomFitBtn"),
    mmZoomLabel: document.getElementById("mmZoomLabel"),
    mindMapInspector: document.getElementById("mindMapInspector"),
    mmInspKicker: document.getElementById("mmInspKicker"),
    mmInspTitle: document.getElementById("mmInspTitle"),
    mmToggleDoneBtn: document.getElementById("mmToggleDoneBtn"),
    mmAskTutorBtn: document.getElementById("mmAskTutorBtn"),
    mmOpenLessonBtn: document.getElementById("mmOpenLessonBtn"),
  };

  function getSessionStorageKey(uid = state.settings.userId) {
    const clean = String(uid || "").trim().toLowerCase();
    return clean ? `${STORAGE_KEY}::${clean}` : STORAGE_KEY;
  }

  let state = {
    sessions: [],
    activeSessionId: null,
    loadedSessionKey: null,
    mobilePane: "lesson",
    settings: loadJson(SETTINGS_KEY, {
      apiBase: defaultBaseUrl,
      userId: "",
      userName: "",
      lmsName: "",
      language: "English",
      autoSpeak: false,
    }),
    sending: false,
    recording: false,
    mediaRecorder: null,
    audioChunks: [],
    currentAudio: null,
    currentAudioUrl: null,
    activeSpeakBtn: null,
    abortController: null,
    roadmap: null,
    activeNodeId: null,
    activeSubtopicId: null,
    expandedNodes: {},
    weakOnly: false,
    suggestions: [],
    selectedCourseTitle: "",
    selectedSkillLevel: "zero",
    pendingAssessment: null,
    assessmentAnswers: {},
    videoMinimized: false,
    mindMapScale: 1,
    mmSelectedNodeId: null,
    mmSelectedSubtopicId: null,
    mmWeakOnly: false,
    isAdmin: false,
    loginRole: isAdminRoute ? "admin" : "student",
    hasEnteredHub: false,
    adminCourses: [],
    adminConfirmCourseSlug: "",
    adminConfirmRoadmapId: "",
    adminEditingRoadmapId: "",
  };

  function getAuthToken() {
    try {
      return localStorage.getItem(TOKEN_KEY) || "";
    } catch {
      return "";
    }
  }

  function setAuthToken(token) {
    try {
      if (token) {
        localStorage.setItem(TOKEN_KEY, token);
      }
    } catch {
      // Ignore storage error
    }
  }

  function clearAuthToken() {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch {
      // Ignore storage error
    }
  }

  function getAuthHeaders(extra = {}) {
    const token = getAuthToken();
    const headers = { ...extra };
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
    return headers;
  }

  async function authFetch(url, options = {}) {
    const headers = getAuthHeaders(options.headers || {});
    const res = await fetch(url, { ...options, headers });
    if (res.status === 401) {
      clearAuthToken();
      if (state.hasEnteredHub) {
        exitToAuthGate(false, "Your session expired. Please sign in again.");
      }
    }
    return res;
  }

  function enterLearningHubUi() {
    state.hasEnteredHub = true;
    if (els.appShell) {
      els.appShell.hidden = false;
    }
    if (els.onboardingModal) {
      els.onboardingModal.classList.remove("is-fullscreen-gate");
      els.onboardingModal.hidden = true;
    }
  }

  function exitToAuthGate(showCourseStepOnly = false, statusMsg = "") {
    state.hasEnteredHub = false;
    if (els.appShell) {
      els.appShell.hidden = true;
    }
    openOnboardingModal(showCourseStepOnly);
    if (els.onboardingModal) {
      els.onboardingModal.classList.add("is-fullscreen-gate");
    }
    if (statusMsg && els.loginStatus) {
      els.loginStatus.textContent = statusMsg;
      els.loginStatus.className = "kb-status err";
    }
  }

  function loadJson(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  }

  function saveSessions() {
    localStorage.setItem(getSessionStorageKey(), JSON.stringify(state.sessions));
  }

  function loadUserSessions(uid = state.settings.userId) {
    const scopedKey = getSessionStorageKey(uid);
    if (state.loadedSessionKey === scopedKey && state.sessions.length > 0) {
      return;
    }
    state.loadedSessionKey = scopedKey;
    let list = loadJson(scopedKey, null);
    if (!Array.isArray(list)) {
      list = scopedKey === STORAGE_KEY ? loadJson(STORAGE_KEY, []) : [];
    }
    state.sessions = Array.isArray(list) ? list : [];
    if (state.sessions.length > 0) {
      state.activeSessionId = state.sessions[0].sessionId;
    } else {
      const fresh = {
        sessionId: generateUuid(),
        title: "New Conversation",
        messages: [],
        createdAt: new Date().toISOString(),
      };
      state.sessions = [fresh];
      state.activeSessionId = fresh.sessionId;
      saveSessions();
    }
    renderSessions();
    renderChat();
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

  function clearActiveChat() {
    if (state.sending && state.abortController) {
      state.abortController.abort();
    }
    const session = getActiveSession();
    if (!session) {
      createSession();
      return;
    }
    session.messages = [];
    session.title = "New Conversation";
    saveSessions();
    renderSessions();
    renderChat();
  }

  function deleteActiveChatTab() {
    if (state.sending && state.abortController) {
      state.abortController.abort();
    }
    if (state.sessions.length <= 1) {
      clearActiveChat();
      return;
    }
    state.sessions = state.sessions.filter((s) => s.sessionId !== state.activeSessionId);
    state.activeSessionId = state.sessions[0] ? state.sessions[0].sessionId : null;
    if (!state.activeSessionId) {
      createSession();
      return;
    }
    saveSessions();
    renderSessions();
    renderChat();
  }

  function clearAllChatTabs() {
    if (state.sending && state.abortController) {
      state.abortController.abort();
    }
    state.sessions = [];
    createSession();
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
    els.hubSessionSelect.innerHTML = "";

    for (const session of state.sessions) {
      const title = session.title || "New Conversation";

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

  function renderFollowupsInto(container, questions) {
    container.innerHTML = "";
    if (!questions || questions.length === 0) {
      container.hidden = true;
      return;
    }
    container.hidden = false;
    const lbl = document.createElement("div");
    lbl.className = "followups-label";
    lbl.textContent = "Next questions based on what you asked →";
    container.appendChild(lbl);
    for (const qText of questions) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "followup-chip";
      btn.textContent = `↳ ${qText}`;
      btn.addEventListener("click", () => {
        if (!state.sending) {
          sendChatQuery(qText);
        }
      });
      container.appendChild(btn);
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

    let voiceBtn = null;
    if (msg.role === "assistant" && !msg.isError) {
      const actionsRow = document.createElement("div");
      actionsRow.className = "msg-actions";
      actionsRow.hidden = Boolean(msg.streaming);

      voiceBtn = document.createElement("button");
      voiceBtn.type = "button";
      voiceBtn.className = "msg-voice-btn";
      voiceBtn.innerHTML = "🔊 Listen";
      voiceBtn.title = "Listen to this response";
      voiceBtn.addEventListener("click", () => {
        if (state.activeSpeakBtn === voiceBtn) {
          stopVoicePlayback();
        } else {
          speakMessageText(msg.content, msg.language || state.settings.language || "English", voiceBtn);
        }
      });
      actionsRow.appendChild(voiceBtn);
      wrapper.appendChild(actionsRow);
    }

    const sourcesBox = document.createElement("div");
    sourcesBox.className = "sources-box";
    renderSourcesInto(sourcesBox, msg.sources);
    wrapper.appendChild(sourcesBox);

    const followupsBox = document.createElement("div");
    followupsBox.className = "followups-box";
    renderFollowupsInto(followupsBox, msg.suggestedQuestions);
    wrapper.appendChild(followupsBox);

    return { wrapper, bubble, voiceBtn, sourcesBox, followupsBox };
  }

  function setSvgRingPercent(arcEl, pct, radius = 12) {
    if (!arcEl) return;
    const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
    const circumference = 2 * Math.PI * radius;
    arcEl.style.strokeDasharray = circumference.toFixed(2);
    arcEl.style.strokeDashoffset = (circumference * (1 - clamped / 100)).toFixed(2);
  }

  function setVoiceWaveform(mode = "", label = "") {
    if (!els.voiceWaveBar) return;
    if (!mode) {
      els.voiceWaveBar.hidden = true;
      els.voiceWaveBar.classList.remove("is-listening", "is-speaking");
      return;
    }
    els.voiceWaveBar.hidden = false;
    els.voiceWaveBar.classList.toggle("is-listening", mode === "listening");
    els.voiceWaveBar.classList.toggle("is-speaking", mode === "speaking");
    if (els.voiceWaveLabel && label) {
      els.voiceWaveLabel.textContent = label;
    }
  }

  function stopVoicePlayback() {
    setVoiceWaveform("");
    if (state.currentAudio) {
      try {
        state.currentAudio.pause();
        state.currentAudio.currentTime = 0;
      } catch {
        // Ignore audio stop failure
      }
      state.currentAudio = null;
    }
    if (state.currentAudioUrl) {
      try {
        URL.revokeObjectURL(state.currentAudioUrl);
      } catch {
        // Ignore revoke failure
      }
      state.currentAudioUrl = null;
    }
    if (window.speechSynthesis) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Ignore synthesis cancel failure
      }
    }
    if (state.activeSpeakBtn) {
      state.activeSpeakBtn.classList.remove("is-speaking");
      state.activeSpeakBtn.innerHTML = "🔊 Listen";
      state.activeSpeakBtn = null;
    }
  }

  function fallbackBrowserSpeak(text, language, btnEl) {
    if (!window.speechSynthesis || !text) {
      stopVoicePlayback();
      return;
    }
    try {
      const clean = String(text)
        .replace(/```[\s\S]*?```/g, " ")
        .replace(/[*_`#]/g, "")
        .slice(0, 1800);
      const utter = new SpeechSynthesisUtterance(clean);
      const langMap = {
        english: "en-US",
        hindi: "hi-IN",
        tamil: "ta-IN",
        telugu: "te-IN",
        kannada: "kn-IN",
        malayalam: "ml-IN",
        spanish: "es-ES",
        french: "fr-FR",
        german: "de-DE",
        arabic: "ar-SA",
        portuguese: "pt-BR",
        japanese: "ja-JP",
        chinese: "zh-CN",
      };
      utter.lang = langMap[String(language || "english").toLowerCase()] || "en-US";
      utter.onend = () => stopVoicePlayback();
      utter.onerror = () => stopVoicePlayback();
      window.speechSynthesis.speak(utter);
    } catch {
      stopVoicePlayback();
    }
  }

  async function speakMessageText(text, language = "English", btnEl = null) {
    const cleanText = String(text || "").trim();
    if (!cleanText) return;
    stopVoicePlayback();

    if (btnEl) {
      state.activeSpeakBtn = btnEl;
      btnEl.classList.add("is-speaking");
      btnEl.innerHTML = "⏹ Stop";
    }
    setVoiceWaveform("speaking", `Speaking in ${language || "English"}...`);

    try {
      const res = await authFetch(`${getApiBase()}/voice/speak`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: cleanText, language: language || "English" }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      state.currentAudio = audio;
      state.currentAudioUrl = url;
      audio.onended = () => stopVoicePlayback();
      audio.onerror = () => fallbackBrowserSpeak(cleanText, language, btnEl);
      await audio.play();
    } catch {
      fallbackBrowserSpeak(cleanText, language, btnEl);
    }
  }

  function syncVoiceLanguageUi() {
    const lang = state.settings.language || "English";
    if (els.hubLanguageSelect) {
      const hasOpt = Array.from(els.hubLanguageSelect.options).some((o) => o.value.toLowerCase() === lang.toLowerCase());
      if (hasOpt) {
        const matchedOpt = Array.from(els.hubLanguageSelect.options).find((o) => o.value.toLowerCase() === lang.toLowerCase());
        els.hubLanguageSelect.value = matchedOpt.value;
      }
    }
    if (els.languageInput && els.languageInput.value !== lang) {
      els.languageInput.value = lang;
    }
    if (els.voiceAutoSpeakBtn) {
      const on = Boolean(state.settings.autoSpeak);
      els.voiceAutoSpeakBtn.classList.toggle("is-active", on);
      els.voiceAutoSpeakBtn.setAttribute("aria-pressed", String(on));
      els.voiceAutoSpeakBtn.textContent = on ? "🔊" : "🔇";
      els.voiceAutoSpeakBtn.title = on ? "Auto voice reply: ON (click to mute)" : "Auto voice reply: OFF (click to enable)";
    }
  }

  function buildTutorWelcomeEl() {
    const node = getActiveNode();
    const sub = getActiveSubtopic();
    const topic = sub
      ? `${node ? `${node.title}: ` : ""}${sub.title}`
      : (node ? node.title : (state.roadmap ? state.roadmap.title : "your selected course"));
    const summary = (state.roadmap && state.roadmap.summary) || {};
    const weakTopics = summary.weak_topics || [];
    const assess = summary.assessment || null;
    const wrap = document.createElement("div");
    wrap.className = "tutor-welcome";

    let assessBadgeHtml = "";
    if (assess && assess.score !== null && assess.score !== undefined) {
      const lvlText = formatLevelLabel(assess.evaluated_level);
      const lvl = lvlText ? ` · ${escapeHtml(lvlText)}` : "";
      assessBadgeHtml = `<span class="tutor-welcome-meta">5Q Check: ${assess.score}/${assess.total_questions || 5} (${assess.score_percent || 0}%)${lvl}</span>`;
    }

    const hint = weakTopics.length > 0
      ? `Tailored from your 5Q check — let's strengthen ${weakTopics.slice(0, 2).join(" & ")} first.`
      : `Adapted to your level — ask any quick question about ${topic} below.`;

    const primaryGap = weakTopics[0] || topic;
    const starter1Prompt = weakTopics.length > 0
      ? `Coach me briefly on my 5Q weak topic: ${primaryGap}`
      : `Explain ${topic} simply with key points`;
    const starter1Label = weakTopics.length > 0
      ? `🎯 Fix my 5Q gap: ${primaryGap}`
      : "⚡ Break down key concepts simply";

    wrap.innerHTML = `
      <span class="tutor-welcome-kicker">AI Tutor Ready</span>
      ${assessBadgeHtml}
      <h4>${escapeHtml(topic)}</h4>
      <p>${escapeHtml(hint)}</p>
      <div class="tutor-starters">
        <button class="tutor-starter-btn" type="button" data-mode="explain" data-prompt="${escapeHtml(starter1Prompt)}">${escapeHtml(starter1Label)}</button>
        <button class="tutor-starter-btn" type="button" data-mode="example" data-prompt="${escapeHtml(`Show a quick practical example for ${topic}`)}">💻 Walk through a practical example</button>
        <button class="tutor-starter-btn" type="button" data-mode="quiz" data-prompt="${escapeHtml(`Quiz me with 3 MCQs on ${primaryGap}`)}">📝 Practice 3 quick MCQs</button>
      </div>
    `;
    wrap.querySelectorAll(".tutor-starter-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (!state.sending) {
          sendChatQuery(btn.dataset.prompt || "", { tutorMode: btn.dataset.mode || "qa" });
        }
      });
    });
    return wrap;
  }

  function renderMessagesInto(container, messages, emptyPlaceholderEl = null) {
    container.innerHTML = "";
    if (!messages || messages.length === 0) {
      if (emptyPlaceholderEl) {
        container.appendChild(emptyPlaceholderEl);
        emptyPlaceholderEl.hidden = false;
      } else {
        container.appendChild(buildTutorWelcomeEl());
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
    els.sessionMeta.textContent = session ? `Session ${session.sessionId.slice(0, 8)}` : "";
    els.sessionMeta.hidden = true;
    const msgs = session ? session.messages : [];
    renderMessagesInto(els.hubMessages, msgs, null);
  }

  async function checkHealth() {
    try {
      const res = await fetch(`${getApiBase()}/`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const label = data.status ? `API ${data.status}` : "API Online";
      els.healthDot.className = "dot online";
      els.healthText.textContent = label;
      if (els.healthPill) {
        els.healthPill.classList.remove("is-offline");
        els.healthPill.classList.add("is-compact");
        els.healthPill.title = label;
      }
    } catch {
      els.healthDot.className = "dot offline";
      els.healthText.textContent = "API Offline";
      if (els.healthPill) {
        els.healthPill.classList.remove("is-compact");
        els.healthPill.classList.add("is-offline");
        els.healthPill.title = "Backend API Offline";
      }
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

  function getActiveSubtopic() {
    const node = getActiveNode();
    if (!node || !Array.isArray(node.subtopics) || !state.activeSubtopicId) return null;
    return node.subtopics.find((s) => s.id === state.activeSubtopicId) || null;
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
      state.activeNodeId = null;
      state.activeSubtopicId = null;
      els.chatTitle.textContent = "Learning Hub";
      els.courseSubtitle.textContent = "Click Switch Course to choose what you want to learn";
      els.courseOverview.textContent = "";
      els.courseProgressPct.textContent = "0%";
      setSvgRingPercent(els.hubMasteryRingArc, 0, 12);
      els.roadmapCountLabel.textContent = "0 / 0 subtopics";
      els.roadmapPanelBar.style.width = "0%";
      els.roadmapTree.innerHTML = "";
      els.assessmentAlert.hidden = true;
      els.assessmentAlert.classList.remove("is-strong");
      els.practiceWeakBtn.hidden = true;
      if (els.weakTopicChips) {
        els.weakTopicChips.hidden = true;
        els.weakTopicChips.innerHTML = "";
      }
      if (els.activeNodeCategory) els.activeNodeCategory.textContent = "Course";
      if (els.activeNodeTitle) els.activeNodeTitle.textContent = "Select a course";
      if (els.activeNodeDesc) els.activeNodeDesc.textContent = "Choose or open a roadmap to view lesson videos and notes.";
      if (els.activeSubtopicPill) {
        els.activeSubtopicPill.hidden = true;
        els.activeSubtopicPill.textContent = "";
      }
      if (els.lessonSubtopicsBox) els.lessonSubtopicsBox.hidden = true;
      if (els.lessonSubtopicsGrid) els.lessonSubtopicsGrid.innerHTML = "";
      if (els.videoStage) els.videoStage.innerHTML = '<div class="video-placeholder">No active roadmap selected.</div>';
      if (els.groundedSummaryBox) els.groundedSummaryBox.hidden = true;
      if (els.groundedSummaryText) els.groundedSummaryText.textContent = "";
      if (els.videoLinksSection) els.videoLinksSection.hidden = true;
      if (els.videoLinksBox) els.videoLinksBox.innerHTML = "";
      if (els.s3ResourcesSection) els.s3ResourcesSection.hidden = true;
      if (els.s3ResourcesBox) els.s3ResourcesBox.innerHTML = "";
      if (els.noResourcesMsg) els.noResourcesMsg.hidden = false;
      refreshTutorScopeLabel(null, null);
      return;
    }

    const details = rm.course_details || {};
    const summary = rm.summary || {
      total_nodes: (rm.nodes || []).length,
      completed_count: 0,
      total_subtopics: 0,
      completed_subtopics: 0,
      progress_percent: 0,
      weak_topics: [],
    };
    const hasSubs = (summary.total_subtopics || 0) > 0;
    const progDone = hasSubs ? (summary.completed_subtopics || 0) : (summary.completed_count || 0);
    const progTotal = hasSubs ? summary.total_subtopics : summary.total_nodes;
    const progUnit = hasSubs ? "subtopics" : "completed";

    els.courseSubtitle.textContent = `${details.level || "Beginner"} · ${details.estimated_hours || 12} hrs`;
    els.courseOverview.textContent = details.overview || "";
    els.courseProgressPct.textContent = `${progDone}/${progTotal} · ${summary.progress_percent}%`;
    setSvgRingPercent(els.hubMasteryRingArc, summary.progress_percent || 0, 12);
    els.roadmapCountLabel.textContent = `${progDone} of ${progTotal} ${progUnit}`;
    els.roadmapPanelBar.style.width = `${summary.progress_percent}%`;
    els.chatTitle.textContent = rm.title || "Learning Hub";
    if (!els.generateCourseInput.value.trim() && rm.title) {
      els.generateCourseInput.value = rm.title;
    }

    const weakTopics = summary.weak_topics || [];
    const assessInfo = summary.assessment || null;
    if (weakTopics.length > 0 || assessInfo) {
      const parts = [];
      if (assessInfo && assessInfo.score !== null && assessInfo.score !== undefined) {
        parts.push(`Assessment: ${assessInfo.score}/${assessInfo.total_questions || 5} (${assessInfo.score_percent || 0}%)`);
        if (assessInfo.evaluated_level) {
          parts.push(`Level: ${formatLevelLabel(assessInfo.evaluated_level)}`);
        }
      }
      if (weakTopics.length > 0) {
        parts.push(`Needs Review: ${weakTopics.join(", ")}`);
      }
      els.assessmentAlert.hidden = false;
      els.assessmentAlert.classList.toggle("is-strong", weakTopics.length === 0);
      els.assessmentAlertText.textContent = parts.join(" · ");
      els.practiceWeakBtn.hidden = weakTopics.length === 0;
      if (els.weakTopicChips) {
        els.weakTopicChips.innerHTML = "";
        els.weakTopicChips.hidden = weakTopics.length === 0;
        for (const wt of weakTopics) {
          const chip = document.createElement("button");
          chip.type = "button";
          chip.className = "weak-topic-chip";
          chip.textContent = `Review: ${wt}`;
          chip.title = `Ask AI Tutor to review ${wt}`;
          chip.addEventListener("click", () => {
            setMobilePane("tutor");
            sendChatQuery(`Explain ${wt} simply and help me fix key gaps`, { tutorMode: "explain" });
          });
          els.weakTopicChips.appendChild(chip);
        }
      }
    } else {
      els.assessmentAlert.hidden = true;
      els.assessmentAlert.classList.remove("is-strong");
      els.practiceWeakBtn.hidden = true;
      if (els.weakTopicChips) {
        els.weakTopicChips.hidden = true;
        els.weakTopicChips.innerHTML = "";
      }
    }

    const nodes = (rm.nodes || []).filter((n) => {
      if (!state.weakOnly) return true;
      const subReview = (n.subtopics || []).some((s) => s.assessment_badge === "needs_review");
      return n.assessment_badge === "needs_review" || subReview;
    });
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
    let groupWrap = null;

    for (const node of sortedNodes) {
      const groupName = (node.category || "Module").trim();
      if (groupName !== lastGroup) {
        groupIndex += 1;
        lastGroup = groupName;
        const lbl = document.createElement("div");
        lbl.className = "roadmap-group-label";
        lbl.textContent = `${String(groupIndex).padStart(2, "0")} · ${groupName}`;
        els.roadmapTree.appendChild(lbl);
        groupWrap = document.createElement("div");
        groupWrap.className = "roadmap-group-items";
        els.roadmapTree.appendChild(groupWrap);
      }

      const status = node.status || "pending";
      const nodeWrap = document.createElement("div");
      nodeWrap.className = "roadmap-node-wrap";

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "roadmap-node" + (node.id === state.activeNodeId ? " active" : "");

      const dotGlyph = status === "completed" ? "✓" : status === "skipped" ? "–" : "";
      const subs = Array.isArray(node.subtopics) ? node.subtopics : [];
      const doneSubs = subs.filter((s) => s.status === "completed").length;
      const statusText = subs.length > 0
        ? `${doneSubs}/${subs.length} subtopics`
        : status.replace("_", " ").replace(/^\w/, (c) => c.toUpperCase());

      let badgeHtml = "";
      if (node.assessment_badge === "needs_review") {
        badgeHtml = '<span class="step-badge warn">Review</span>';
      } else if (node.assessment_badge === "mastered") {
        badgeHtml = '<span class="step-badge mastered">Mastered</span>';
      }

      btn.innerHTML = `
        <span class="step-dot ${escapeHtml(status)}" aria-hidden="true">${dotGlyph}</span>
        <span class="step-body">
          <div class="roadmap-node-title">${escapeHtml(node.title)}</div>
          <div class="roadmap-node-sub">
            <span class="roadmap-node-meta">${escapeHtml(statusText)}</span>
            ${badgeHtml}
          </div>
        </span>
      `;
      btn.addEventListener("click", () => {
        if (state.activeNodeId === node.id) {
          state.expandedNodes[node.id] = state.expandedNodes[node.id] === false;
          renderRoadmap();
          return;
        }
        state.activeSubtopicId = null;
        state.expandedNodes[node.id] = true;
        selectRoadmapNode(node.id);
        setMobilePane("lesson");
      });
      nodeWrap.appendChild(btn);

      const isExpanded =
        state.expandedNodes[node.id] !== undefined
          ? Boolean(state.expandedNodes[node.id])
          : (node.id === state.activeNodeId || node.assessment_badge === "needs_review");

      if (subs.length > 0 && isExpanded) {
        const subList = document.createElement("div");
        subList.className = "roadmap-subtopics";
        for (const sub of subs) {
          const isDone = sub.status === "completed";
          const isActiveSub = node.id === state.activeNodeId && state.activeSubtopicId === sub.id;
          const row = document.createElement("div");
          row.className =
            "subtopic-row" +
            (isActiveSub ? " active" : "") +
            (isDone ? " is-completed" : "");

          const chk = document.createElement("button");
          chk.type = "button";
          chk.className = "subtopic-check" + (isDone ? " checked" : "");
          chk.title = isDone ? "Mark pending" : "Mark subtopic complete";
          chk.textContent = isDone ? "✓" : "";
          chk.addEventListener("click", (e) => {
            e.stopPropagation();
            updateNodeStatus(isDone ? "pending" : "completed", node.id, sub.id);
          });

          const lblSpan = document.createElement("span");
          lblSpan.className = "subtopic-label";
          lblSpan.textContent = sub.title;
          lblSpan.title = sub.title;

          row.appendChild(chk);
          row.appendChild(lblSpan);
          if (sub.assessment_badge === "needs_review") {
            const flag = document.createElement("span");
            flag.className = "subtopic-mini-flag";
            flag.textContent = "!";
            flag.title = "Needs Review";
            row.appendChild(flag);
          }

          row.addEventListener("click", () => {
            state.activeSubtopicId = sub.id;
            state.expandedNodes[node.id] = true;
            if (state.activeNodeId !== node.id) {
              selectRoadmapNode(node.id);
            } else {
              renderRoadmap();
              renderNodeDetails(null);
            }
            setMobilePane("lesson");
          });
          subList.appendChild(row);
        }
        nodeWrap.appendChild(subList);
      }

      (groupWrap || els.roadmapTree).appendChild(nodeWrap);
    }

    if (els.mindMapModal && !els.mindMapModal.hidden) {
      renderMindMap();
    }
  }

  function refreshTutorScopeLabel(node = getActiveNode(), sub = getActiveSubtopic()) {
    if (!els.tutorScopeLabel) return;
    els.tutorScopeLabel.textContent = node
      ? (sub ? `Scoped to: ${node.title} · ${sub.title}` : `Scoped to: ${node.title}`)
      : "Scoped to active topic";
  }

  function renderNodeDetails(detail) {
    const node = detail ? detail.node : getActiveNode();
    if (!node) return;

    const status = node.status || "pending";
    const sub = getActiveSubtopic();
    els.activeNodeCategory.textContent = node.category || "Topic";
    els.activeNodeTitle.textContent = node.title;
    els.activeNodeDesc.textContent = node.description || "";
    els.activeNodeStatusSelect.value = status;
    syncMarkCompleteButton(status);
    refreshTutorScopeLabel(node, sub);

    if (els.activeSubtopicPill) {
      if (sub) {
        els.activeSubtopicPill.hidden = false;
        els.activeSubtopicPill.textContent = `Subtopic: ${sub.title} ×`;
        els.activeSubtopicPill.title = "Click to clear subtopic focus";
      } else {
        els.activeSubtopicPill.hidden = true;
        els.activeSubtopicPill.textContent = "";
      }
    }

    const subs = Array.isArray(node.subtopics) ? node.subtopics : [];
    if (els.lessonSubtopicsBox && els.lessonSubtopicsGrid) {
      els.lessonSubtopicsGrid.innerHTML = "";
      els.lessonSubtopicsBox.hidden = subs.length === 0;
      for (const item of subs) {
        const isDone = item.status === "completed";
        const isSelected = state.activeSubtopicId === item.id;
        const pill = document.createElement("button");
        pill.type = "button";
        pill.className =
          "subtopic-pill" +
          (isSelected ? " active" : "") +
          (isDone ? " is-completed" : "") +
          (item.assessment_badge === "needs_review" ? " is-needs-review" : "");
        pill.innerHTML = `<span>${isDone ? "✓" : item.assessment_badge === "needs_review" ? "!" : "○"}</span><span>${escapeHtml(item.title)}</span>`;
        pill.title = "Click to scope AI Tutor; right-click or use sidebar checkbox to complete";
        pill.addEventListener("click", () => {
          state.activeSubtopicId = state.activeSubtopicId === item.id ? null : item.id;
          renderRoadmap();
          renderNodeDetails(detail || null);
        });
        els.lessonSubtopicsGrid.appendChild(pill);
      }
    }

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

    const activeSess = getActiveSession();
    if (!activeSess || !activeSess.messages || activeSess.messages.length === 0) {
      renderMessagesInto(els.hubMessages, [], null);
    }
  }

  async function selectRoadmapNode(nodeId) {
    if (!state.roadmap) return;
    state.activeNodeId = nodeId;
    renderRoadmap();
    renderNodeDetails(null);

    try {
      const uid = encodeURIComponent(state.settings.userId || "");
      const res = await authFetch(`${getApiBase()}/roadmap/${encodeURIComponent(state.roadmap.roadmap_id)}/node/${encodeURIComponent(nodeId)}?user_id=${uid}`);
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

  async function updateNodeStatus(newStatus, targetNodeId = null, subtopicId = null) {
    const nodeId = targetNodeId || state.activeNodeId;
    if (!state.roadmap || !nodeId || !state.settings.userId) return;
    if (!subtopicId && nodeId === state.activeNodeId) {
      els.activeNodeStatusSelect.value = newStatus;
      syncMarkCompleteButton(newStatus);
    }
    try {
      const payload = {
        user_id: state.settings.userId,
        node_id: nodeId,
        status: newStatus,
      };
      if (subtopicId) {
        payload.subtopic_id = subtopicId;
      }
      const res = await authFetch(`${getApiBase()}/roadmap/${encodeURIComponent(state.roadmap.roadmap_id)}/progress`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        state.roadmap = await res.json();
        renderRoadmap();
        renderNodeDetails(null);
        if (els.mindMapModal && !els.mindMapModal.hidden) {
          renderMindMap();
        }
      }
    } catch {
      // Ignore transient network failure
    }
  }

  async function loadRoadmapById(roadmapId) {
    if (!roadmapId) return;
    const uid = encodeURIComponent(state.settings.userId || "");
    const res = await authFetch(`${getApiBase()}/roadmap/${encodeURIComponent(roadmapId)}?user_id=${uid}`);
    if (!res.ok) return;
    state.roadmap = await res.json();
    state.activeSubtopicId = null;
    state.expandedNodes = {};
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
    if (els.hubChatCard) els.hubChatCard.classList.add("is-streaming");
    els.hubSendBtn.disabled = true;
    els.hubStopBtn.hidden = false;

    const recentHistory = session.messages
      .filter((m) => !m.streaming && !m.isError && m.content)
      .slice(-6)
      .map((m) => ({ role: m.role, content: String(m.content).slice(0, 1200) }));

    session.messages.push({ role: "user", content: query });
    const assistantMsg = {
      role: "assistant",
      content: "",
      statusText: "Checking guardrails & searching knowledge base...",
      sources: [],
      suggestedQuestions: [],
      streaming: true,
      isError: false,
    };
    session.messages.push(assistantMsg);
    saveSessions();
    renderChat();

    const activeContainers = [els.hubMessages];
    const getLastBubblePair = (container) => {
      const nodes = container.querySelectorAll(".message.assistant");
      const last = nodes[nodes.length - 1];
      return last
        ? {
            node: last,
            bubble: last.querySelector(".bubble"),
            sources: last.querySelector(".sources-box"),
            followups: last.querySelector(".followups-box"),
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
    const activeSub = getActiveSubtopic();
    const payload = {
      query,
      user_id: state.settings.userId || null,
      session_id: session.sessionId,
      request_id: generateUuid(),
      language: state.settings.language || "English",
      lms_name: state.settings.lmsName || null,
      roadmap_id: state.roadmap ? state.roadmap.roadmap_id : null,
      node_id: options.nodeId || (activeNode ? activeNode.id : null),
      subtopic: options.subtopic || (activeSub ? activeSub.title : null),
      course_slug: state.roadmap ? (state.roadmap.course_slug || null) : null,
      tutor_mode: options.tutorMode || "qa",
      filters: options.filters || (activeSub && activeSub.metadata_filter && Object.keys(activeSub.metadata_filter).length > 0
        ? activeSub.metadata_filter
        : (activeNode && activeNode.metadata_filter && Object.keys(activeNode.metadata_filter).length > 0
          ? activeNode.metadata_filter
          : null)),
      chat_history: recentHistory,
    };

    let finalized = false;

    try {
      const res = await authFetch(`${getApiBase()}/chat/stream`, {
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
          assistantMsg.suggestedQuestions = Array.isArray(data.suggested_questions) ? data.suggested_questions : [];
          if (data.language) assistantMsg.language = data.language;

          if (data.history_title && session.title === "New Conversation") {
            session.title = data.history_title;
          } else if (session.title === "New Conversation") {
            session.title = query.slice(0, 42);
          }

          let activeVoiceBtn = null;
          for (const container of activeContainers) {
            const pair = getLastBubblePair(container);
            if (!pair) continue;
            pair.bubble.classList.remove("streaming");
            if (assistantMsg.isError) pair.node.classList.add("error");
            pair.bubble.innerHTML = formatRagContent(assistantMsg.content);
            const actionsRow = pair.node.querySelector(".msg-actions");
            if (actionsRow && !assistantMsg.isError) {
              actionsRow.hidden = false;
              activeVoiceBtn = actionsRow.querySelector(".msg-voice-btn");
            }
            renderSourcesInto(pair.sources, assistantMsg.sources);
            if (pair.followups) {
              renderFollowupsInto(pair.followups, assistantMsg.suggestedQuestions);
            }
            container.scrollTop = container.scrollHeight;
          }

          if (state.settings.autoSpeak && !assistantMsg.isError && assistantMsg.content) {
            speakMessageText(assistantMsg.content, assistantMsg.language || state.settings.language || "English", activeVoiceBtn);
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
      if (els.hubChatCard) els.hubChatCard.classList.remove("is-streaming");
      els.hubSendBtn.disabled = false;
      els.hubStopBtn.hidden = true;
      saveSessions();
      renderSessions();
    }
  }

  // Onboarding & Login logic
  function formatLevelLabel(level) {
    const map = {
      zero: "0 to Beginner",
      beginner: "Beginner to Intermediate",
      intermediate: "Intermediate to Professional",
      professional: "Professional Mastery",
    };
    const key = String(level || "").trim().toLowerCase();
    return map[key] || (level ? String(level) : "");
  }

  function findAvailableCourse(rawText = "") {
    const q = String(rawText || "").trim().toLowerCase();
    if (!q || !Array.isArray(state.suggestions)) return null;
    const slugQ = q.replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
    return (
      state.suggestions.find(
        (s) =>
          String(s.title || "").trim().toLowerCase() === q ||
          (s.course_slug && String(s.course_slug).trim().toLowerCase() === slugQ) ||
          (s.roadmap_id && String(s.roadmap_id).trim().toLowerCase() === q)
      ) || null
    );
  }

  function renderCourseSuggestions(filterText = "") {
    const rawFilter = String(filterText || "").trim();
    const matched = findAvailableCourse(rawFilter);
    state.selectedCourseTitle = matched ? matched.title : "";

    const q = matched ? "" : rawFilter.toLowerCase();
    const list = state.suggestions.filter(
      (s) =>
        !q ||
        s.title.toLowerCase().includes(q) ||
        (s.tags || []).some((t) => String(t).toLowerCase().includes(q))
    );
    els.courseSuggestionChips.innerHTML = "";
    const selectedLower = state.selectedCourseTitle.toLowerCase();

    if (state.suggestions.length === 0) {
      els.courseSuggestionChips.innerHTML =
        '<p class="muted-empty">No courses are available yet. Ask an Admin to upload materials or generate roadmaps.</p>';
    } else if (list.length === 0) {
      els.courseSuggestionChips.innerHTML = `<p class="muted-empty">No available courses match "${escapeHtml(rawFilter)}". Select one of the available courses instead.</p>`;
    } else {
      for (const item of list) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "chip" + (selectedLower && selectedLower === item.title.toLowerCase() ? " selected" : "");
        btn.textContent = item.title;
        btn.addEventListener("click", () => {
          state.selectedCourseTitle = item.title;
          els.courseSearchInput.value = item.title;
          els.onboardingStatus.textContent = "";
          els.onboardingStatus.className = "kb-status";
          renderCourseSuggestions(item.title);
        });
        els.courseSuggestionChips.appendChild(btn);
      }
    }

    if (els.onboardingSubmitBtn) {
      els.onboardingSubmitBtn.disabled = !matched;
    }
  }

  function syncAdminUi() {
    const showAdminControls = Boolean(state.isAdmin && isAdminRoute);
    els.openKbDrawerBtn.hidden = !showAdminControls;
    if (!showAdminControls) {
      els.kbDrawer.hidden = true;
    }
    const uid = state.settings.userId || (isAdminRoute ? "admin" : "student_001");
    const shortName = state.settings.userName || uid;
    const fullTitle = state.settings.userName && state.settings.userName !== uid
      ? `${state.settings.userName} (${uid})`
      : uid;
    els.userBadge.textContent = showAdminControls ? `${shortName} · Admin` : shortName;
    els.userBadge.title = `${fullTitle} · Click to switch user`;
    els.userBadge.classList.toggle("is-admin", showAdminControls);
  }

  function syncModalStepper(activeStep) {
    if (els.loginModalCard) {
      els.loginModalCard.classList.toggle("is-login-split", activeStep === "login");
    }
    if (!els.modalStepper) return;
    const order = ["login", "course", "assessment"];
    const activeIdx = Math.max(0, order.indexOf(activeStep));
    els.modalStepper.querySelectorAll(".stepper-item").forEach((item) => {
      const idx = order.indexOf(item.dataset.step || "");
      item.classList.toggle("active", idx === activeIdx);
      item.classList.toggle("done", idx >= 0 && idx < activeIdx);
    });
  }

  function getAdminHeaders(extra = {}) {
    return getAuthHeaders(extra);
  }

  function configureLoginStepForRole() {
    const resolvedRole = isAdminRoute ? "admin" : "student";
    state.loginRole = resolvedRole;
    els.adminKeyRow.hidden = false;
    if (resolvedRole === "admin") {
      els.loginBadge.textContent = "Admin Access";
      els.onboardingTitle.textContent = "Admin Console · Knowledge Base";
      els.loginSubtitle.textContent = "Sign in with an Admin ID and Admin Passcode to manage documents and course roadmaps.";
      els.loginIdLabel.textContent = "Admin User ID";
      els.loginUserId.placeholder = "admin";
      if (els.loginPassLabel) els.loginPassLabel.textContent = "Admin Passcode";
      els.loginAdminKey.placeholder = "Enter admin passcode";
      els.loginAdminKey.required = false;
      els.loginAdminKey.minLength = 0;
      const curVal = (els.loginUserId.value || "").trim();
      if (!curVal || curVal === "student_001") {
        els.loginUserId.value = state.isAdmin && state.settings.userId ? state.settings.userId : "admin";
      }
      els.loginUserName.value = state.isAdmin && state.settings.userName ? state.settings.userName : els.loginUserName.value;
      els.closeLoginBtn.hidden = !state.hasEnteredHub || !state.isAdmin;
    } else {
      els.loginBadge.textContent = "Student Login";
      els.onboardingTitle.textContent = "Welcome to AI LMS Learning Hub";
      els.loginSubtitle.textContent = "Sign in with your Student ID and Passcode / PIN to launch your Learning Hub.";
      els.loginIdLabel.textContent = "Student / User ID";
      els.loginUserId.placeholder = "student_001";
      if (els.loginPassLabel) els.loginPassLabel.textContent = "Password / PIN";
      els.loginAdminKey.placeholder = "Enter or create 4+ char PIN";
      els.loginAdminKey.required = true;
      els.loginAdminKey.minLength = 4;
      const curVal = (els.loginUserId.value || "").trim();
      if (!curVal || curVal === "admin") {
        els.loginUserId.value = (!state.isAdmin && state.settings.userId) ? state.settings.userId : "student_001";
      }
      els.loginUserName.value = (!state.isAdmin && state.settings.userName) ? state.settings.userName : els.loginUserName.value;
      els.closeLoginBtn.hidden = !state.hasEnteredHub;
    }
  }

  function openOnboardingModal(showCourseStepOnly = false) {
    els.onboardingModal.hidden = false;
    els.onboardingModal.classList.toggle("is-fullscreen-gate", !state.hasEnteredHub);
    els.loginStep.hidden = showCourseStepOnly;
    els.courseQuestionStep.hidden = !showCourseStepOnly;
    els.assessmentStep.hidden = true;
    syncModalStepper(showCourseStepOnly ? "course" : "login");
    els.closeOnboardingBtn.hidden = !state.hasEnteredHub || !state.roadmap;
    els.loginStatus.textContent = "";
    els.loginStatus.className = "kb-status";
    els.onboardingStatus.textContent = "";
    els.onboardingStatus.className = "kb-status";
    els.assessmentStatus.textContent = "";
    els.assessmentStatus.className = "kb-status";
    els.loginAdminKey.value = "";
    const activeLevel = state.selectedSkillLevel || "zero";
    els.skillLevelPills.querySelectorAll(".skill-pill").forEach((pill) => {
      pill.classList.toggle("active", pill.dataset.level === activeLevel);
    });
    if (showCourseStepOnly && !state.pendingAssessment) {
      els.learningGoalInput.value = "";
    }
    configureLoginStepForRole();
    if (showCourseStepOnly) {
      renderCourseSuggestions(els.courseSearchInput.value);
      loadSuggestions();
    }
  }

  function updateAssessmentProgress() {
    const questions = (state.pendingAssessment && state.pendingAssessment.questions) || [];
    const total = questions.length || 5;
    const answered = questions.filter((q) => state.assessmentAnswers[q.id] !== undefined).length;
    const pct = Math.round((answered / total) * 100);
    els.assessmentProgressText.textContent = `${answered} / ${total} answered`;
    els.assessmentProgressFill.style.width = `${pct}%`;
    setSvgRingPercent(els.assessmentRingArc, pct, 18);
  }

  function renderDiagnosticQuiz(data) {
    state.pendingAssessment = data;
    state.assessmentAnswers = {};
    const questions = data.questions || [];
    els.assessmentTitle.textContent = `${data.course_title} · Diagnostic Check`;
    els.assessmentSub.textContent = `Level: ${formatLevelLabel(data.skill_level)}. Answer all ${questions.length} questions so we can tailor your roadmap and AI Tutor.`;
    els.assessmentStatus.textContent = "";
    els.assessmentStatus.className = "kb-status";
    els.assessmentQuestionsBox.innerHTML = "";

    questions.forEach((q, qIdx) => {
      const card = document.createElement("div");
      card.className = "quiz-item";

      const head = document.createElement("div");
      head.className = "quiz-item-head";
      head.innerHTML = `<span class="quiz-topic-tag">Q${qIdx + 1} · ${escapeHtml(q.topic || "Concept")}</span>`;
      card.appendChild(head);

      const qText = document.createElement("p");
      qText.className = "quiz-question";
      qText.textContent = q.question;
      card.appendChild(qText);

      const optsWrap = document.createElement("div");
      optsWrap.className = "quiz-options";
      const letters = ["A", "B", "C", "D"];

      (q.options || []).forEach((optText, optIdx) => {
        const lbl = document.createElement("label");
        lbl.className = "quiz-option";

        const radio = document.createElement("input");
        radio.type = "radio";
        radio.name = `quiz_${q.id}`;
        radio.value = String(optIdx);
        radio.addEventListener("change", () => {
          state.assessmentAnswers[q.id] = optIdx;
          updateAssessmentProgress();
        });

        const span = document.createElement("span");
        span.textContent = `${letters[optIdx] || optIdx + 1}. ${optText}`;

        lbl.appendChild(radio);
        lbl.appendChild(span);
        optsWrap.appendChild(lbl);
      });

      card.appendChild(optsWrap);
      els.assessmentQuestionsBox.appendChild(card);
    });

    updateAssessmentProgress();
    els.loginStep.hidden = true;
    els.courseQuestionStep.hidden = true;
    els.assessmentStep.hidden = false;
    syncModalStepper("assessment");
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

  async function applyBackendSessionState(data, fallbackName = "") {
    const cleanUid = String(data.user_id || state.settings.userId || "").trim();
    if (isAdminRoute && !data.is_admin) {
      clearAuthToken();
      exitToAuthGate(false, "Admin sign-in is required on /admin.");
      return;
    }
    if (!isAdminRoute && data.is_admin) {
      clearAuthToken();
      exitToAuthGate(false);
      return;
    }

    state.settings.userId = cleanUid;
    if (data.name) {
      state.settings.userName = data.name;
    } else if (fallbackName) {
      state.settings.userName = fallbackName.trim();
    } else {
      state.settings.userName = "";
    }
    state.isAdmin = Boolean(data.is_admin);
    state.loginRole = state.isAdmin ? "admin" : "student";
    els.userIdInput.value = cleanUid;
    saveSettings();
    syncAdminUi();
    loadUserSessions(cleanUid);

    state.suggestions = data.suggestions || [];
    if (state.isAdmin && isAdminRoute) {
      if (data.profile && data.profile.active_roadmap_id) {
        await loadRoadmapById(data.profile.active_roadmap_id);
      }
      enterLearningHubUi();
      loadAdminCourses();
      if (!data.profile || !data.profile.active_roadmap_id) {
        els.kbDrawer.hidden = false;
      }
      return;
    }

    if (data.require_onboarding || !data.profile || !data.profile.active_roadmap_id) {
      exitToAuthGate(true);
    } else {
      await loadRoadmapById(data.profile.active_roadmap_id);
      enterLearningHubUi();
    }
  }

  async function bootstrapAuth() {
    const token = getAuthToken();
    if (!token) {
      exitToAuthGate(false);
      return;
    }
    try {
      const res = await authFetch(`${getApiBase()}/auth/me`);
      if (!res.ok) {
        clearAuthToken();
        exitToAuthGate(false);
        return;
      }
      const data = await res.json();
      await applyBackendSessionState(data);
    } catch {
      exitToAuthGate(false, "Unable to verify session with backend.");
    }
  }

  async function performLogin(userId, name = "", role = "student", password = "") {
    const cleanUid = (userId || "").trim();
    if (!cleanUid) {
      exitToAuthGate(false);
      return;
    }

    els.loginStatus.textContent = "";
    els.loginStatus.className = "kb-status";
    if (els.loginModalCard) els.loginModalCard.classList.remove("is-error-shake");

    try {
      const res = await fetch(`${getApiBase()}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: cleanUid,
          name: (name || "").trim() || null,
          role: role === "admin" ? "admin" : "student",
          password: (password || "").trim() || null,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      if (!data.access_token) {
        throw new Error("Server did not return a JWT access token.");
      }
      setAuthToken(data.access_token);
      await applyBackendSessionState(data, name);
    } catch (err) {
      els.loginStatus.textContent = `${role === "admin" ? "Admin sign-in" : "Sign-in"} failed: ${err.message}`;
      els.loginStatus.className = "kb-status err";
      if (els.loginModalCard) {
        els.loginModalCard.classList.remove("is-error-shake");
        void els.loginModalCard.offsetWidth;
        els.loginModalCard.classList.add("is-error-shake");
      }
    }
  }

  function applyTheme(theme) {
    const resolved = theme === "dark" ? "dark" : "light";
    const root = document.documentElement;
    root.classList.add("is-theme-switching");
    root.setAttribute("data-theme", resolved);
    if (document.body) {
      document.body.setAttribute("data-theme", resolved);
    }
    void root.offsetHeight;
    requestAnimationFrame(() => root.classList.remove("is-theme-switching"));
    try {
      localStorage.setItem(THEME_KEY, resolved);
    } catch {
      // Ignore storage error
    }
    const nextIcon = resolved === "dark" ? "☀" : "☾";
    const nextLabel = resolved === "dark" ? "Light" : "Dark";
    if (els.themeIcon && els.themeLabel) {
      els.themeIcon.textContent = nextIcon;
      els.themeLabel.textContent = nextLabel;
    }
    if (els.mmThemeIcon && els.mmThemeLabel) {
      els.mmThemeIcon.textContent = nextIcon;
      els.mmThemeLabel.textContent = nextLabel;
    }
    if (els.gateThemeIcon && els.gateThemeLabel) {
      els.gateThemeIcon.textContent = nextIcon;
      els.gateThemeLabel.textContent = nextLabel;
    }
    if (els.mindMapModal && !els.mindMapModal.hidden) {
      requestAnimationFrame(() => drawMindMapEdges());
    }
  }

  // Interactive Horizontal Mind-Map Logic
  function applyMindMapZoom() {
    if (els.mindMapStage) {
      els.mindMapStage.style.transform = `scale(${state.mindMapScale})`;
    }
    if (els.mmZoomLabel) {
      els.mmZoomLabel.textContent = `${Math.round(state.mindMapScale * 100)}%`;
    }
  }

  function updateMindMapInspector() {
    if (!els.mindMapInspector || !state.roadmap) return;
    const nodes = state.roadmap.nodes || [];
    const node = nodes.find((n) => n.id === state.mmSelectedNodeId) || getActiveNode();
    if (!node) {
      els.mindMapInspector.hidden = true;
      return;
    }
    const subs = Array.isArray(node.subtopics) ? node.subtopics : [];
    const sub = state.mmSelectedSubtopicId ? subs.find((s) => s.id === state.mmSelectedSubtopicId) : null;
    els.mindMapInspector.hidden = false;
    els.mmInspKicker.textContent = sub ? `${node.title} · Subtopic` : `${node.category || "Module"} · Topic`;
    els.mmInspTitle.textContent = sub ? sub.title : node.title;
    const isDone = sub ? sub.status === "completed" : node.status === "completed";
    els.mmToggleDoneBtn.textContent = isDone ? "Completed ✓" : "Mark Done ✓";
  }

  function drawMindMapEdges() {
    const svg = els.mindMapEdgesSvg;
    const stage = els.mindMapStage;
    const rootEl = document.getElementById("mmRootNode");
    if (!svg || !stage || !rootEl) return;

    const scale = state.mindMapScale || 1;
    const stageRect = stage.getBoundingClientRect();
    const w = Math.max(stage.scrollWidth, stageRect.width / scale);
    const h = Math.max(stage.scrollHeight, stageRect.height / scale);
    svg.setAttribute("width", String(Math.ceil(w)));
    svg.setAttribute("height", String(Math.ceil(h)));
    svg.setAttribute("viewBox", `0 0 ${Math.ceil(w)} ${Math.ceil(h)}`);
    svg.innerHTML = "";

    const ptRight = (el) => {
      const r = el.getBoundingClientRect();
      return { x: (r.right - stageRect.left) / scale, y: (r.top + r.height / 2 - stageRect.top) / scale };
    };
    const ptLeft = (el) => {
      const r = el.getBoundingClientRect();
      return { x: (r.left - stageRect.left) / scale, y: (r.top + r.height / 2 - stageRect.top) / scale };
    };
    const ptTop = (el) => {
      const r = el.getBoundingClientRect();
      return { x: (r.left + r.width / 2 - stageRect.left) / scale, y: (r.top - stageRect.top) / scale };
    };
    const ptBottom = (el) => {
      const r = el.getBoundingClientRect();
      return { x: (r.left + r.width / 2 - stageRect.left) / scale, y: (r.bottom - stageRect.top) / scale };
    };
    const addCurve = (p1, p2, tone, dim = false, vertical = false, extraClass = "") => {
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      let d;
      if (vertical) {
        const dy = Math.max(20, Math.abs(p2.y - p1.y) * 0.45);
        d = `M ${p1.x} ${p1.y} C ${p1.x} ${p1.y + dy}, ${p2.x} ${p2.y - dy}, ${p2.x} ${p2.y}`;
      } else {
        const dx = Math.max(26, Math.abs(p2.x - p1.x) * 0.52);
        const dir = p2.x >= p1.x ? 1 : -1;
        d = `M ${p1.x} ${p1.y} C ${p1.x + dx * dir} ${p1.y}, ${p2.x - dx * dir} ${p2.y}, ${p2.x} ${p2.y}`;
      }
      path.setAttribute("d", d);
      path.setAttribute("class", `mm-edge-path tone-${tone}${extraClass ? ` ${extraClass}` : ""}` + (dim ? " is-dim" : ""));
      svg.appendChild(path);
    };

    const branches = Array.from(stage.querySelectorAll(".mm-module-branch"));
    const isSpineVisible = branches.some((b) => {
      const hub = b.querySelector(".mm-spine-node");
      return hub && hub.offsetParent !== null;
    });

    if (isSpineVisible) {
      let prevAnchor = ptBottom(rootEl);
      branches.forEach((branchEl) => {
        const modEl = branchEl.querySelector(".mm-module-card");
        const hubEl = branchEl.querySelector(".mm-spine-node");
        if (!modEl || !hubEl) return;
        const modId = modEl.dataset.nodeId;
        const tone = modEl.dataset.tone || "cyan";
        const isDim = modEl.classList.contains("is-dim");

        addCurve(prevAnchor, ptTop(hubEl), "cyan", isDim, true, "mm-spine-trunk");
        addCurve(ptRight(modEl), ptLeft(hubEl), tone, isDim, false);

        const hubOut = ptRight(hubEl);
        branchEl.querySelectorAll(`.mm-subtopic-pill[data-node-id="${CSS.escape(modId)}"]`).forEach((subEl) => {
          const subTone = subEl.dataset.tone || tone;
          const subDim = subEl.classList.contains("is-dim");
          addCurve(hubOut, ptLeft(subEl), subTone, subDim, false);
        });

        prevAnchor = ptBottom(hubEl);
      });
    } else {
      let prevModEl = null;
      branches.forEach((branchEl) => {
        const modEl = branchEl.querySelector(".mm-module-card");
        if (!modEl) return;
        const modId = modEl.dataset.nodeId;
        const tone = modEl.dataset.tone || "cyan";
        const isDim = modEl.classList.contains("is-dim");
        if (!prevModEl) {
          addCurve(ptBottom(rootEl), ptTop(modEl), "cyan", isDim, true, "mm-spine-trunk");
        } else {
          const p1 = { x: (prevModEl.getBoundingClientRect().left + 6 - stageRect.left) / scale, y: ptBottom(prevModEl).y };
          const p2 = { x: (modEl.getBoundingClientRect().left + 6 - stageRect.left) / scale, y: ptTop(modEl).y };
          addCurve(p1, p2, "cyan", isDim, true, "mm-spine-trunk");
        }
        const modAnchorX = (modEl.getBoundingClientRect().left + 12 - stageRect.left) / scale;
        const modAnchorY = ptBottom(modEl).y;
        branchEl.querySelectorAll(`.mm-subtopic-pill[data-node-id="${CSS.escape(modId)}"]`).forEach((subEl) => {
          const subTone = subEl.dataset.tone || tone;
          const subDim = subEl.classList.contains("is-dim");
          const pLeft = ptLeft(subEl);
          const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
          path.setAttribute("d", `M ${modAnchorX} ${modAnchorY} C ${modAnchorX} ${pLeft.y}, ${modAnchorX} ${pLeft.y}, ${pLeft.x} ${pLeft.y}`);
          path.setAttribute("class", `mm-edge-path tone-${subTone}` + (subDim ? " is-dim" : ""));
          svg.appendChild(path);
        });
        prevModEl = modEl;
      });
    }

    if (els.mindMapMiniSvg) {
      const mini = els.mindMapMiniSvg;
      mini.innerHTML = "";
      const vbW = 120;
      const vbH = 144;
      const pad = 6;
      const uniScale = Math.min((vbW - pad * 2) / Math.max(w, 1), (vbH - pad * 2) / Math.max(h, 1));
      const offsetX = (vbW - w * uniScale) / 2;
      const offsetY = pad;
      const addMiniRect = (el, fill, radius = "2") => {
        if (el.offsetParent === null) return;
        const r = el.getBoundingClientRect();
        const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
        rect.setAttribute("x", String(offsetX + ((r.left - stageRect.left) / scale) * uniScale));
        rect.setAttribute("y", String(offsetY + ((r.top - stageRect.top) / scale) * uniScale));
        rect.setAttribute("width", String(Math.max(4, (r.width / scale) * uniScale)));
        rect.setAttribute("height", String(Math.max(3, (r.height / scale) * uniScale)));
        rect.setAttribute("rx", radius);
        rect.setAttribute("fill", fill);
        mini.appendChild(rect);
      };
      const styles = getComputedStyle(document.documentElement);
      const rootFill = (styles.getPropertyValue("--accent-strong") || "#0284c7").trim();
      const modFill = (styles.getPropertyValue("--accent-2") || "#f97316").trim();
      const subFill = (styles.getPropertyValue("--accent-border") || "#7dd3fc").trim();
      addMiniRect(rootEl, rootFill, "4");
      stage.querySelectorAll(".mm-spine-node").forEach((s) => addMiniRect(s, rootFill, "4"));
      stage.querySelectorAll(".mm-module-card").forEach((m) => addMiniRect(m, modFill));
      stage.querySelectorAll(".mm-subtopic-pill").forEach((s) => addMiniRect(s, subFill));
    }
  }

  function renderMindMap() {
    const rm = state.roadmap;
    if (!rm || !els.mindMapColumns) return;

    const summary = rm.summary || {};
    const doneSubs = summary.completed_subtopics || 0;
    const totalSubs = summary.total_subtopics || 0;
    els.mindMapTitle.textContent = `${rm.title || "Course"} · Graphical Mind-Map`;
    const mmPct = totalSubs > 0
      ? Math.round((doneSubs / totalSubs) * 100)
      : Math.round(((summary.completed_count || 0) / Math.max(1, summary.total_nodes || 1)) * 100);
    setSvgRingPercent(els.mmProgressRingArc, mmPct, 12);
    els.mindMapProgressPill.textContent = totalSubs > 0
      ? `${doneSubs} / ${totalSubs} Subtopics Mastered`
      : `${summary.completed_count || 0} / ${summary.total_nodes || 0} Completed`;

    els.mindMapColumns.innerHTML = "";
    const rootNode = document.createElement("div");
    rootNode.id = "mmRootNode";
    rootNode.className = "mm-root-node";
    rootNode.textContent = rm.title || "Course Curriculum";
    els.mindMapColumns.appendChild(rootNode);

    const modStack = document.createElement("div");
    modStack.className = "mm-modules-stack";
    const sortedNodes = [...(rm.nodes || [])].sort((a, b) => (Number(a.level) || 999) - (Number(b.level) || 999));

    sortedNodes.forEach((node, idx) => {
      const subs = Array.isArray(node.subtopics) ? node.subtopics : [];
      const doneSubsCount = subs.filter((s) => s.status === "completed").length;
      const pct = subs.length
        ? Math.round((doneSubsCount / subs.length) * 100)
        : (node.status === "completed" ? 100 : node.status === "in_progress" ? 40 : 0);
      const hasWeakSub = subs.some((s) => s.assessment_badge === "needs_review");
      const nodeNeedsReview = node.assessment_badge === "needs_review" || hasWeakSub;
      const dimNode = state.mmWeakOnly && !nodeNeedsReview;

      let tone = "cyan";
      let pillClass = "";
      let pillLabel = "Pending";
      if (node.status === "completed" || node.assessment_badge === "mastered") {
        tone = "emerald";
        pillClass = "mastered";
        pillLabel = node.status === "completed" ? "Completed ✓" : "Mastered ✓";
      } else if (nodeNeedsReview) {
        tone = "amber";
        pillClass = "review";
        pillLabel = "Needs Review";
      } else if (node.id === state.activeNodeId || node.status === "in_progress") {
        tone = "cyan";
        pillClass = "active";
        pillLabel = "Active";
      }

      const branch = document.createElement("div");
      branch.className = "mm-module-branch";

      const modCard = document.createElement("button");
      modCard.type = "button";
      modCard.dataset.nodeId = node.id;
      modCard.dataset.tone = tone;
      modCard.className =
        "mm-module-card" +
        (node.status === "completed" || node.assessment_badge === "mastered" ? " is-mastered" : "") +
        (nodeNeedsReview ? " is-needs-review" : "") +
        (state.mmSelectedNodeId === node.id && !state.mmSelectedSubtopicId ? " is-selected" : "") +
        (dimNode ? " is-dim" : "");
      const modPrefix = String(idx + 1).padStart(2, "0");
      modCard.innerHTML = `
        <span class="mm-card-kicker">${modPrefix} · ${escapeHtml(node.category || "Module")}</span>
        <span class="mm-card-title">${escapeHtml(node.title)}</span>
        <div class="mm-card-badges">
          <span class="mm-status-pill ${pillClass}">${escapeHtml(pillLabel)}</span>
        </div>
        <div class="mm-card-progress">
          <div class="mm-card-progress-track">
            <div class="mm-card-progress-fill" style="width: ${pct}%"></div>
          </div>
          <span class="mm-card-progress-label">${subs.length ? `${doneSubsCount}/${subs.length} completed` : pillLabel}</span>
        </div>
      `;
      modCard.addEventListener("click", () => {
        state.mmSelectedNodeId = node.id;
        state.mmSelectedSubtopicId = null;
        renderMindMap();
      });
      modCard.addEventListener("dblclick", () => {
        closeMindMapModal();
        state.activeSubtopicId = null;
        selectRoadmapNode(node.id);
      });
      branch.appendChild(modCard);

      const spineHub = document.createElement("div");
      spineHub.className = "mm-spine-hub";
      const spineNum = document.createElement("div");
      spineNum.className =
        "mm-spine-node" +
        (node.status === "completed" || node.assessment_badge === "mastered" ? " is-mastered" : "") +
        (nodeNeedsReview ? " is-needs-review" : "") +
        (dimNode ? " is-dim" : "");
      spineNum.textContent = String(idx + 1);
      spineHub.appendChild(spineNum);
      branch.appendChild(spineHub);

      const subCol = document.createElement("div");
      subCol.className = "mm-subtopics-col";
      for (const sub of subs) {
        const subDone = sub.status === "completed";
        const subReview = sub.assessment_badge === "needs_review";
        const subSelected = state.mmSelectedNodeId === node.id && state.mmSelectedSubtopicId === sub.id;
        const dimSub = state.mmWeakOnly && !subReview;
        const subTone = subSelected ? "amber" : (subDone ? "emerald" : (subReview ? "amber" : "cyan"));

        const subBtn = document.createElement("button");
        subBtn.type = "button";
        subBtn.dataset.nodeId = node.id;
        subBtn.dataset.subId = sub.id;
        subBtn.dataset.tone = subTone;
        subBtn.className =
          "mm-subtopic-pill" +
          (subDone ? " is-completed" : "") +
          (subReview ? " is-needs-review" : "") +
          (subSelected ? " is-selected" : "") +
          (dimSub ? " is-dim" : "");
        const glyph = subDone ? "✓" : (subReview ? "!" : (subSelected ? "⚡" : "○"));
        subBtn.innerHTML = `<span class="mm-sub-glyph" aria-hidden="true">${glyph}</span><span>${escapeHtml(sub.title)}</span>`;
        subBtn.addEventListener("click", () => {
          state.mmSelectedNodeId = node.id;
          state.mmSelectedSubtopicId = sub.id;
          renderMindMap();
        });
        subBtn.addEventListener("dblclick", () => {
          closeMindMapModal();
          state.activeSubtopicId = sub.id;
          state.expandedNodes[node.id] = true;
          selectRoadmapNode(node.id);
        });
        subCol.appendChild(subBtn);
      }
      branch.appendChild(subCol);
      modStack.appendChild(branch);
    });

    els.mindMapColumns.appendChild(modStack);
    updateMindMapInspector();
    applyMindMapZoom();
    requestAnimationFrame(() => drawMindMapEdges());
  }

  function openMindMapModal() {
    if (!els.mindMapModal || !state.roadmap) return;
    state.mmSelectedNodeId = state.activeNodeId || ((state.roadmap.nodes || [])[0] && state.roadmap.nodes[0].id) || null;
    state.mmSelectedSubtopicId = state.activeSubtopicId || null;
    els.mindMapModal.hidden = false;
    renderMindMap();
  }

  function closeMindMapModal() {
    if (els.mindMapModal) {
      els.mindMapModal.hidden = true;
    }
  }

  // Event listeners
  els.themeToggleBtn.addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
    applyTheme(current === "dark" ? "light" : "dark");
  });
  if (els.gateThemeToggleBtn) {
    els.gateThemeToggleBtn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
      applyTheme(current === "dark" ? "light" : "dark");
    });
  }

  function closeTutorMenu() {
    if (els.tutorMenuPopover) {
      els.tutorMenuPopover.hidden = true;
    }
    if (els.tutorMenuBtn) {
      els.tutorMenuBtn.setAttribute("aria-expanded", "false");
    }
  }

  els.newChatBtn.addEventListener("click", createSession);
  if (els.tutorMenuBtn && els.tutorMenuPopover) {
    els.tutorMenuBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const willOpen = els.tutorMenuPopover.hidden;
      els.tutorMenuPopover.hidden = !willOpen;
      els.tutorMenuBtn.setAttribute("aria-expanded", String(willOpen));
    });
    document.addEventListener("click", (e) => {
      if (!els.tutorMenuPopover.hidden && !els.tutorMenuPopover.contains(e.target) && e.target !== els.tutorMenuBtn) {
        closeTutorMenu();
      }
    });
  }
  if (els.clearChatBtn) {
    els.clearChatBtn.addEventListener("click", () => {
      closeTutorMenu();
      clearActiveChat();
    });
  }
  if (els.clearAllChatsBtn) {
    els.clearAllChatsBtn.addEventListener("click", () => {
      closeTutorMenu();
      clearAllChatTabs();
    });
  }
  if (els.deleteChatTabBtn) {
    els.deleteChatTabBtn.addEventListener("click", () => {
      closeTutorMenu();
      deleteActiveChatTab();
    });
  }

  if (els.signOutBtn) {
    els.signOutBtn.addEventListener("click", () => {
      clearAuthToken();
      state.roadmap = null;
      state.isAdmin = false;
      state.loginRole = isAdminRoute ? "admin" : "student";
      syncAdminUi();
      exitToAuthGate(false);
    });
  }

  els.hubSessionSelect.addEventListener("change", () => {
    if (state.sending) return;
    state.activeSessionId = els.hubSessionSelect.value;
    renderSessions();
    renderChat();
  });

  els.switchCourseBtn.addEventListener("click", () => openOnboardingModal(true));

  els.mobilePaneBar.querySelectorAll(".mobile-pane-tab").forEach((btn) => {
    btn.addEventListener("click", () => setMobilePane(btn.dataset.pane || "lesson"));
  });

  els.notesTabSummary.addEventListener("click", () => setNotesTab("summary"));
  els.notesTabFiles.addEventListener("click", () => setNotesTab("files"));

  els.openKbDrawerBtn.addEventListener("click", () => {
    if (!isAdminRoute || !state.isAdmin) return;
    els.kbDrawer.hidden = false;
    loadAdminCourses();
  });
  els.userBadge.addEventListener("click", () => openOnboardingModal(false));
  els.closeLoginBtn.addEventListener("click", () => {
    els.onboardingModal.hidden = true;
  });
  els.closeKbDrawerBtn.addEventListener("click", () => {
    els.kbDrawer.hidden = true;
  });
  els.kbDrawer.addEventListener("click", (e) => {
    if (e.target === els.kbDrawer) els.kbDrawer.hidden = true;
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (els.mindMapModal && !els.mindMapModal.hidden) {
        closeMindMapModal();
        return;
      }
      if (!els.kbDrawer.hidden) els.kbDrawer.hidden = true;
      if (!els.onboardingModal.hidden) {
        const canClose = (!els.loginStep.hidden && !els.closeLoginBtn.hidden)
          || (!els.courseQuestionStep.hidden && !els.closeOnboardingBtn.hidden);
        if (canClose) {
          els.onboardingModal.hidden = true;
        }
      }
    }
  });

  if (els.openMindMapBtn) {
    els.openMindMapBtn.addEventListener("click", openMindMapModal);
  }
  if (els.closeMindMapBtn) {
    els.closeMindMapBtn.addEventListener("click", closeMindMapModal);
  }
  if (els.mmThemeToggleBtn) {
    els.mmThemeToggleBtn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
      applyTheme(current === "dark" ? "light" : "dark");
    });
  }
  if (els.mindMapWeakFilter) {
    els.mindMapWeakFilter.addEventListener("change", () => {
      state.mmWeakOnly = els.mindMapWeakFilter.checked;
      renderMindMap();
    });
  }
  if (els.mmZoomInBtn) {
    els.mmZoomInBtn.addEventListener("click", () => {
      state.mindMapScale = Math.min(1.45, Number((state.mindMapScale + 0.12).toFixed(2)));
      applyMindMapZoom();
      setTimeout(drawMindMapEdges, 170);
    });
  }
  if (els.mmZoomOutBtn) {
    els.mmZoomOutBtn.addEventListener("click", () => {
      state.mindMapScale = Math.max(0.6, Number((state.mindMapScale - 0.12).toFixed(2)));
      applyMindMapZoom();
      setTimeout(drawMindMapEdges, 170);
    });
  }
  if (els.mmZoomFitBtn) {
    els.mmZoomFitBtn.addEventListener("click", () => {
      state.mindMapScale = 1;
      applyMindMapZoom();
      setTimeout(drawMindMapEdges, 170);
      if (els.mindMapViewport) {
        els.mindMapViewport.scrollTo({ top: 0, left: 0, behavior: "smooth" });
      }
    });
  }
  if (els.mmToggleDoneBtn) {
    els.mmToggleDoneBtn.addEventListener("click", () => {
      if (!state.roadmap || !state.mmSelectedNodeId) return;
      const node = (state.roadmap.nodes || []).find((n) => n.id === state.mmSelectedNodeId);
      if (!node) return;
      if (state.mmSelectedSubtopicId) {
        const sub = (node.subtopics || []).find((s) => s.id === state.mmSelectedSubtopicId);
        const nextStatus = sub && sub.status === "completed" ? "pending" : "completed";
        updateNodeStatus(nextStatus, node.id, state.mmSelectedSubtopicId);
      } else {
        const nextStatus = node.status === "completed" ? "in_progress" : "completed";
        updateNodeStatus(nextStatus, node.id, null);
      }
    });
  }
  if (els.mmOpenLessonBtn) {
    els.mmOpenLessonBtn.addEventListener("click", () => {
      if (!state.mmSelectedNodeId) return;
      const targetNodeId = state.mmSelectedNodeId;
      const targetSubId = state.mmSelectedSubtopicId;
      closeMindMapModal();
      state.activeSubtopicId = targetSubId || null;
      state.expandedNodes[targetNodeId] = true;
      selectRoadmapNode(targetNodeId);
      setMobilePane("lesson");
    });
  }
  if (els.mmAskTutorBtn) {
    els.mmAskTutorBtn.addEventListener("click", () => {
      if (!state.roadmap || !state.mmSelectedNodeId) return;
      const node = (state.roadmap.nodes || []).find((n) => n.id === state.mmSelectedNodeId);
      const sub = node && state.mmSelectedSubtopicId
        ? (node.subtopics || []).find((s) => s.id === state.mmSelectedSubtopicId)
        : null;
      const topic = sub ? `${node.title}: ${sub.title}` : (node ? node.title : state.roadmap.title);
      closeMindMapModal();
      state.activeSubtopicId = sub ? sub.id : null;
      state.expandedNodes[state.mmSelectedNodeId] = true;
      selectRoadmapNode(state.mmSelectedNodeId);
      setMobilePane("tutor");
      sendChatQuery(`Explain ${topic} simply with key points`, {
        nodeId: state.mmSelectedNodeId,
        subtopic: sub ? sub.title : null,
        tutorMode: "explain",
      });
    });
  }
  if (els.activeSubtopicPill) {
    els.activeSubtopicPill.addEventListener("click", () => {
      state.activeSubtopicId = null;
      renderRoadmap();
      renderNodeDetails(null);
    });
  }
  window.addEventListener("resize", () => {
    if (els.mindMapModal && !els.mindMapModal.hidden) {
      drawMindMapEdges();
    }
  });

  els.closeOnboardingBtn.addEventListener("click", () => {
    els.onboardingModal.hidden = true;
  });

  els.hubStopBtn.addEventListener("click", () => {
    if (state.abortController) state.abortController.abort();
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

  wireComposer(els.hubChatForm, els.hubQueryInput, els.hubCharCount);

  if (els.hubLanguageSelect) {
    els.hubLanguageSelect.addEventListener("change", () => {
      state.settings.language = els.hubLanguageSelect.value || "English";
      saveSettings();
      syncVoiceLanguageUi();
    });
  }

  if (els.voiceAutoSpeakBtn) {
    els.voiceAutoSpeakBtn.addEventListener("click", () => {
      state.settings.autoSpeak = !state.settings.autoSpeak;
      if (!state.settings.autoSpeak) stopVoicePlayback();
      saveSettings();
      syncVoiceLanguageUi();
    });
  }

  async function toggleVoiceRecording() {
    if (state.sending) return;
    if (state.recording && state.mediaRecorder) {
      state.mediaRecorder.stop();
      return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      els.tutorScopeLabel.textContent = "Microphone API unavailable in this browser";
      return;
    }
    stopVoicePlayback();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : (MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "");
      const recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
      state.audioChunks = [];
      state.mediaRecorder = recorder;
      state.recording = true;
      if (els.hubMicBtn) {
        els.hubMicBtn.classList.add("is-recording");
        els.hubMicBtn.setAttribute("aria-pressed", "true");
        els.hubMicBtn.textContent = "⏹";
      }
      setVoiceWaveform("listening", "Listening · Speak in any language");
      els.tutorScopeLabel.textContent = "Listening... click ⏹ to transcribe";

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) state.audioChunks.push(ev.data);
      };

      recorder.onstop = async () => {
        state.recording = false;
        state.mediaRecorder = null;
        stream.getTracks().forEach((t) => t.stop());
        if (els.hubMicBtn) {
          els.hubMicBtn.classList.remove("is-recording");
          els.hubMicBtn.setAttribute("aria-pressed", "false");
          els.hubMicBtn.textContent = "🎙";
        }
        setVoiceWaveform("");

        const blob = new Blob(state.audioChunks, { type: recorder.mimeType || "audio/webm" });
        state.audioChunks = [];
        if (blob.size < 200) {
          els.tutorScopeLabel.textContent = "No speech captured — try speaking closer to mic";
          return;
        }

        els.tutorScopeLabel.textContent = "Transcribing with Whisper...";
        try {
          const fd = new FormData();
          fd.append("file", blob, "voice.webm");
          if (state.settings.language && state.settings.language !== "Auto") {
            fd.append("language", state.settings.language);
          }
          const res = await authFetch(`${getApiBase()}/voice/transcribe`, {
            method: "POST",
            body: fd,
          });
          const data = await res.json().catch(() => ({}));
          if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
          const transcript = String(data.text || "").trim();
          refreshTutorScopeLabel();
          if (transcript.length >= 2) {
            els.hubQueryInput.value = transcript;
            els.hubCharCount.textContent = `${transcript.length} / 500`;
            sendChatQuery(transcript);
          }
        } catch (err) {
          els.tutorScopeLabel.textContent = `Voice failed: ${err.message}`;
        }
      };

      recorder.start();
    } catch (err) {
      state.recording = false;
      els.tutorScopeLabel.textContent = `Mic access denied: ${err.message}`;
    }
  }

  if (els.hubMicBtn) {
    els.hubMicBtn.addEventListener("click", toggleVoiceRecording);
  }

  document.querySelectorAll(".tutor-action-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      const node = getActiveNode();
      const sub = getActiveSubtopic();
      const topic = sub
        ? `${node ? `${node.title}: ` : ""}${sub.title}`
        : (node ? node.title : (state.roadmap ? state.roadmap.title : "this course"));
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
    const role = isAdminRoute ? "admin" : "student";
    await performLogin(
      els.loginUserId.value,
      els.loginUserName.value,
      role,
      els.loginAdminKey.value
    );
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
    const rawCourse = (state.selectedCourseTitle || els.courseSearchInput.value || "").trim();
    const matched = findAvailableCourse(rawCourse);
    if (!matched) {
      els.onboardingStatus.textContent = "Please choose one of the available courses listed above.";
      els.onboardingStatus.className = "kb-status err";
      if (els.onboardingSubmitBtn) els.onboardingSubmitBtn.disabled = true;
      return;
    }
    const course = matched.title;
    els.onboardingSubmitBtn.disabled = true;
    els.onboardingStatus.textContent = "Preparing diagnostic questions for your level...";
    els.onboardingStatus.className = "kb-status";

    try {
      const res = await authFetch(`${getApiBase()}/assessment/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: state.settings.userId || "student_001",
          name: state.settings.userName || null,
          course_title: course,
          skill_level: state.selectedSkillLevel,
          learning_goal: els.learningGoalInput.value.trim(),
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      els.onboardingStatus.textContent = "";
      renderDiagnosticQuiz(data);
    } catch (err) {
      els.onboardingStatus.textContent = `Could not generate assessment: ${err.message}`;
      els.onboardingStatus.className = "kb-status err";
    } finally {
      els.onboardingSubmitBtn.disabled = false;
    }
  });

  els.assessmentBackBtn.addEventListener("click", () => {
    els.assessmentStep.hidden = true;
    els.courseQuestionStep.hidden = false;
    syncModalStepper("course");
  });

  if (els.toggleVideoBtn) {
    els.toggleVideoBtn.addEventListener("click", () => {
      state.videoMinimized = !state.videoMinimized;
      els.videoStage.classList.toggle("is-minimized", state.videoMinimized);
      els.toggleVideoBtn.textContent = state.videoMinimized ? "Show Video" : "Minimize";
      els.toggleVideoBtn.setAttribute("aria-expanded", String(!state.videoMinimized));
    });
  }

  els.assessmentForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const pending = state.pendingAssessment;
    const questions = (pending && pending.questions) || [];
    if (!pending || !questions.length) return;

    const missing = questions.filter((q) => state.assessmentAnswers[q.id] === undefined);
    if (missing.length > 0) {
      els.assessmentStatus.textContent = `Please answer all ${questions.length} questions (${missing.length} remaining).`;
      els.assessmentStatus.className = "kb-status err";
      return;
    }

    els.assessmentSubmitBtn.disabled = true;
    els.assessmentStatus.textContent = "Scoring assessment & building your personalized roadmap...";
    els.assessmentStatus.className = "kb-status";

    try {
      const res = await authFetch(`${getApiBase()}/assessment/submit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: state.settings.userId || "student_001",
          name: state.settings.userName || null,
          assessment_id: pending.assessment_id,
          course_title: pending.course_title,
          skill_level: pending.skill_level || state.selectedSkillLevel,
          learning_goal: els.learningGoalInput.value.trim(),
          answers: state.assessmentAnswers,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);

      state.roadmap = data.roadmap;
      state.activeSubtopicId = null;
      state.expandedNodes = {};
      const nodes = (state.roadmap && state.roadmap.nodes) || [];
      const preferred =
        nodes.find((n) => n.assessment_badge === "needs_review") ||
        nodes[0] ||
        null;
      state.activeNodeId = preferred ? preferred.id : null;
      els.assessmentStep.hidden = true;
      enterLearningHubUi();
      renderRoadmap();
      if (state.activeNodeId) {
        await selectRoadmapNode(state.activeNodeId);
      }
      els.assessmentStatus.textContent = "";
    } catch (err) {
      els.assessmentStatus.textContent = `Could not submit assessment: ${err.message}`;
      els.assessmentStatus.className = "kb-status err";
    } finally {
      els.assessmentSubmitBtn.disabled = false;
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
      const res = await authFetch(`${getApiBase()}/upload-file`, {
        method: "POST",
        headers: getAdminHeaders(),
        body: formData,
      });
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
    setKbStatus("Extracting & indexing S3 files into Pinecone Cloud...");
    try {
      const courseName = els.uploadCourseName.value.trim();
      const qs = courseName ? `?course_name=${encodeURIComponent(courseName)}` : "";
      const res = await authFetch(`${getApiBase()}/extract-file${qs}`, {
        method: "POST",
        headers: getAdminHeaders(),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      await loadSuggestions();
      await loadAdminCourses();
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
      const res = await authFetch(`${getApiBase()}/roadmap/generate`, {
        method: "POST",
        headers: getAdminHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ course_title: courseName, use_vector_toc: true, fetch_youtube: true }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      if (data.roadmap && data.roadmap.roadmap_id) {
        await loadRoadmapById(data.roadmap.roadmap_id);
        await loadSuggestions();
        await loadAdminCourses();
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
      const res = await authFetch(`${getApiBase()}/roadmap/generate-all`, {
        method: "POST",
        headers: getAdminHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ only_missing: true, fetch_youtube: true, status: "published" }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      await loadSuggestions();
      await loadAdminCourses();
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
      const res = await authFetch(`${getApiBase()}/delete-collection`, {
        method: "DELETE",
        headers: getAdminHeaders(),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      await loadSuggestions();
      await loadAdminCourses();
      setKbStatus(data.message || "Collection deleted.", "ok");
    } catch (err) {
      setKbStatus(`Delete failed: ${err.message}`, "err");
    } finally {
      els.deleteCollectionBtn.disabled = false;
    }
  });

  // =========================================================================
  // ADMIN: MANAGE COURSES & ROADMAPS
  // =========================================================================
  function extractApiError(data, status) {
    if (!data || !data.detail) return `HTTP ${status}`;
    if (Array.isArray(data.detail)) {
      return data.detail
        .map((err) => err.msg || err.message || JSON.stringify(err))
        .join("; ");
    }
    if (typeof data.detail === "string") return data.detail;
    return JSON.stringify(data.detail);
  }

  function setAdminManageStatus(text, kind = "") {
    if (!els.adminManageStatus) return;
    els.adminManageStatus.textContent = text;
    els.adminManageStatus.className = `kb-status ${kind}`.trim();
  }

  function closeAdminRoadmapEditor() {
    state.adminEditingRoadmapId = "";
    if (els.adminRoadmapEditor) {
      els.adminRoadmapEditor.hidden = true;
    }
    if (els.editRmNodesBox) {
      els.editRmNodesBox.innerHTML = "";
    }
  }

  async function loadAdminCourses() {
    if (!isAdminRoute || !state.isAdmin || !els.adminCourseList) return;
    try {
      const res = await authFetch(`${getApiBase()}/admin/courses`, {
        headers: getAdminHeaders(),
      });
      if (!res.ok) return;
      const data = await res.json();
      state.adminCourses = data.courses || [];
      renderAdminCourses();
    } catch {
      // Ignore transient network errors when drawer is closed
    }
  }

  function renderAdminCourses() {
    if (!els.adminCourseList) return;
    const filter = ((els.adminCoursesSearch && els.adminCoursesSearch.value) || "").trim().toLowerCase();
    const rows = (state.adminCourses || []).filter((item) => {
      if (!filter) return true;
      return `${item.course_name || ""} ${item.course_slug || ""} ${item.roadmap_id || ""}`
        .toLowerCase()
        .includes(filter);
    });

    if (!rows.length) {
      els.adminCourseList.innerHTML = `<div class="admin-course-empty">${
        filter ? "No matching courses found." : "No courses or roadmaps available yet."
      }</div>`;
      return;
    }

    els.adminCourseList.innerHTML = "";
    rows.forEach((item) => {
      const card = document.createElement("div");
      card.className = "admin-course-card";
      card.dataset.courseSlug = item.course_slug || "";
      if (item.roadmap_id) card.dataset.roadmapId = item.roadmap_id;

      const cardKey = item.roadmap_id || item.course_slug;
      const statusKey = item.status || (item.has_roadmap ? "published" : "kb_only");
      const statusLabel = statusKey === "published" ? "Published" : statusKey === "draft" ? "Draft" : "KB Only";
      const metaBits = [
        item.level || "Beginner",
        item.has_roadmap ? `${item.node_count || 0} nodes` : "No roadmap yet",
      ];
      if ((item.documents || []).length) {
        metaBits.push(`${item.documents.length} file${item.documents.length === 1 ? "" : "s"}`);
      }

      const nextStatus = statusKey === "published" ? "draft" : "published";
      const toggleLabel = statusKey === "published" ? "Set Draft" : "Publish";

      card.innerHTML = `
        <div class="admin-course-card-top">
          <div>
            <h4 class="admin-course-name">${escapeHtml(item.course_name || item.course_slug)}</h4>
            <div class="admin-course-meta">${escapeHtml(metaBits.join(" · "))}</div>
          </div>
          <span class="admin-status-badge is-${escapeHtml(statusKey)}">${escapeHtml(statusLabel)}</span>
        </div>
        <div class="admin-course-actions"></div>
      `;

      const actionsEl = card.querySelector(".admin-course-actions");

      const addBtn = (label, cls, onClick, actionName) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = `btn ${cls}`;
        b.textContent = label;
        b.dataset.adminAction = actionName;
        b.addEventListener("click", onClick);
        actionsEl.appendChild(b);
        return b;
      };

      if (item.has_roadmap && item.roadmap_id) {
        addBtn("Open", "btn-secondary", async () => {
          await loadRoadmapById(item.roadmap_id);
          enterLearningHubUi();
          setAdminManageStatus(`Opened ${item.course_name}.`, "ok");
        }, "open");

        addBtn(toggleLabel, "btn-secondary", async () => {
          setAdminManageStatus(`Updating visibility for ${item.course_name}...`);
          try {
            const res = await authFetch(`${getApiBase()}/roadmap/${encodeURIComponent(item.roadmap_id)}/status`, {
              method: "PATCH",
              headers: getAdminHeaders({ "Content-Type": "application/json" }),
              body: JSON.stringify({ status: nextStatus }),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(extractApiError(data, res.status));
            setAdminManageStatus(`${item.course_name} is now ${nextStatus}.`, "ok");
            await Promise.all([loadSuggestions(), loadAdminCourses()]);
          } catch (err) {
            setAdminManageStatus(`Status update failed: ${err.message}`, "err");
          }
        }, "toggle-status");

        addBtn("Edit Roadmap", "btn-secondary", () => openAdminRoadmapEditor(item.roadmap_id), "edit");

        addBtn("Regenerate", "btn-secondary", async () => {
          setAdminManageStatus(`Regenerating roadmap for ${item.course_name}...`);
          try {
            const res = await authFetch(`${getApiBase()}/roadmap/generate`, {
              method: "POST",
              headers: getAdminHeaders({ "Content-Type": "application/json" }),
              body: JSON.stringify({
                course_title: item.course_name,
                roadmap_id: item.roadmap_id,
                use_vector_toc: true,
                fetch_youtube: true,
                status: statusKey === "draft" ? "draft" : "published",
              }),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(extractApiError(data, res.status));
            if (state.roadmap && state.roadmap.roadmap_id === item.roadmap_id) {
              await loadRoadmapById(item.roadmap_id);
            }
            setAdminManageStatus(`Regenerated ${item.course_name}.`, "ok");
            await Promise.all([loadSuggestions(), loadAdminCourses()]);
          } catch (err) {
            setAdminManageStatus(`Regenerate failed: ${err.message}`, "err");
          }
        }, "regenerate");

        addBtn("Delete Roadmap", "btn-ghost", () => {
          state.adminConfirmCourseSlug = "";
          state.adminConfirmRoadmapId = state.adminConfirmRoadmapId === item.roadmap_id ? "" : item.roadmap_id;
          renderAdminCourses();
        }, "ask-delete-roadmap");
      } else {
        addBtn("Generate Roadmap", "btn-secondary", async () => {
          setAdminManageStatus(`Generating roadmap for ${item.course_name}...`);
          try {
            const res = await authFetch(`${getApiBase()}/roadmap/generate`, {
              method: "POST",
              headers: getAdminHeaders({ "Content-Type": "application/json" }),
              body: JSON.stringify({
                course_title: item.course_name,
                use_vector_toc: true,
                fetch_youtube: true,
                status: "published",
              }),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(extractApiError(data, res.status));
            setAdminManageStatus(`Generated roadmap for ${item.course_name}.`, "ok");
            await Promise.all([loadSuggestions(), loadAdminCourses()]);
          } catch (err) {
            setAdminManageStatus(`Generate failed: ${err.message}`, "err");
          }
        }, "generate-missing");
      }

      addBtn("Remove Course", "btn-danger", () => {
        state.adminConfirmRoadmapId = "";
        state.adminConfirmCourseSlug = state.adminConfirmCourseSlug === cardKey ? "" : cardKey;
        renderAdminCourses();
      }, "ask-remove-course");

      if (item.has_roadmap && state.adminConfirmRoadmapId === item.roadmap_id) {
        const box = document.createElement("div");
        box.className = "admin-delete-confirm";
        box.innerHTML = `
          <div>Delete the roadmap for <strong>${escapeHtml(item.course_name)}</strong>? (KB documents remain intact.)</div>
          <div class="admin-delete-confirm-btns">
            <button type="button" class="btn btn-danger btn-xs" data-confirm-rm="yes">Confirm Delete Roadmap</button>
            <button type="button" class="btn btn-ghost btn-xs" data-confirm-rm="no">Cancel</button>
          </div>
        `;
        box.querySelector('[data-confirm-rm="no"]').addEventListener("click", () => {
          state.adminConfirmRoadmapId = "";
          renderAdminCourses();
        });
        box.querySelector('[data-confirm-rm="yes"]').addEventListener("click", async () => {
          state.adminConfirmRoadmapId = "";
          setAdminManageStatus(`Deleting roadmap ${item.course_name}...`);
          try {
            const res = await authFetch(`${getApiBase()}/roadmap/${encodeURIComponent(item.roadmap_id)}`, {
              method: "DELETE",
              headers: getAdminHeaders(),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(extractApiError(data, res.status));
            if (state.adminEditingRoadmapId === item.roadmap_id) {
              closeAdminRoadmapEditor();
            }
            if (state.roadmap && state.roadmap.roadmap_id === item.roadmap_id) {
              state.roadmap = null;
              renderRoadmap();
            }
            setAdminManageStatus(`Deleted roadmap for ${item.course_name}.`, "ok");
            await Promise.all([loadSuggestions(), loadAdminCourses()]);
          } catch (err) {
            setAdminManageStatus(`Delete roadmap failed: ${err.message}`, "err");
          }
        });
        card.appendChild(box);
      }

      if (state.adminConfirmCourseSlug === cardKey) {
        const box = document.createElement("div");
        box.className = "admin-delete-confirm";
        box.innerHTML = `
          <div>Permanently remove <strong>${escapeHtml(item.course_name)}</strong> from course catalog and roadmaps?</div>
          <label><input type="checkbox" class="confirm-del-vectors" checked /> Also delete Pinecone vectors for this course</label>
          <label><input type="checkbox" class="confirm-del-s3" /> Also delete uploaded S3 source files</label>
          <div class="admin-delete-confirm-btns">
            <button type="button" class="btn btn-danger btn-xs" data-confirm-course="yes">Confirm Remove Course</button>
            <button type="button" class="btn btn-ghost btn-xs" data-confirm-course="no">Cancel</button>
          </div>
        `;
        box.querySelector('[data-confirm-course="no"]').addEventListener("click", () => {
          state.adminConfirmCourseSlug = "";
          renderAdminCourses();
        });
        box.querySelector('[data-confirm-course="yes"]').addEventListener("click", async () => {
          const delVec = box.querySelector(".confirm-del-vectors").checked;
          const delS3 = box.querySelector(".confirm-del-s3").checked;
          state.adminConfirmCourseSlug = "";
          setAdminManageStatus(`Removing ${item.course_name}...`);
          try {
            const url = `${getApiBase()}/admin/courses/${encodeURIComponent(item.course_slug)}?delete_vectors=${delVec}&delete_s3=${delS3}`;
            const res = await authFetch(url, {
              method: "DELETE",
              headers: getAdminHeaders(),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) throw new Error(extractApiError(data, res.status));
            if (state.adminEditingRoadmapId === item.roadmap_id) {
              closeAdminRoadmapEditor();
            }
            if (state.roadmap && (state.roadmap.roadmap_id === item.roadmap_id || state.roadmap.course_slug === item.course_slug)) {
              state.roadmap = null;
              renderRoadmap();
            }
            setAdminManageStatus(`Removed ${item.course_name} (roadmaps: ${(data.removed_roadmaps || []).length}).`, "ok");
            await Promise.all([loadSuggestions(), loadAdminCourses()]);
          } catch (err) {
            setAdminManageStatus(`Remove course failed: ${err.message}`, "err");
          }
        });
        card.appendChild(box);
      }

      els.adminCourseList.appendChild(card);
    });
  }

  async function openAdminRoadmapEditor(roadmapId) {
    if (!roadmapId || !els.adminRoadmapEditor) return;
    setAdminManageStatus("Loading roadmap nodes...");
    try {
      const res = await authFetch(`${getApiBase()}/roadmap/${encodeURIComponent(roadmapId)}`, {
        headers: getAdminHeaders(),
      });
      const rm = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(rm.detail || `HTTP ${res.status}`);

      state.adminEditingRoadmapId = roadmapId;
      els.editRmHeading.textContent = `Edit: ${rm.title || roadmapId}`;
      els.editRmTitle.value = rm.title || "";
      els.editRmLevel.value = (rm.course_details && rm.course_details.level) || "Beginner";
      els.editRmStatus.value = rm.status === "draft" ? "draft" : "published";
      els.editRmNodesBox.innerHTML = "";

      (rm.nodes || []).forEach((node, idx) => {
        const firstVideo = (node.youtube_videos || [])[0] || {};
        const row = document.createElement("div");
        row.className = "admin-node-row";
        row.dataset.nodeId = node.id || "";
        row.innerHTML = `
          <div class="admin-node-row-label">Module ${idx + 1} (${escapeHtml(node.id || "")})</div>
          <div class="admin-node-row-grid">
            <input type="text" class="kb-input edit-node-title" placeholder="Module title" required value="${escapeHtml(node.title || "")}" />
            <input type="text" class="kb-input edit-node-cat" placeholder="Category" value="${escapeHtml(node.category || "")}" />
          </div>
          <input type="text" class="kb-input edit-node-yt" placeholder="YouTube URL (optional)" value="${escapeHtml(firstVideo.url || "")}" />
          <input type="text" class="kb-input edit-node-desc" placeholder="Short description" value="${escapeHtml(node.description || "")}" />
        `;
        els.editRmNodesBox.appendChild(row);
      });

      els.adminRoadmapEditor.hidden = false;
      els.adminRoadmapEditor.scrollIntoView({ behavior: "smooth", block: "nearest" });
      setAdminManageStatus("", "");
    } catch (err) {
      setAdminManageStatus(`Failed to open editor: ${err.message}`, "err");
    }
  }

  if (els.refreshAdminCoursesBtn) {
    els.refreshAdminCoursesBtn.addEventListener("click", () => loadAdminCourses());
  }
  if (els.adminCoursesSearch) {
    els.adminCoursesSearch.addEventListener("input", () => renderAdminCourses());
  }
  if (els.cancelAdminRoadmapBtn) {
    els.cancelAdminRoadmapBtn.addEventListener("click", () => closeAdminRoadmapEditor());
  }
  if (els.adminRoadmapEditor) {
    els.adminRoadmapEditor.addEventListener("submit", async (e) => {
      e.preventDefault();
      const roadmapId = state.adminEditingRoadmapId;
      if (!roadmapId) return;
      const cleanTitle = els.editRmTitle.value.trim();
      if (cleanTitle.length < 2) {
        setAdminManageStatus("Course title must be at least 2 characters.", "err");
        els.editRmTitle.focus();
        return;
      }
      const nodes = [];
      let invalidNodeTitle = false;
      els.editRmNodesBox.querySelectorAll(".admin-node-row").forEach((row) => {
        const nodeTitle = row.querySelector(".edit-node-title").value.trim();
        if (!nodeTitle) {
          invalidNodeTitle = true;
          return;
        }
        let ytUrl = row.querySelector(".edit-node-yt").value.trim();
        if (ytUrl && !/^https?:\/\//i.test(ytUrl)) {
          ytUrl = `https://${ytUrl}`;
        }
        nodes.push({
          id: row.dataset.nodeId,
          title: nodeTitle,
          category: row.querySelector(".edit-node-cat").value.trim(),
          youtube_url: ytUrl,
          description: row.querySelector(".edit-node-desc").value.trim(),
        });
      });
      if (invalidNodeTitle) {
        setAdminManageStatus("Each module node must have a title.", "err");
        return;
      }

      els.saveAdminRoadmapBtn.disabled = true;
      setAdminManageStatus("Saving roadmap edits...");
      try {
        const res = await authFetch(`${getApiBase()}/admin/roadmaps/${encodeURIComponent(roadmapId)}`, {
          method: "PATCH",
          headers: getAdminHeaders({ "Content-Type": "application/json" }),
          body: JSON.stringify({
            title: cleanTitle,
            level: els.editRmLevel.value.trim(),
            status: els.editRmStatus.value,
            nodes,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(extractApiError(data, res.status));
        if (state.roadmap && state.roadmap.roadmap_id === roadmapId) {
          await loadRoadmapById(roadmapId);
        }
        await loadSuggestions();
        await loadAdminCourses();
        closeAdminRoadmapEditor();
        setAdminManageStatus("Roadmap changes saved.", "ok");
      } catch (err) {
        setAdminManageStatus(`Save failed: ${err.message}`, "err");
      } finally {
        els.saveAdminRoadmapBtn.disabled = false;
      }
    });
  }

  // Settings binding
  els.apiBaseInput.value = state.settings.apiBase;
  els.userIdInput.value = state.settings.userId;
  els.lmsNameInput.value = state.settings.lmsName;
  els.languageInput.value = state.settings.language;

  const syncSettings = () => {
    state.settings = {
      ...state.settings,
      apiBase: els.apiBaseInput.value.trim() || defaultBaseUrl,
      lmsName: els.lmsNameInput.value.trim(),
      language: els.languageInput.value.trim() || "English",
    };
    saveSettings();
    syncVoiceLanguageUi();
    checkHealth();
  };

  [els.apiBaseInput, els.lmsNameInput, els.languageInput].forEach((input) => {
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
  applyTheme(savedTheme === "dark" ? "dark" : "light");
  syncVoiceLanguageUi();
  syncAdminUi();

  loadUserSessions(state.settings.userId);
  setNotesTab("summary");
  setMobilePane("lesson");
  checkHealth();
  bootstrapAuth();
})();
