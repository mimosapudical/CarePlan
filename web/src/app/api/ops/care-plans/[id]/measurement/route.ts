import { NextResponse } from "next/server";
import { WorkflowMeasurementInputSchema, WorkflowMeasurementRowSchema } from "@/lib/schemas";
import { djangoFetch, proxyJson, upstreamUnavailable } from "@/lib/server/django-client";
export const runtime = "nodejs";
export async function PUT(request: Request, context: {params: Promise<{id: string}>}) {
  const input = WorkflowMeasurementInputSchema.safeParse(await request.json().catch(() => null));
  if (!input.success) return NextResponse.json({error: "Invalid measurement"}, {status: 400});
  const {id} = await context.params;
  try {
    return await proxyJson(await djangoFetch(`/api/ops/care-plans/${encodeURIComponent(id)}/measurement/`, {
      method: "PUT", headers: {"content-type": "application/json"}, body: JSON.stringify(input.data),
    }), WorkflowMeasurementRowSchema);
  } catch { return upstreamUnavailable(); }
}
