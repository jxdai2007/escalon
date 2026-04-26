import type { CallMeta } from "./spec-types.js";

export type Message = { role: "user" | "assistant"; content: string };

export async function callLlm(
  model: string,
  messages: Message[],
  maxTokens = 1024,
  temperature = 0.0,
): Promise<[string, CallMeta]> {
  const t0 = performance.now();
  let text: string;
  let tokensIn = 0;
  let tokensOut = 0;

  if (model.startsWith("anthropic/")) {
    const { default: Anthropic } = await import("@anthropic-ai/sdk");
    const client = new Anthropic({ apiKey: process.env.ANTHROPIC_API_KEY });
    const bare = model.slice("anthropic/".length);
    const resp = await client.messages.create({
      model: bare,
      max_tokens: maxTokens,
      temperature,
      messages: messages.map((m) => ({ role: m.role, content: m.content })),
    });
    text = resp.content[0].type === "text" ? resp.content[0].text : "";
    tokensIn = resp.usage.input_tokens;
    tokensOut = resp.usage.output_tokens;
  } else if (model.startsWith("openai/")) {
    const { default: OpenAI } = await import("openai");
    const client = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });
    const bare = model.slice("openai/".length);
    const resp = await client.chat.completions.create({
      model: bare,
      max_tokens: maxTokens,
      temperature,
      messages,
    });
    text = resp.choices[0].message.content ?? "";
    tokensIn = resp.usage?.prompt_tokens ?? 0;
    tokensOut = resp.usage?.completion_tokens ?? 0;
  } else {
    // OpenRouter (also handles "openrouter/..." prefixes)
    const apiKey = process.env.OPENROUTER_API_KEY;
    const bare = model.startsWith("openrouter/") ? model.slice("openrouter/".length) : model;
    const resp = await fetch("https://openrouter.ai/api/v1/chat/completions", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${apiKey}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ model: bare, max_tokens: maxTokens, temperature, messages }),
    });
    if (!resp.ok) throw new Error(`OpenRouter ${resp.status}: ${await resp.text()}`);
    const body = (await resp.json()) as {
      choices: { message: { content: string } }[];
      usage?: { prompt_tokens?: number; completion_tokens?: number };
    };
    text = body.choices[0].message.content;
    tokensIn = body.usage?.prompt_tokens ?? 0;
    tokensOut = body.usage?.completion_tokens ?? 0;
  }

  const latencyMs = Math.round(performance.now() - t0);
  return [text, { tokens_in: tokensIn, tokens_out: tokensOut, latency_ms: latencyMs, strategy: null }];
}
