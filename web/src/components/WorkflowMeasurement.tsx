"use client";
import { useEffect, useState, type FormEvent } from "react";
import { getWorkflowMeasurements, putWorkflowMeasurement } from "@/lib/careplan-api";
import type { WorkflowMeasurementRow } from "@/lib/schemas";
import { workflowMetrics } from "@/lib/workflow-metrics";

export function WorkflowMeasurement({ revision = "" }: { revision?: string }) {
  const [loaded, setLoaded] = useState(false);
  const [rows, setRows] = useState<WorkflowMeasurementRow[]>([]);
  const [message, setMessage] = useState("Loading measurements…");
  const [selected, setSelected] = useState("");
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    let active = true;
    void getWorkflowMeasurements().then(data => {
      if (active) {setRows(data.results); setLoaded(true); setMessage("");}
    }).catch(() => {if (active) setMessage("Measurements unavailable.");});
    return () => {active = false;};
  }, [revision]);
  const metrics = workflowMetrics(rows);
  const current = rows.find(r => r.id === selected);
  const measurement = current?.measurement;
  const seconds = (value: number | null) => value === null ? "Unknown" : `${value.toFixed(1)}s`;
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const duration = (key: string) => form.get(key) === "" ? null : Number(form.get(key));
    setSaving(true);
    try {
      const row = await putWorkflowMeasurement(selected, {
        baseline_seconds: duration("baseline_seconds"), review_seconds: duration("review_seconds"),
        correction_seconds: duration("correction_seconds"), comparable: form.get("comparable") === "on",
        synthetic: form.get("synthetic") === "on", disposition: form.get("disposition") || null,
      });
      setRows(previous => previous.map(r => r.id === row.id ? row : r));
      setMessage("Measurement saved (replaces previous observation).");
    } catch (error) {setMessage(error instanceof Error ? error.message : "Could not save measurement.");}
    finally {setSaving(false);}
  }
  return <section className="panel" aria-label="Workflow value measurement">
    <h2>Workflow value measurement</h2>
    <p>Human labor and machine runtime are separate. Unknown values are excluded, never treated as zero.</p>
    {loaded && <>
    <p>{metrics.jobs} non-synthetic jobs · {metrics.missing} missing measurement records · {metrics.synthetic} synthetic jobs excluded</p>
    <p>Generation runtime (all attempts, excludes queue): {seconds(metrics.latency.mean)} (n={metrics.latency.count}/{metrics.jobs})</p>
    <p>{metrics.jobs - metrics.baseline.count} missing human baselines</p>
    <p>Human review: {seconds(metrics.review.mean)} (n={metrics.review.count}/{metrics.jobs}) · Correction: {seconds(metrics.correction.mean)} (n={metrics.correction.count}/{metrics.jobs})</p>
    <p>Acceptance among final reviews: {metrics.acceptance.mean === null ? "Unknown" : `${(100*metrics.acceptance.mean).toFixed(1)}%`} (n={metrics.acceptance.count}/{metrics.jobs})</p>
    <p>Net human time saved: {seconds(metrics.net)} · {metrics.comparable}/{metrics.jobs} comparable accepted jobs</p>
    <p className="muted">Self-reported review disposition is a quality signal, not proof of clinical quality or causal business savings.</p>
    <label>Measurement job<select value={selected} onChange={e => setSelected(e.target.value)}>
      <option value="">Select job</option>{rows.map(r => <option key={r.id} value={r.id}>{r.id} ({r.status})</option>)}
    </select></label>
    {current && <form className="measurement-form" key={selected} onSubmit={save}>
      {(["baseline_seconds", "review_seconds", "correction_seconds"] as const).map(key => <label key={key}>
        {{baseline_seconds:"Human baseline (seconds)",review_seconds:"Human review (seconds)",correction_seconds:"Human correction (seconds)"}[key]}
        <input name={key} type="number" min="0" max="2147483647" step="1" defaultValue={measurement?.[key] ?? ""}/>
      </label>)}
      <label><input name="comparable" type="checkbox" defaultChecked={measurement?.comparable ?? false}/>Baseline and AI-assisted work have comparable scope and quality requirements</label>
      <label><input name="synthetic" type="checkbox" defaultChecked={measurement?.synthetic ?? false}/>Synthetic measurements</label>
      <label>Final review disposition<select name="disposition" defaultValue={measurement?.disposition ?? ""}>
        <option value="">Not reviewed</option>
        {current.status === "completed" && <><option value="accepted">Accepted</option><option value="accepted_with_corrections">Accepted with corrections</option><option value="rejected">Rejected</option></>}
      </select></label>
      <button className="button" disabled={saving} type="submit">{saving ? "Saving…" : "Save measurement"}</button>
    </form>}
    </>}
    {message && <p aria-live="polite">{message}</p>}
  </section>;
}
