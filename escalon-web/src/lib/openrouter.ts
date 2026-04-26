import { useQuery } from "@tanstack/react-query";

export type OpenRouterModel = {
  id: string;
  context_length: number;
  prompt_price_per_token: number;
};

export async function fetchOpenRouterModels(): Promise<OpenRouterModel[]> {
  const resp = await fetch("/api/openrouter/models");
  if (!resp.ok) {
    throw new Error(`Failed to fetch models: ${resp.status}`);
  }
  const body = await resp.json();
  return body.models;
}

export function useOpenRouterModels() {
  return useQuery({
    queryKey: ["openrouter-models"],
    queryFn: fetchOpenRouterModels,
    staleTime: 60 * 60 * 1000,
  });
}
