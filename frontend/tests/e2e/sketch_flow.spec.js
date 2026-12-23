import { test, expect } from '@playwright/test';

// Minimal valid 1x1 PNG buffer so tests never depend on external files
const SAMPLE_PNG_BUFFER = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64'
);

const INITIAL_JSX = `import React, { useState } from "react";

export default function E2ELoginCard() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  return (
    <div className="min-h-screen bg-[#0b0f19] flex items-center justify-center p-6">
      <form className="w-full max-w-md rounded-2xl bg-slate-900 border border-white/10 p-8 space-y-5">
        <h2 className="text-2xl font-bold text-white">Welcome Back</h2>
        <p className="text-sm text-slate-400">Sign in to your workspace</p>
        <div className="space-y-2">
          <label className="block text-xs font-medium text-slate-300">Email Address</label>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="alex@company.com"
            className="w-full px-3.5 py-2.5 rounded-xl bg-slate-800 border border-slate-700 text-white"
          />
        </div>
        <div className="space-y-2">
          <label className="block text-xs font-medium text-slate-300">Password</label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            className="w-full px-3.5 py-2.5 rounded-xl bg-slate-800 border border-slate-700 text-white"
          />
        </div>
        <button
          type="submit"
          className="w-full py-2.5 px-4 rounded-xl bg-cyan-500 text-white font-semibold"
        >
          Sign In
        </button>
      </form>
    </div>
  );
}`;

const REFINED_JSX = `import React, { useState } from "react";

export default function E2ELoginCard() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <form className="w-full max-w-md rounded-2xl bg-white border border-slate-200 p-8 space-y-5">
        <h2 className="text-2xl font-bold text-slate-900">Welcome Back</h2>
        <p className="text-sm text-slate-500">Sign in to your workspace</p>
        <div className="space-y-2">
          <label className="block text-xs font-medium text-slate-700">Email Address</label>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="alex@company.com"
            className="w-full px-3.5 py-2.5 rounded-xl bg-white border border-slate-300 text-slate-900"
          />
        </div>
        <div className="space-y-2">
          <label className="block text-xs font-medium text-slate-700">Password</label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            className="w-full px-3.5 py-2.5 rounded-xl bg-white border border-slate-300 text-slate-900"
          />
        </div>
        <button
          type="submit"
          className="w-full py-2.5 px-4 rounded-xl bg-blue-600 text-white font-semibold"
        >
          Sign In
        </button>
        <button
          type="button"
          className="w-full py-2.5 px-4 rounded-xl border border-slate-300 bg-white text-slate-800 font-medium"
        >
          Continue with Google
        </button>
      </form>
    </div>
  );
}`;

const MOCK_PREDICTION_RESULT = {
  status: 'success',
  project_name: 'E2E Mock Login',
  theme: 'modern_dark',
  engine_used: 'multimodal_vision',
  fallback_reason: null,
  elements_count: 4,
  detected_elements: [
    { name: 'Heading', conf: '98%', color: 'bg-purple-500', text: 'Welcome Back' },
    { name: 'TextBox', conf: '96%', color: 'bg-cyan-500', label_above: 'Email Address', type: 'email' },
    { name: 'TextBox', conf: '95%', color: 'bg-cyan-500', label_above: 'Password', type: 'password' },
    { name: 'Button', conf: '97%', color: 'bg-rose-500', text: 'Sign In' },
  ],
  generated_code: {
    framework: 'React + Tailwind',
    jsx: INITIAL_JSX,
    production_jsx: INITIAL_JSX,
    tailwind: '',
    json: JSON.stringify([{ name: 'Heading', text: 'Welcome Back' }], null, 2),
  },
};

async function setupApiMocks(page, { onRefineRequest, onPredictRequest } = {}) {
  // Stub Tailwind CDN inside the sandboxed preview iframe so offline CI runs stay deterministic
  await page.route('https://cdn.tailwindcss.com/**', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/javascript',
      body: '',
    });
  });

  await page.route('**/api/v1/sketch/predict-async', async (route) => {
    if (onPredictRequest) {
      onPredictRequest(route.request());
    }
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        job_id: 'job_e2e_001',
        status: 'queued',
        step: 'Queued for inference',
        progress: 10,
      }),
    });
  });

  await page.route('**/api/v1/sketch/jobs/job_e2e_001', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        job_id: 'job_e2e_001',
        status: 'completed',
        step: 'Complete',
        progress: 100,
        result: MOCK_PREDICTION_RESULT,
      }),
    });
  });

  await page.route('**/api/v1/sketch/predict', async (route) => {
    if (onPredictRequest) {
      onPredictRequest(route.request());
    }
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(MOCK_PREDICTION_RESULT),
    });
  });

  await page.route('**/api/v1/sketch/refine', async (route) => {
    const body = route.request().postDataJSON();
    if (onRefineRequest) {
      onRefineRequest(body);
    }
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        jsx_code: REFINED_JSX,
        theme: body?.theme || 'modern_dark',
      }),
    });
  });
}

async function openStudioWorkspace(page) {
  await page.goto('/');
  await page.getByRole('button', { name: 'Start Creating' }).click();
  await expect(page.getByRole('heading', { name: 'Upload Your Sketch' })).toBeVisible();
}

async function uploadSampleSketch(page) {
  const fileInput = page.locator('input[type="file"]');
  await fileInput.setInputFiles({
    name: 'sample-sketch.png',
    mimeType: 'image/png',
    buffer: SAMPLE_PNG_BUFFER,
  });
}

test.describe('Sketch2UI Core E2E Flows', () => {
  test('home and workspace load cleanly with zero console errors', async ({ page }) => {
    const consoleErrors = [];
    const pageErrors = [];

    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        consoleErrors.push(msg.text());
      }
    });
    page.on('pageerror', (err) => {
      pageErrors.push(err.message);
    });

    await setupApiMocks(page);
    await page.goto('/');

    await expect(page.getByRole('heading', { name: /Turn your sketches into/i })).toBeVisible();
    await page.getByRole('button', { name: 'Start Creating' }).click();
    await expect(page.getByRole('heading', { name: 'Upload Your Sketch' })).toBeVisible();

    expect(consoleErrors, `Console errors detected: ${consoleErrors.join('; ')}`).toEqual([]);
    expect(pageErrors, `Page errors detected: ${pageErrors.join('; ')}`).toEqual([]);
  });

  test('theme selector switches between Clean Light, Modern Dark, and Vibrant Brand', async ({ page }) => {
    await setupApiMocks(page);
    await openStudioWorkspace(page);

    const cleanLightBtn = page.getByRole('button', { name: 'Clean Light' }).first();
    const modernDarkBtn = page.getByRole('button', { name: 'Modern Dark' }).first();
    const vibrantBrandBtn = page.getByRole('button', { name: 'Vibrant Brand' }).first();

    // Default theme on upload workspace is Clean Light
    await expect(cleanLightBtn).toHaveClass(/border-white\/15/);

    // Switch to Modern Dark
    await modernDarkBtn.click();
    await expect(modernDarkBtn).toHaveClass(/border-white\/15/);
    await expect(cleanLightBtn).not.toHaveClass(/border-white\/15/);

    // Switch to Vibrant Brand
    await vibrantBrandBtn.click();
    await expect(vibrantBrandBtn).toHaveClass(/border-white\/15/);
    await expect(modernDarkBtn).not.toHaveClass(/border-white\/15/);

    // Switch back to Clean Light
    await cleanLightBtn.click();
    await expect(cleanLightBtn).toHaveClass(/border-white\/15/);
    await expect(vibrantBrandBtn).not.toHaveClass(/border-white\/15/);
  });

  test('uploading a sample sketch renders sandboxed iframe without leaked React preamble', async ({ page }) => {
    await setupApiMocks(page);
    await openStudioWorkspace(page);

    await page.getByRole('button', { name: 'Modern Dark' }).first().click();
    await uploadSampleSketch(page);

    const iframeEl = page.locator('iframe[title="VLM High-Fidelity Preview"]');
    await expect(iframeEl).toBeVisible();
    await expect(iframeEl).toHaveAttribute('sandbox', 'allow-scripts');

    const srcDoc = await iframeEl.getAttribute('srcdoc');
    expect(srcDoc).toBeTruthy();
    expect(srcDoc).not.toMatch(/import\s+React/);
    expect(srcDoc).not.toMatch(/export\s+default/);

    const frame = page.frameLocator('iframe[title="VLM High-Fidelity Preview"]');
    await expect(frame.getByRole('heading', { name: 'Welcome Back' })).toBeVisible();
    await expect(frame.getByRole('button', { name: 'Sign In' })).toBeVisible();

    const renderedText = await frame.locator('body').innerText();
    expect(renderedText).not.toContain('import React');
    expect(renderedText).not.toContain('export default');
    expect(renderedText).not.toContain('useState(');
  });

  test('submitting an instruction in Refine UI with AI bar updates rendered code', async ({ page }) => {
    let capturedRefinePayload = null;
    await setupApiMocks(page, {
      onRefineRequest: (payload) => {
        capturedRefinePayload = payload;
      },
    });
    await openStudioWorkspace(page);
    await uploadSampleSketch(page);

    const iframeEl = page.locator('iframe[title="VLM High-Fidelity Preview"]');
    await expect(iframeEl).toBeVisible();

    const codeBlock = page.locator('pre code');
    await expect(codeBlock).toContainText('Welcome Back');
    await expect(codeBlock).not.toContainText('Continue with Google');

    const refineInput = page.getByPlaceholder(/Refine UI with AI/i);
    await refineInput.fill('Add a Google login button and make it light mode');
    await page.getByRole('button', { name: 'Refine', exact: true }).click();

    await expect(page.getByText('UI refined with AI')).toBeVisible();
    await expect(codeBlock).toContainText('Continue with Google');

    const frame = page.frameLocator('iframe[title="VLM High-Fidelity Preview"]');
    await expect(frame.getByRole('button', { name: 'Continue with Google' })).toBeVisible();

    const refinedText = await frame.locator('body').innerText();
    expect(refinedText).not.toContain('import React');
    expect(refinedText).not.toContain('export default');

    expect(capturedRefinePayload).toMatchObject({
      instruction: 'Add a Google login button and make it light mode',
      theme: 'clean_light',
    });
  });
});
