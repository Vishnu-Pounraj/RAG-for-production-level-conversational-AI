# Interactive Learning Roadmap, Onboarding & Course Video Hub — Implementation Plan & Workflow

This document outlines the architecture, user workflow, data models, and phased implementation plan to add a **personalized onboarding flow, YouTube & course detail hub (main page), persistent learning path roadmap (right panel), progress tracker, and node-scoped RAG AI Tutor** to the **LMS RAG Assistant** project.

---

## 1. Core Idea: "Onboarding + Course Video Hub + Right-Side Roadmap + Grounded LMS RAG"

While `roadmap.sh` provides a static skill tree with a temporary slide-over drawer, this design tailors the experience to an **LMS learning workspace**:

1. **Login & Onboarding Questions:** When a user logs in (or has no active learning path), an onboarding step asks *"What do you want to learn?"* with clickable **course name suggestions** (plus optional skill level / learning goal). Their selection is saved to MongoDB so returning users resume directly where they left off.
2. **Main Page = Course Details & YouTube Video Hub:** The primary left/center area displays the selected course's overview, prerequisites, embedded YouTube video player, curated YouTube video links, S3 course materials (`source_url`, `chapter`, `page_or_slide`), and a collapsible/tabbed **RAG AI Tutor**.
3. **Right Side = Persistent Learning Path Roadmap:** The right panel continuously shows the interactive node-and-edge roadmap (and optional checklist view) for the user's selected course. Clicking any node on the right updates the main page's videos, links, course details, and AI Tutor scope.
4. **Assessment-Aware Status Badges:** Nodes automatically highlight `weakTopics` from `gateway_rag.assessments` (`get_latest_student_assessment` in `app/views.py`) as **"Needs Review"** and `strongTopics` as **"Mastered"**, alongside manual progress states (`Pending`, `In Progress`, `Completed`, `Skipped`).

---

## 2. End-to-End Workflow

### A. System & User Workflow

```mermaid
flowchart TD
    A["Admin uploads PDF, DOCX, PPTX to S3 (/upload-file)"] --> B["Extract TOC hierarchy & index into ChromaDB (/extract-file)"]
    B --> C["Generate Roadmap JSON + Course Details + YouTube Links (/roadmap/generate)"]
    C --> D["Store Roadmap in MongoDB (gateway_rag.roadmaps)"]

    E["Student opens /ui & logs in (/auth/login)"] --> F{"Saved course in user_profiles?"}
    F -- "No" --> G["Show Onboarding Questions: 'What do you want to learn?' + Course Suggestions"]
    G --> H["Student selects course & skill level -> Save to MongoDB (POST /onboarding)"]
    F -- "Yes" --> I["Load Split-Screen Workspace"]
    H --> I

    I --> J["Main Page (Left/Center): Course Details, Embedded YouTube Player, Video Links, S3 Files & AI Tutor"]
    I --> K["Right Panel: Persistent Interactive Roadmap + Progress Bar + Weak/Strong Badges"]

    K --> L["Student clicks a Topic Node on the Right"]
    L --> M["Fetch Node Details (GET /roadmap/{roadmap_id}/node/{node_id})"]
    M --> J
    K --> N["Student marks node Pending / In Progress / Completed / Skipped (PATCH /roadmap/progress)"]
    J --> O["Student asks AI Tutor or clicks 'Quiz Me' -> /chat/stream with metadata filter"]
```

### B. Login, Node Click & AI Tutor Sequence

```mermaid
sequenceDiagram
    participant U as Student (Browser /ui)
    participant API as FastAPI (main.py)
    participant DB as MongoDB (gateway_rag)
    participant RAG as HybridRetrieval + Groq

    U->>API: POST /auth/login (user_id)
    API->>DB: Lookup gateway_rag.user_profiles
    alt No saved learning path
        API-->>U: require_onboarding=true + GET /courses/suggestions
        U->>API: POST /onboarding (user_id, selected_course, skill_level)
        API->>DB: Upsert user_profiles with active_roadmap_id
    end
    API->>DB: Fetch roadmap graph + roadmap_progress + latest assessments
    DB-->>API: Course details, nodes, edges, progress, weak/strong topics
    API-->>U: Render Main Course/Video Hub + Right-Side Roadmap

    U->>U: Click node on Right-Side Roadmap (e.g., "dplyr & Data Wrangling")
    U->>API: GET /roadmap/{roadmap_id}/node/{node_id}
    API->>RAG: Filtered HybridRetrieval (chapter/heading) for grounded summary & S3 links
    RAG-->>API: Summary + S3 sources + stored YouTube videos & links
    API-->>U: Update Main Page player, video links, and course details

    U->>API: POST /chat/stream (query, user_id, roadmap_id, node_id, tutor_mode)
    API->>RAG: Guardrails + Filtered Hybrid Search + Tutor Prompt
    RAG-->>U: Stream SSE tokens into Main Page AI Tutor tab
```

---

## 3. Feature Breakdown & Design

### 3.1 Login & Onboarding Questions (`frontend/` + `main.py`)
- **Login Entry:** Replace the hidden manual `User ID` setting with a lightweight login modal/screen (`user_id` / student name or email).
- **Onboarding Questions:** On first login (or when clicking **"Switch Course"**):
  - **Question 1:** *"What do you want to learn?"* — searchable input paired with clickable **course suggestion chips** (e.g., `R Programming`, `Python for Data Science`, `FastAPI Backend`, or any course generated from uploaded S3 documents via `GET /courses/suggestions`).
  - **Question 2 (Optional):** *"What is your current experience level?"* (`Beginner`, `Intermediate`, `Advanced`) and *"What is your goal?"* (`Exam Prep`, `Project Building`, `Career Switch`).
- **Persistence:** `POST /onboarding` stores the user's answers and `active_roadmap_id` in `gateway_rag.user_profiles` so subsequent logins restore their exact course and progress automatically.

### 3.2 Split-Screen Layout (`frontend/index.html`, `frontend/styles.css`, `frontend/app.js`)
Keep your existing **zero-build Vanilla HTML/CSS/JS** architecture with a responsive two-column workspace:

- **Main Page (Left / Center — ~65–70% width):**
  1. **Course / Topic Details Card:** Course title, description, skill level, estimated duration, overall completion `%`, and any `assessments` alert (e.g., *"Flagged in Assessment: Weak Topic — Needs Review"*).
  2. **YouTube Video Player & Playlist Links:**
     - Embedded responsive YouTube player (`https://www.youtube-nocookie.com/embed/<video_id>`) for the active course intro or clicked roadmap node.
     - Scrollable list/grid of **YouTube video cards** (thumbnail, title, channel, duration, external YouTube link) and **curated external links** (official docs, datasets, practice exercises).
  3. **Course Study Materials & RAG AI Tutor:**
     - Grounded summary extracted from matching ChromaDB chunks + clickable S3 presigned URLs (`source_url`).
     - Tabbed or collapsible **AI Tutor** panel with quick buttons (**"Explain Simply"**, **"Show Example"**, **"Quiz Me (3 MCQs)"**) streaming from `/chat/stream`.

- **Right Side Panel (Persistent Roadmap — ~30–35% width):**
  - Displays the selected course's **Interactive Learning Path Roadmap** in an SVG node-and-edge tree (with pan/zoom or compact vertical flow) and a **Checklist toggle**.
  - Top bar inside the right panel shows the course progress bar (`Completed / Total`) and a **"Weak Topics Only"** filter pill.
  - Clicking any node highlights it as active and updates the **Main Page** immediately; clicking its status badge cycles or sets `Pending`, `In Progress`, `Completed`, or `Skipped`.

### 3.3 Dual Roadmap & YouTube Content Generation
1. **Auto-Generated from Uploaded Course Files (`app/scripts/pdf_scrape.py`):**
   - `PDFExtractor` already extracts `document_title`, `chapter`, `section`, `subsection`, `heading`, and `page_or_slide` into ChromaDB metadata.
   - A new roadmap service groups these metadata records into parent modules, child nodes, and prerequisite edges using Groq.
2. **Curated Course Templates (JSON Seed):**
   - Support pre-built roadmap JSONs (e.g., R Programming, FastAPI) for onboarding suggestions even before custom PDFs are uploaded.
3. **Sourcing YouTube Videos & Links:**
   - **Option A — Stored / Curated in Roadmap JSON (Zero External API Dependency):** Include `course_details` and `youtube_videos` arrays directly in seeded/generated roadmap documents in MongoDB.
   - **Option B — Cached YouTube Data API v3 Enrichment:** During `POST /roadmap/generate` (one-time admin/creation step), query YouTube Data API (`YOUTUBE_API_KEY`) for `<course_title> <node_title> tutorial` and cache `video_id`, `title`, `channel`, and `url` in `gateway_rag.roadmaps` so student page loads never hit external API quotas.

### 3.4 Node-Scoped AI Tutor (`app/views.py` & `prompts.yaml`)
- `HybridRetrieval.hybrid_search(query, filters=...)` in `app/retriever.py` already supports metadata `filters` (`$eq`, `$in`).
- When querying from the Main Page AI Tutor while a node is selected, pass `node_id`, `filters` (matching `chapter` / `heading`), and `tutor_mode` (`qa` | `explain` | `quiz`) so retrieval prioritizes chunks for that node and falls back to unfiltered search if empty.
- **Note on existing streaming gap:** Currently `main.py` `/chat/stream` calls `stream_rag_response(...)` without passing `user_id` (unlike `/chat`). Forwarding `user_id` into `stream_rag_response` → `_prepare_rag_prompt` enables assessment-aware (`weakTopics` / `strongTopics`) streaming responses.

---

## 4. Proposed Data Schemas & API Endpoints

### 4.1 User Onboarding & Profile (`gateway_rag.user_profiles` in MongoDB)
```json
{
  "user_id": "student_001",
  "name": "Vishnu",
  "selected_course": "R Programming",
  "active_roadmap_id": "course_r_programming_v1",
  "skill_level": "beginner",
  "learning_goal": "Data analysis and visualization",
  "enrolled_roadmaps": ["course_r_programming_v1"],
  "created_at": "2026-12-14T17:00:00Z",
  "updated_at": "2026-12-14T17:05:00Z"
}
```

### 4.2 Roadmap Document (`gateway_rag.roadmaps` in MongoDB)
```json
{
  "roadmap_id": "course_r_programming_v1",
  "course_id": 101,
  "title": "R Programming & Data Analysis",
  "course_details": {
    "overview": "Step-by-step path from R syntax and Tidyverse to ggplot2 and statistical modeling.",
    "level": "Beginner to Intermediate",
    "estimated_hours": 24,
    "tags": ["R", "Statistics", "Tidyverse", "Data Science"]
  },
  "source_type": "curated_or_extracted",
  "nodes": [
    {
      "id": "node_1",
      "title": "Data Types & Data Frames",
      "category": "Fundamentals",
      "level": 1,
      "description": "Vectors, lists, matrices, and data frames in R.",
      "metadata_filter": { "chapter": "Chapter 2: R Data Structures" },
      "youtube_videos": [
        {
          "title": "R Programming Full Course for Beginners",
          "video_id": "_V8eKsto3Ug",
          "url": "https://www.youtube.com/watch?v=_V8eKsto3Ug",
          "channel": "freeCodeCamp.org",
          "duration": "2:10:00"
        }
      ],
      "external_links": [
        { "title": "R for Data Science (Online Book)", "url": "https://r4ds.hadley.nz/", "type": "docs" }
      ],
      "resources": [
        { "title": "Lecture 2 Slides", "source_url": "https://s3-presigned-url..." }
      ]
    }
  ],
  "edges": [
    { "from": "node_1", "to": "node_2", "type": "prerequisite" }
  ],
  "created_at": "2026-12-14T17:00:00Z"
}
```

### 4.3 Student Progress Document (`gateway_rag.roadmap_progress` in MongoDB)
```json
{
  "user_id": "student_001",
  "roadmap_id": "course_r_programming_v1",
  "node_states": {
    "node_1": { "status": "completed", "updated_at": "2026-12-14T17:10:00Z" },
    "node_2": { "status": "in_progress", "updated_at": "2026-12-14T17:12:00Z" }
  }
}
```

### 4.4 New / Extended FastAPI Endpoints (`main.py`)
| Method & Path | Purpose |
| :--- | :--- |
| `POST /auth/login` | Identifies `user_id`, loads `user_profiles`, and signals whether onboarding questions are needed. |
| `GET /courses/suggestions` | Returns matching course suggestions (from `gateway_rag.roadmaps` + preset catalog) for the onboarding question *"What do you want to learn?"*. |
| `POST /onboarding` | Saves the user's selected course, skill level, and goal to `user_profiles`, returning the mapped `roadmap_id`. |
| `POST /roadmap/generate` | Builds a roadmap graph from ChromaDB TOC metadata (and optionally caches YouTube video links) into `gateway_rag.roadmaps`. |
| `GET /roadmap/{roadmap_id}` | Returns `course_details`, nodes, edges, `roadmap_progress`, and merged `assessments` (`weakTopics`/`strongTopics`). |
| `GET /roadmap/{roadmap_id}/node/{node_id}` | Returns the active node's YouTube videos, external links, grounded ChromaDB summary, and S3 source links for the main page. |
| `PATCH /roadmap/{roadmap_id}/progress` | Updates a node's status (`pending`, `in_progress`, `completed`, `skipped`) for `user_id` in MongoDB. |
| `POST /chat/stream` *(extended)* | Forward `user_id`, optional `roadmap_id`, `node_id`, `filters`, and `tutor_mode` (`qa` \| `explain` \| `quiz`). |

---

## 5. Phased Implementation Plan

### Phase 1: Backend Models, Constants & User Profile Storage (`app/constant.py`, `app/models.py`, `main.py`)
- Add MongoDB collection constants (`USER_PROFILES_COLLECTION = "user_profiles"`, `ROADMAPS_COLLECTION = "roadmaps"`, `ROADMAP_PROGRESS_COLLECTION = "roadmap_progress"`) in `app/constant.py`.
- Add Pydantic models (`LoginRequest`, `OnboardingRequest`, `CourseSuggestion`, `YouTubeVideo`, `CourseDetails`, `RoadmapNode`, `RoadmapEdge`, `NodeProgressUpdate`, and optional `node_id` / `tutor_mode` / `filters` on `ChatRequest`) in `app/models.py`.
- Pass `user_id` through `/chat/stream` → `stream_rag_response` → `_prepare_rag_prompt` in `main.py` and `app/views.py`.

### Phase 2: Onboarding & Roadmap Generator Service (`app/roadmap_service.py`)
- Implement course suggestion lookup and `user_profiles` persistence in MongoDB.
- Build roadmap generation from ChromaDB metadata (`collection.get(include=["metadatas"])`) via Groq + strict JSON schema, plus optional YouTube Data API v3 caching or curated JSON seed support (e.g., R Programming).
- Implement fuzzy/substring matching between node titles and `weakTopics` / `strongTopics` from `get_latest_student_assessment`.

### Phase 3: Onboarding, Roadmap & Node APIs (`main.py`, `app/views.py`, `prompts.yaml`)
- Implement `/auth/login`, `/courses/suggestions`, `/onboarding`, `/roadmap/generate`, `/roadmap/{roadmap_id}`, `/roadmap/{roadmap_id}/node/{node_id}`, and `/roadmap/{roadmap_id}/progress`.
- Wire `filters` into `active_retriever.hybrid_search(query=combined_query, filters=...)` inside `_prepare_rag_prompt` with automatic fallback to unfiltered search.
- Add `tutor_prompt` templates (`explain`, `quiz`) to `prompts.yaml`.

### Phase 4: Onboarding Modal & Split-Screen Frontend (`frontend/index.html`, `frontend/styles.css`, `frontend/app.js`)
- Build the **Login & Onboarding Question View** (*"What do you want to learn?"* input + clickable course suggestion chips + skill level selector).
- Refactor the main workspace into a **Split-Screen Layout**:
  - **Main Page (Left/Center):** Course details banner, embedded YouTube video player, clickable YouTube video & external link cards, S3 study resources, and an embedded **AI Tutor / Quiz Me** streaming panel.
  - **Right Panel:** Persistent vertical/SVG **Learning Path Roadmap** for the chosen course with status toggles, progress bar, and assessment mastery badges.

---

## 6. Verification Checklist (Once Implemented)
1. **Login & Onboarding Persistence:** Log in as a new `user_id`, pick a suggested course (e.g., `R Programming`), reload `/ui`, and verify the saved course loads automatically without repeating onboarding.
2. **Right-Side Roadmap → Main Page Sync:** Click different nodes in the right-side roadmap and confirm the main page updates the embedded YouTube video, video links, course details, and S3 sources.
3. **Progress & Assessment Badges:** Mark a node `completed`, verify persistence across reloads, and verify `weakTopics` from `gateway_rag.assessments` render a **"Needs Review"** badge.
4. **Node-Scoped AI Tutor:** Click **"Quiz Me"** from the main page while a node is selected and confirm `/chat/stream` streams grounded questions from that node's chapter/sources.
