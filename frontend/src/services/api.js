export const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
export const TOKEN_STORAGE_KEY = 'sketch2ui_token';
export const USER_STORAGE_KEY = 'sketch2ui_user';
export const GUEST_ID_STORAGE_KEY = 'sketch2ui_guest_id';

/**
 * Generates or retrieves a persistent anonymous guest session ID in localStorage.
 */
export function getGuestSessionId() {
  if (typeof localStorage === 'undefined') return null;
  try {
    let guestId = localStorage.getItem(GUEST_ID_STORAGE_KEY);
    if (!guestId) {
      guestId = (typeof crypto !== 'undefined' && crypto.randomUUID)
        ? crypto.randomUUID()
        : `guest_${Date.now()}_${Math.random().toString(36).substring(2, 11)}`;
      localStorage.setItem(GUEST_ID_STORAGE_KEY, guestId);
    }
    return guestId;
  } catch {
    return null;
  }
}

/**
 * Returns current auth token from localStorage if available.
 */
export function getAuthToken() {
  if (typeof localStorage === 'undefined') return null;
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

/**
 * Returns Authorization header with Bearer token if available.
 */
export function getAuthHeaders(token = null) {
  const activeToken = token || getAuthToken();
  return activeToken ? { Authorization: `Bearer ${activeToken}` } : {};
}

/**
 * Returns Authorization header when authenticated, or X-Guest-Session-Id when anonymous.
 */
export function getProjectHeaders(token = null) {
  const activeToken = token || getAuthToken();
  if (activeToken) {
    return { Authorization: `Bearer ${activeToken}` };
  }
  const guestId = getGuestSessionId();
  return guestId ? { 'X-Guest-Session-Id': guestId } : {};
}

/**
 * Normalizes an API project model into the client unified project format.
 */
export function normalizeApiProject(p) {
  if (!p) return null;
  const elements = p.ast_json?.detected_elements || p.ast_json?.elements || [];
  return {
    id: p.id,
    cloudId: p.id,
    name: p.title || 'Untitled Wireframe',
    createdAt: p.created_at,
    updatedAt: p.updated_at,
    thumbnail: p.thumbnail_url || '',
    elements_count: elements.length || p.ast_json?.elements_count || 0,
    detected_elements: elements,
    theme: p.ast_json?.theme || 'modern_dark',
    engine_used: p.ast_json?.engine_used || null,
    fallback_reason: p.ast_json?.fallback_reason || null,
    generated_code: {
      framework: 'React + Tailwind',
      jsx: p.jsx_code || '',
      tailwind: p.tailwind_code || '',
      json: typeof p.ast_json === 'string' ? p.ast_json : JSON.stringify(p.ast_json || {})
    },
    isCloud: true,
    user_id: p.user_id
  };
}

/**
 * Converts client project format into API ProjectCreate payload.
 */
export function toApiProjectPayload(project) {
  let ast = project.ast_json;
  if (!ast && project.generated_code?.json) {
    try {
      ast = JSON.parse(project.generated_code.json);
    } catch {
      ast = {};
    }
  }

  const baseAst = ast && typeof ast === 'object' && !Array.isArray(ast)
    ? { ...ast }
    : {
        detected_elements: project.detected_elements || [],
        elements_count: project.elements_count || 0
      };

  if (project.detected_elements && !baseAst.detected_elements) {
    baseAst.detected_elements = project.detected_elements;
  }
  if (typeof project.elements_count === 'number') {
    baseAst.elements_count = project.elements_count;
  }
  if (project.engine_used) {
    baseAst.engine_used = project.engine_used;
  }
  if (project.theme) {
    baseAst.theme = project.theme;
  }
  if (project.fallback_reason !== undefined) {
    baseAst.fallback_reason = project.fallback_reason;
  }

  return {
    title: project.name || project.title || 'Untitled Wireframe',
    thumbnail_url: project.thumbnail || project.preview || '',
    ast_json: baseAst,
    jsx_code: project.generated_code?.jsx || project.jsx_code || '',
    tailwind_code: project.generated_code?.tailwind || project.tailwind_code || ''
  };
}

/* =========================================================================
   SKETCH INFERENCE API SERVICES (SYNCHRONOUS & ASYNCHRONOUS)
   ========================================================================= */

/**
 * Predicts UI components from an uploaded sketch file synchronously.
 * Hits real FastAPI endpoint: POST ${API_BASE_URL}/api/v1/sketch/predict
 */
export async function predictSketch(file, theme = 'modern_dark') {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('theme', theme || 'modern_dark');

  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/sketch/predict`, {
      method: 'POST',
      headers: {
        ...getAuthHeaders(),
      },
      body: formData,
    });
  } catch {
    throw new Error(`Cannot connect to AI inference engine (${API_BASE_URL}). Please verify that the FastAPI backend server is running.`);
  }

  if (!response.ok) {
    let errorDetail = `HTTP ${response.status} ${response.statusText}`;
    try {
      const errJson = await response.json();
      if (errJson && errJson.detail) {
        errorDetail = errJson.detail;
      }
    } catch {
      try {
        const errText = await response.text();
        if (errText) errorDetail = errText;
      } catch {
        // Fallback to HTTP status text
      }
    }
    throw new Error(errorDetail);
  }

  return await response.json();
}

/**
 * Dispatches an asynchronous inference job to the backend.
 * Hits POST ${API_BASE_URL}/api/v1/sketch/predict-async
 */
export async function predictSketchAsync(file, theme = 'modern_dark') {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('theme', theme || 'modern_dark');

  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/sketch/predict-async`, {
      method: 'POST',
      headers: {
        ...getAuthHeaders(),
      },
      body: formData,
    });
  } catch {
    throw new Error(`Cannot connect to AI inference engine (${API_BASE_URL}). Please verify that the FastAPI backend server is running.`);
  }

  if (!response.ok) {
    let errorDetail = `HTTP ${response.status} ${response.statusText}`;
    try {
      const errJson = await response.json();
      if (errJson && errJson.detail) errorDetail = errJson.detail;
    } catch {
      // Fallback
    }
    throw new Error(errorDetail);
  }

  return await response.json();
}

/**
 * Fetches status and progress telemetry for an async inference job.
 * Hits GET ${API_BASE_URL}/api/v1/sketch/jobs/${jobId}
 */
export async function fetchJobStatus(jobId) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/sketch/jobs/${jobId}`, {
      headers: {
        ...getAuthHeaders(),
      },
    });
  } catch {
    throw new Error(`Failed to check job status. Check backend connection.`);
  }

  if (!response.ok) {
    let errorDetail = `Failed to get job status (HTTP ${response.status})`;
    try {
      const errJson = await response.json();
      if (errJson && errJson.detail) errorDetail = errJson.detail;
    } catch {
      // Fallback
    }
    throw new Error(errorDetail);
  }

  return await response.json();
}

/**
 * Polls job status every intervalMs (default 800ms) until completion or failure.
 */
export async function pollJobUntilComplete(jobId, onProgress = null, intervalMs = 800, maxAttempts = 60) {
  for (let attempt = 0; attempt < maxAttempts; attempt++) {
    const job = await fetchJobStatus(jobId);
    if (onProgress && typeof onProgress === 'function') {
      onProgress(job);
    }

    if (job.status === 'completed') {
      return job.result;
    }

    if (job.status === 'failed') {
      throw new Error(job.error || 'Async sketch inference failed.');
    }

    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }

  throw new Error('Inference job timed out after 48 seconds.');
}

/**
 * Exports the complete synthesized React + Tailwind project boilerplate as a ZIP.
 * Hits POST ${API_BASE_URL}/api/v1/sketch/export-zip
 */
export async function exportProjectZip(projectName, jsxCode) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/sketch/export-zip`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...getAuthHeaders(),
      },
      body: JSON.stringify({
        project_name: projectName || 'Synthesized Wireframe',
        jsx_code: jsxCode || '// Empty UI component',
      }),
    });
  } catch {
    throw new Error(`Cannot connect to backend server (${API_BASE_URL}) to export ZIP. Please verify the backend is running.`);
  }

  if (!response.ok) {
    let errorDetail = `Failed to generate ZIP (HTTP ${response.status})`;
    try {
      const errJson = await response.json();
      if (errJson && errJson.detail) {
        errorDetail = errJson.detail;
      }
    } catch {
      try {
        const errText = await response.text();
        if (errText) errorDetail = errText;
      } catch {
        // Fallback
      }
    }
    throw new Error(errorDetail);
  }

  let filename = `${(projectName || 'wireframe').toLowerCase().replace(/[^\w\s-]/g, '').trim().replace(/[\s-]+/g, '_')}.zip`;
  if (!filename.startsWith('sketch2ui_')) {
    filename = `sketch2ui_${filename}`;
  }

  const disposition = response.headers.get('Content-Disposition');
  if (disposition && disposition.includes('filename=')) {
    const match = disposition.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/);
    if (match && match[1]) {
      filename = match[1].replace(/['"]/g, '').trim();
    }
  }

  const blob = await response.blob();
  const blobUrl = window.URL.createObjectURL(blob);
  const downloadLink = document.createElement('a');
  downloadLink.href = blobUrl;
  downloadLink.download = filename;
  document.body.appendChild(downloadLink);
  downloadLink.click();
  document.body.removeChild(downloadLink);
  window.URL.revokeObjectURL(blobUrl);

  return { success: true, filename };
}

/**
 * Iteratively refines generated React + Tailwind JSX via AI natural-language instruction.
 * Hits POST ${API_BASE_URL}/api/v1/sketch/refine
 */
export async function refineUiCode(currentJsx, instruction, theme = 'modern_dark') {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/sketch/refine`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...getAuthHeaders(),
      },
      body: JSON.stringify({
        current_jsx: currentJsx,
        instruction,
        theme: theme || 'modern_dark',
      }),
    });
  } catch {
    throw new Error(`Cannot connect to AI refinement endpoint (${API_BASE_URL}). Please verify that the FastAPI backend server is running.`);
  }

  if (!response.ok) {
    let errorDetail = `HTTP ${response.status} ${response.statusText}`;
    try {
      const errJson = await response.json();
      if (errJson && errJson.detail) errorDetail = errJson.detail;
    } catch {
      // Fallback
    }
    throw new Error(errorDetail);
  }

  return await response.json();
}

/* =========================================================================
   AUTH API SERVICES
   ========================================================================= */

/**
 * Authenticates with email and password.
 */
export async function loginUser(email, password) {
  const response = await fetch(`${API_BASE_URL}/api/v1/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password })
  });

  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.detail || 'Failed to sign in. Please verify your credentials.');
  }
  return data;
}

/**
 * Registers a new user account.
 */
export async function signupUser(email, password, name) {
  const response = await fetch(`${API_BASE_URL}/api/v1/auth/signup`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, name })
  });

  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.detail || 'Failed to create account.');
  }
  return data;
}

/**
 * Fetches current authenticated user profile using Bearer token.
 */
export async function fetchCurrentUser(token) {
  const response = await fetch(`${API_BASE_URL}/api/v1/auth/me`, {
    headers: {
      ...getAuthHeaders(token)
    }
  });

  if (!response.ok) {
    throw new Error('Authentication expired or invalid');
  }
  return await response.json();
}

/* =========================================================================
   PROJECTS PERSISTENCE API SERVICES
   ========================================================================= */

/**
 * Fetches all projects for the current user (or guest projects).
 */
export async function fetchProjects(token) {
  const response = await fetch(`${API_BASE_URL}/api/v1/projects`, {
    headers: {
      ...getProjectHeaders(token)
    }
  });

  if (!response.ok) {
    throw new Error('Failed to fetch projects from server');
  }

  const rawProjects = await response.json();
  return rawProjects.map(normalizeApiProject);
}

/**
 * Saves a new project to cloud persistence.
 */
export async function createProject(projectData, token) {
  const payload = toApiProjectPayload(projectData);
  const response = await fetch(`${API_BASE_URL}/api/v1/projects`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...getProjectHeaders(token)
    },
    body: JSON.stringify(payload)
  });

  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to create project in cloud');
  }

  const saved = await response.json();
  return normalizeApiProject(saved);
}

/**
 * Updates an existing project on the cloud server.
 */
export async function updateProjectApi(id, projectData, token) {
  const payload = toApiProjectPayload(projectData);
  const response = await fetch(`${API_BASE_URL}/api/v1/projects/${id}`, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      ...getProjectHeaders(token)
    },
    body: JSON.stringify(payload)
  });

  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to update project');
  }

  const updated = await response.json();
  return normalizeApiProject(updated);
}

/**
 * Deletes a project from cloud persistence.
 */
export async function deleteProjectApi(id, token) {
  const response = await fetch(`${API_BASE_URL}/api/v1/projects/${id}`, {
    method: 'DELETE',
    headers: {
      ...getProjectHeaders(token)
    }
  });

  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to delete project');
  }

  return await response.json();
}
