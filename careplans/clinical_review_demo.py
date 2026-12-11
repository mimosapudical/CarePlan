"""Export an offline browser reviewer from the synthetic coding audit."""
import argparse
import json
from pathlib import Path

from . import clinical_coding_demo as audit


def build_data():
    data = {}
    for case_id, (note, proposals, _) in audit.CASES.items():
        report = audit.report(case_id)
        choices = [audit.review(case_id, "defer")]
        for row in report["candidates"]:
            choices.append(audit.review(case_id, "reject", row["code"]))
            if row["status"] == "supported":
                choices.append(audit.review(case_id, "accept", row["code"]))
        for row in report["missed_evidence"]:
            choices.append(audit.review(case_id, "correct", row["code"]))
        data[case_id] = {"note": note, "proposals": proposals, "report": report, "choices": choices}
    return data


def render_html():
    data = json.dumps(build_data(), ensure_ascii=True).replace("<", "\\u003c")
    return HTML.replace("__CASE_DATA__", data)


HTML = r'''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CarePlan | Clinical evidence review demo</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f6f8;color:#172b3a;font:16px/1.55 system-ui,sans-serif}main{max-width:940px;margin:auto;padding:28px 18px 64px}h1{font-size:28px;margin:0}h2{font-size:18px;margin:0 0 12px}header{margin-bottom:24px}section{background:white;border:1px solid #d6e0e6;border-radius:10px;padding:20px;margin:14px 0}.hint{color:#4b6170;font-size:14px}label{font-weight:600}select,button{font:inherit;padding:9px 12px;border:1px solid #9fb0bd;border-radius:6px;background:white;color:#172b3a}select{max-width:100%}button{cursor:pointer;margin:4px}button:focus-visible,select:focus-visible{outline:3px solid #326b9e}button.primary{background:#174b69;color:white;border-color:#174b69}article{border-top:1px solid #e1e7eb;padding:10px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#edf2f5;padding:12px;border-radius:6px}mark{background:#e7f1ff;color:#172b3a}#notice{font-weight:600;color:#8c4810}button:disabled{opacity:.5;cursor:default}
</style>
<main><header><p class="hint">CAREPLAN / QUALITY ENGINEERING</p><h1>Clinical coding evidence review</h1><p id="notice">Synthetic data only · Not for clinical use or billing</p><p>Review generated problem candidates against source text before accepting a demonstration code.</p></header>
<section><label for="case">Synthetic scenario</label> <select id="case"></select><h2>Source note</h2><p id="note"></p><h2>Simulated model problem list</h2><p id="proposals"></p></section>
<section><h2>Evidence gate</h2><div id="candidates"></div><h2>Omitted evidence</h2><div id="missing"></div><p id="unmapped"></p></section>
<section><h2>Reviewer decision</h2><p class="hint">Only decisions permitted by the Python evidence audit are offered. No authenticated or persistent audit trail.</p><div id="actions"></div><p id="status" role="status" aria-live="polite">No decision selected.</p><pre id="record" hidden></pre><button id="download" class="primary" disabled>Export review JSON</button></section></main>
<script type="application/json" id="case-data">__CASE_DATA__</script>
<script>
'use strict';
const data=JSON.parse(document.getElementById('case-data').textContent);
const el=id=>document.getElementById(id);let selected=null;
function node(tag,text){const n=document.createElement(tag);n.textContent=text;return n;}
function rows(target,items){target.replaceChildren();if(!items.length){target.append(node('p','None'));return;}for(const row of items){const a=node('article','');a.append(node('strong',row.code+' — '+row.status));if(!row.evidence.length)a.append(node('p','No matching source evidence.'));for(const span of row.evidence){const p=node('p','');p.append(node('mark',span.text),document.createTextNode(' ['+span.status+'; '+span.start+':'+span.end+']'));a.append(p);}target.append(a);}}
function choose(record){selected=record;el('record').hidden=false;el('record').textContent=JSON.stringify(record,null,2);el('status').textContent='Selected: '+record.review.decision+(record.review.code?' '+record.review.code:'');el('download').disabled=false;}
function show(){const c=data[el('case').value];selected=null;el('note').textContent=c.note;el('proposals').textContent=c.proposals.join(' · ')||'None';rows(el('candidates'),c.report.candidates);rows(el('missing'),c.report.missed_evidence);el('unmapped').textContent='Unmapped proposals: '+(c.report.unmapped.join(' · ')||'None');el('actions').replaceChildren();for(const r of c.choices){const b=node('button',r.review.decision+(r.review.code?' '+r.review.code:''));b.type='button';b.addEventListener('click',()=>choose(r));el('actions').append(b);}el('status').textContent='No decision selected.';el('record').hidden=true;el('record').textContent='';el('download').disabled=true;}
for(const key of Object.keys(data).sort()){const opt=node('option',key);opt.value=key;el('case').append(opt);}el('case').value='mixed';el('case').addEventListener('change',show);el('download').addEventListener('click',()=>{if(!selected)return;const url=URL.createObjectURL(new Blob([JSON.stringify(selected,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='synthetic-review-'+selected.case_id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});show();
</script></html>'''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    args.output.write_text(render_html(), encoding="utf-8")


if __name__ == "__main__":
    main()
