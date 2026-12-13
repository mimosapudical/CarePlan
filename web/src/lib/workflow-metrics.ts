import type { WorkflowMeasurementRow } from "./schemas";
export function workflowMetrics(rows: WorkflowMeasurementRow[]) {
  const real = rows.filter(r => !r.measurement?.synthetic);
  const mean = (values: (number | null | undefined)[]) => {
    const present = values.filter((v): v is number => v != null);
    return {count: present.length, mean: present.length ? present.reduce((a,b) => a+b,0)/present.length : null};
  };
  const reviewed = real.filter(r => r.status === "completed" && r.measurement?.disposition != null);
  const saved = real.filter(r => r.net_human_seconds_saved !== null);
  return {
    jobs: real.length, synthetic: rows.length - real.length,
    missing: real.filter(r => !r.measurement).length,
    latency: mean(real.map(r => r.generation_elapsed_seconds)),
    baseline: mean(real.map(r => r.measurement?.baseline_seconds)),
    review: mean(real.map(r => r.measurement?.review_seconds)),
    correction: mean(real.map(r => r.measurement?.correction_seconds)),
    acceptance: {count: reviewed.length, mean: reviewed.length ? reviewed.filter(r => r.measurement?.disposition !== "rejected").length/reviewed.length : null},
    comparable: saved.length, net: saved.length ? saved.reduce((sum,r) => sum + r.net_human_seconds_saved!,0) : null,
  };
}
