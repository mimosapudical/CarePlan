import { WorkflowMeasurementListSchema } from "@/lib/schemas";
import { djangoFetch, proxyJson, upstreamUnavailable } from "@/lib/server/django-client";
export const runtime = "nodejs";
export async function GET() {
  try { return await proxyJson(await djangoFetch("/api/ops/measurements/"), WorkflowMeasurementListSchema); }
  catch { return upstreamUnavailable(); }
}
