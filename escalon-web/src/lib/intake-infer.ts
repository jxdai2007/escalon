import { api } from "./api";
import type { InferRubricRequest, InferRubricResponse } from "./types";

export function inferRubric(
  req: InferRubricRequest,
): Promise<InferRubricResponse> {
  return api.intake.inferRubricV2(req);
}
