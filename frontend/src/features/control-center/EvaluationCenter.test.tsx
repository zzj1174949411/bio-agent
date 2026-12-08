import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { StrictMode } from 'react';
import { expect, test, vi } from 'vitest';
import { ApiClient } from '../../api/client';
import { EvaluationCenter } from './EvaluationCenter';

const run={id:'r',target:'agent' as const,dataset_id:'fixture',dataset_kind:'synthetic_example',protocol_sha256:'f'.repeat(64),split:'development',mode:'planner_policy',execution:'mock',verification:'LOCAL_RUN',revision:1,total:1,scored:0,mean_all:null,mean_scored:null,counts:{COMPLETED:1},checks_passed:1,checks_total:1,created_at:'2026-11-13T00:00:00Z'};
const detail={...run,rows:[{question_id:'q',question:'比较组方向',category:'planner_policy',status:'COMPLETED',answer:'fixture answer',reason:null,reference_claims:['reference'],rubric:'核对方向',scores:{},automatic_passed:true,citations:[]}]};
function setup(){const api=new ApiClient();vi.spyOn(api,'profiles').mockResolvedValue({items:[]});vi.spyOn(api,'knowledgeBases').mockResolvedValue({items:[]});vi.spyOn(api,'liveEvaluationJobs').mockResolvedValue({items:[],total:0});vi.spyOn(api,'bootstrap').mockResolvedValue();vi.spyOn(api,'evaluations').mockResolvedValue({items:[run],total:1});vi.spyOn(api,'evaluation').mockResolvedValue(detail);return api;}
test('labels Mock separately from human quality and unscored stays unknown',async()=>{
 const api=setup();render(<EvaluationCenter api={api}/>);fireEvent.click(await screen.findByRole('button',{name:'查看 fixture'}));await screen.findByText('fixture answer');expect(screen.getAllByText(/离线 Mock/).length).toBeGreaterThan(0);expect(screen.getByLabelText('正确性')).toHaveValue('');expect(screen.getByText('人工评分 0 / 1')).toBeVisible();
});
test('score conflict preserves draft and failure detail is not exposed',async()=>{
 const api=setup();const save=vi.spyOn(api,'saveEvaluationScore').mockRejectedValue(new Error('private'));render(<EvaluationCenter api={api}/>);fireEvent.click(await screen.findByRole('button',{name:'查看 fixture'}));await screen.findByText('fixture answer');fireEvent.change(screen.getByLabelText('正确性'),{target:{value:'1'}});fireEvent.click(screen.getByRole('button',{name:'保存本题评分'}));await waitFor(()=>expect(save).toHaveBeenCalledWith('r','q',{correct:1},1));await screen.findByText(/评分保存失败/);expect(screen.getByLabelText('正确性')).toHaveValue('1');expect(screen.queryByText('private')).toBeNull();
});
test('late detail cannot replace a newer selection and list refresh keeps score draft',async()=>{
 const api=setup();vi.mocked(api.evaluations).mockResolvedValue({items:[run,{...run,id:'new',dataset_id:'new-dataset'}],total:2});let oldResult:(value:typeof detail)=>void=()=>{};vi.mocked(api.evaluation).mockImplementation(id=>id==='r'?new Promise(resolve=>{oldResult=resolve;}):Promise.resolve({...detail,id:'new',dataset_id:'new-dataset',rows:[{...detail.rows[0],answer:'new answer'}]}));
 render(<EvaluationCenter api={api}/>);fireEvent.click(await screen.findByRole('button',{name:'查看 fixture'}));fireEvent.click(screen.getByRole('button',{name:'查看 new-dataset'}));await screen.findByText('new answer');oldResult(detail);await waitFor(()=>expect(screen.queryByText('fixture answer')).toBeNull());fireEvent.change(screen.getByLabelText('正确性'),{target:{value:'0.5'}});fireEvent.click(screen.getByRole('button',{name:'刷新评测目录'}));await waitFor(()=>expect(api.evaluations).toHaveBeenCalledTimes(2));expect(screen.getByLabelText('正确性')).toHaveValue('0.5');
});
test('successful score completes under the application StrictMode lifecycle',async()=>{
 const api=setup();vi.spyOn(api,'saveEvaluationScore').mockResolvedValue({...detail,revision:2,scored:1,mean_scored:1,mean_all:1,rows:[{...detail.rows[0],scores:{correct:1}}]});render(<StrictMode><EvaluationCenter api={api}/></StrictMode>);fireEvent.click(await screen.findByRole('button',{name:'查看 fixture'}));await screen.findByText('fixture answer');fireEvent.change(screen.getByLabelText('正确性'),{target:{value:'1'}});fireEvent.click(screen.getByRole('button',{name:'保存本题评分'}));await screen.findByText('人工评分 1 / 1');expect(screen.getByRole('button',{name:'保存本题评分'})).toBeDisabled();
});
