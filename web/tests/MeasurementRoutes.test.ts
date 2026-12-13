// @vitest-environment node
import {afterEach,expect,it,vi} from 'vitest';
vi.mock('server-only',()=>({}));
import {GET} from '@/app/api/ops/measurements/route';
import {PUT} from '@/app/api/ops/care-plans/[id]/measurement/route';
const id='123e4567-e89b-12d3-a456-426614174000';
const input={baseline_seconds:600,review_seconds:120,correction_seconds:30,comparable:true,synthetic:true,disposition:'accepted_with_corrections'};
const row={id,status:'completed',measurement:input,generation_elapsed_seconds:2,net_human_seconds_saved:450};
const context={params:Promise.resolve({id})};
afterEach(()=>vi.unstubAllGlobals());
it('forwards and validates measurement GET',async()=>{
 const fetchMock=vi.fn().mockResolvedValue(new Response(JSON.stringify({results:[row]})));
 vi.stubGlobal('fetch',fetchMock);
 expect(await (await GET()).json()).toEqual({results:[row]});
 expect(String(fetchMock.mock.calls[0][0])).toContain('/api/ops/measurements/');
 expect(fetchMock.mock.calls[0][1].cache).toBe('no-store');
});
it('forwards typed PUT with id and body',async()=>{
 const fetchMock=vi.fn().mockResolvedValue(new Response(JSON.stringify(row)));
 vi.stubGlobal('fetch',fetchMock);
 const response=await PUT(new Request('http://localhost/api',{method:'PUT',body:JSON.stringify(input)}),context);
 expect(response.status).toBe(200);expect(await response.json()).toEqual(row);
 expect(String(fetchMock.mock.calls[0][0])).toContain(`/api/ops/care-plans/${id}/measurement/`);
 expect(fetchMock.mock.calls[0][1].method).toBe('PUT');
 expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual(input);
});
it.each(['{',JSON.stringify({...input,review_seconds:-1})])('rejects invalid PUT before forwarding',async body=>{
 const fetchMock=vi.fn();vi.stubGlobal('fetch',fetchMock);
 expect((await PUT(new Request('http://localhost/api',{method:'PUT',body}),context)).status).toBe(400);
 expect(fetchMock).not.toHaveBeenCalled();
});
it('preserves domain errors',async()=>{
 vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify({error:'not found'}),{status:404})));
 expect((await PUT(new Request('http://localhost/api',{method:'PUT',body:JSON.stringify(input)}),context)).status).toBe(404);
});
it('normalizes unavailable upstream and invalid successful payloads',async()=>{
 vi.stubGlobal('fetch',vi.fn().mockRejectedValue(new Error('offline')));
 expect((await GET()).status).toBe(502);
 vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response('{}')));
 expect((await GET()).status).toBe(502);
});
