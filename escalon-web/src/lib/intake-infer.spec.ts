import { strict as assert } from "node:assert";
import { test } from "node:test";

import { api, ApiError } from "./api";
import { inferRubric } from "./intake-infer";

test("api.intake.inferRubricV2 posts to /api/intake/infer-rubric-v2 and returns parsed JSON", async () => {
  const originalFetch = globalThis.fetch;
  let capturedInput: unknown;
  let capturedInit: RequestInit | undefined;
  globalThis.fetch = async (input: string | URL | Request, init?: RequestInit) => {
    capturedInput = input;
    capturedInit = init;
    return new Response(
      JSON.stringify({
        task_family: "api-chaining",
        rubric: { criteria: [{ name: "quality", description: "x", weight: 1 }] },
        calibration: [{ input: "i", output: "o", scores: { quality: 4 } }],
        provenance: {
          synthesised_task_description: "chain API tools reliably",
          family_rationale: "the tasks focus on choosing and parameterizing tools",
        },
        warnings: [],
      }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    );
  };

  try {
    const out = await api.intake.inferRubricV2({
      source: "describe",
      description: "  build an API agent  ",
      values_text: " correctness ",
      repo_url: " https://example.com/repo.git ",
      repo_path: "  /tmp/repo  ",
      tasks: [{ input: "leave me alone", ideal_output: "untouched" }],
    });

    assert.equal(capturedInput, "/api/intake/infer-rubric-v2");
    assert.equal(capturedInit?.method, "POST");
    assert.deepEqual(JSON.parse(String(capturedInit?.body)), {
      source: "describe",
      description: "build an API agent",
      values_text: "correctness",
      repo_url: "https://example.com/repo.git",
      repo_path: "/tmp/repo",
      tasks: [{ input: "leave me alone", ideal_output: "untouched" }],
    });
    assert.equal(out.task_family, "api-chaining");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("api.intake.inferRubricV2 trims whitespace without changing string field presence", async () => {
  const originalFetch = globalThis.fetch;
  let capturedInit: RequestInit | undefined;
  globalThis.fetch = async (_input: string | URL | Request, init?: RequestInit) => {
    capturedInit = init;
    return new Response(
      JSON.stringify({
        task_family: "api-chaining",
        rubric: { criteria: [] },
        calibration: [],
        provenance: {
          synthesised_task_description: "",
          family_rationale: "",
        },
        warnings: [],
      }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    );
  };

  try {
    await api.intake.inferRubricV2({
      source: "codebase",
      description: "   ",
      values_text: "  ",
      repo_url: " ",
      repo_path: "\t",
    });

    assert.deepEqual(JSON.parse(String(capturedInit?.body)), {
      source: "codebase",
      description: "",
      values_text: "",
      repo_url: "",
      repo_path: "",
    });
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("inferRubric delegates to api.intake.inferRubricV2", async () => {
  const originalFetch = globalThis.fetch;
  let calls = 0;
  globalThis.fetch = async () => {
    calls += 1;
    return new Response(
      JSON.stringify({
        task_family: "api-chaining",
        rubric: { criteria: [] },
        calibration: [],
        provenance: {
          synthesised_task_description: "",
          family_rationale: "",
        },
        warnings: [],
      }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    );
  };

  try {
    const out = await inferRubric({ source: "task_list", tasks: [] });
    assert.equal(calls, 1);
    assert.equal(out.task_family, "api-chaining");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("api.intake.inferRubricV2 surfaces ApiError message on failure", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () =>
    new Response(JSON.stringify({ detail: "LLM timeout" }), {
      status: 504,
      headers: { "Content-Type": "application/json" },
    });

  try {
    await assert.rejects(
      () => api.intake.inferRubricV2({ source: "task_list", tasks: [] }),
      (err: unknown) => err instanceof ApiError && err.message === "LLM timeout",
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
