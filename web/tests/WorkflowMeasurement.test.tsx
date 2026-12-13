import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { WorkflowMeasurement } from "@/components/WorkflowMeasurement";
import { WorkflowMeasurementInputSchema, type WorkflowMeasurementRow } from "@/lib/schemas";
import { workflowMetrics } from "@/lib/workflow-metrics";
const id="123e4567-e89b-12d3-a456-426614174000";
const input={baseline_seconds:600,review_seconds:120,correction_seconds:30,comparable:true,synthetic:true,disposition:"accepted_with_corrections" as const};
const row: WorkflowMeasurementRow={id,status:"completed",measurement:null,generation_elapsed_seconds:2,net_human_seconds_saved:null};
afterEach(()=>{cleanup();vi.unstubAllGlobals();});
it("keeps missing, zero, synthetic and rejected observations separate",()=>{
  const metrics=workflowMetrics([
    row,{...row,measurement:{...input,synthetic:false,review_seconds:0,disposition:"rejected"}},
    {...row,measurement:input,net_human_seconds_saved:450},
  ]);
  expect(metrics.jobs).toBe(2);expect(metrics.synthetic).toBe(1);expect(metrics.missing).toBe(1);
  expect(metrics.review).toEqual({mean:0,count:1});expect(metrics.acceptance.mean).toBe(0);
  expect(metrics.net).toBeNull();expect(metrics.comparable).toBe(0);
  expect(workflowMetrics([]).latency.mean).toBeNull();
  expect(workflowMetrics([{...row,measurement:{...input,synthetic:false},net_human_seconds_saved:-10}]).net).toBe(-10);
});
it.each([-1,1.5,true,"0",2147483648])("rejects invalid duration %s", value=>{
  expect(WorkflowMeasurementInputSchema.safeParse({...input,review_seconds:value}).success).toBe(false);
});
it("saves synthetic measurements through typed API and preserves explicit zero",async()=>{
  const fetchMock=vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({results:[row]})))
    .mockResolvedValueOnce(new Response(JSON.stringify({...row,measurement:{...input,review_seconds:0},net_human_seconds_saved:570})));
  vi.stubGlobal("fetch",fetchMock);render(<WorkflowMeasurement/>);
  await screen.findByText(/1 non-synthetic jobs/);
  fireEvent.change(screen.getByLabelText("Measurement job"),{target:{value:id}});
  fireEvent.change(screen.getByLabelText("Human baseline (seconds)"),{target:{value:"600"}});
  fireEvent.change(screen.getByLabelText("Human review (seconds)"),{target:{value:"0"}});
  fireEvent.change(screen.getByLabelText("Human correction (seconds)"),{target:{value:"30"}});
  fireEvent.click(screen.getByLabelText(/comparable scope/));fireEvent.click(screen.getByLabelText("Synthetic measurements"));
  fireEvent.change(screen.getByLabelText("Final review disposition"),{target:{value:"accepted_with_corrections"}});
  fireEvent.click(screen.getByRole("button",{name:"Save measurement"}));
  await screen.findByText(/Measurement saved/);
  expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({...input,review_seconds:0});
  expect(screen.getByText(/1 synthetic jobs excluded/)).toBeInTheDocument();
});
it("reports unavailable measurements", async()=>{
  vi.stubGlobal("fetch",vi.fn().mockRejectedValue(new Error("offline")));
  render(<WorkflowMeasurement/>);await screen.findByText("Measurements unavailable.");
});
it("surfaces save failures and allows retry", async()=>{
  vi.stubGlobal("fetch",vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({results:[row]})))
    .mockResolvedValueOnce(new Response(JSON.stringify({error:"Generation changed"}),{status:400})));
  render(<WorkflowMeasurement/>);await screen.findByText(/1 non-synthetic jobs/);
  fireEvent.change(screen.getByLabelText("Measurement job"),{target:{value:id}});
  fireEvent.click(screen.getByRole("button",{name:"Save measurement"}));
  await screen.findByText("Generation changed");
  await waitFor(()=>expect(screen.getByRole("button",{name:"Save measurement"})).toBeEnabled());
});
