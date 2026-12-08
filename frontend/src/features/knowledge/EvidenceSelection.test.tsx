import { render, screen } from '@testing-library/react';
import { test, vi } from 'vitest';
import { ApiClient, ApiError } from '../../api/client';
import { EvidenceSelection } from './EvidenceSelection';

test('protected resource rejection explains lineage failure', async()=>{
 const api=new ApiClient();
 vi.spyOn(api,'evidenceSelection').mockRejectedValue(new ApiError('KNOWLEDGE_TURN_MISMATCH',403));
 render(<EvidenceSelection api={api} conversationId='c'/>);
 await screen.findByText(/资源关联校验失败/);
});
test('selected evidence fails closed when preview cannot be verified', async()=>{
 const api=new ApiClient();
 vi.spyOn(api,'evidenceSelection').mockResolvedValue({id:'c',selected_evidence_bundle_ids:['bundle']} as never);
 vi.spyOn(api,'evidenceBundle').mockRejectedValue(new Error('offline'));
 render(<EvidenceSelection api={api} conversationId='c'/>);
 await screen.findByText(/来源失效或离线/);
});

test('a keyed conversation switch discards old sources and late previews',async()=>{
 const api=new ApiClient();let resolve!:(value:never)=>void;
 vi.spyOn(api,'evidenceSelection').mockImplementation(async chat=>({id:chat,selected_evidence_bundle_ids:chat==='old'?['bundle']:[]} as never));
 vi.spyOn(api,'evidenceBundle').mockImplementation(()=>new Promise(r=>{resolve=r;}));
 const view=render(<EvidenceSelection key='old' api={api} conversationId='old'/>);
 await screen.findByText(/来源失效或离线/);
 view.rerender(<EvidenceSelection key='new' api={api} conversationId='new'/>);
 resolve({id:'bundle',items:[{reference:{document_id:'d'},quote:'old source'}]} as never);
 await new Promise(r=>setTimeout(r,0));
 if(screen.queryByText('old source'))throw new Error('cross-conversation leak');
});
