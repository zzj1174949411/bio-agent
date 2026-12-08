import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { ApiClient } from '../../api/client';
import { EvidenceActions } from './EvidenceActions';
test('explicit source saves retain user drafts across revocation and do not auto-save',async()=>{
 const api=new ApiClient();const save=vi.spyOn(api,'createSourceNote').mockRejectedValue(new Error('offline'));
 vi.spyOn(api,'createEvidenceBundle').mockResolvedValue({id:'b'} as never);
 const task={id:'ask',citations:[{chunk_id:'chunk',document_id:'d',page:1}]} as never;
 const view=render(<EvidenceActions api={api} conversationId='draft-chat' turnId='turn' task={task} active/>);
 fireEvent.click(screen.getByLabelText('选择第 1 页引用'));
 fireEvent.change(screen.getByLabelText('来源批注或研究笔记'),{target:{value:'My unsaved words'}});
 expect(save).not.toHaveBeenCalled();fireEvent.click(screen.getByText('保存研究笔记'));
 await waitFor(()=>expect(save).toHaveBeenCalledTimes(1));
 view.rerender(<EvidenceActions api={api} conversationId='draft-chat' turnId='turn' task={{...task as object,citations:[]} as never} active={false}/>);
 expect(screen.getByLabelText('来源批注或研究笔记')).toHaveValue('My unsaved words');
 expect(screen.getByText('保存研究笔记')).toBeDisabled();
});
