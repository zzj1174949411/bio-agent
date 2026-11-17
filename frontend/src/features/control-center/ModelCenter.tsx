import { useEffect, useState } from 'react';
import type { ApiClient } from '../../api/client';
import type { ModelProfile } from '../../api/types';
import { ModelSettings, type ModelPayload } from '../models/ModelSettings';
import { useModelDirectory } from '../models/modelDirectory';
import { modelFailure } from '../models/errors';
import './model-center.css';

export function ModelCenter({ api }: { api: ApiClient }) {
  const directory = useModelDirectory(api);
  const [ready, setReady] = useState(false), [authError, setAuthError] = useState(false);
  const [editing, setEditing] = useState<ModelProfile>(), [notice, setNotice] = useState('');
  useEffect(() => { let alive = true; setReady(false); setAuthError(false); void api.bootstrap().then(() => { if (alive) setReady(true); }).catch(() => { if (alive) setAuthError(true); }); return () => { alive = false; }; }, [api]);
  const persist = async (payload: ModelPayload, id?: string, revision?: number) => {
    const config = { label: payload.label, provider: payload.provider, model: payload.model, base_url: payload.baseUrl, structured_method: 'function_calling', thinking: payload.thinking ?? 'default' };
    let saved: ModelProfile;
    try { saved = id && revision ? await api.updateProfile(id, revision, config) : await api.saveProfile(config); }
    catch { throw new Error('模型保存失败，配置可能已被其他页面修改。请刷新目录后重新选择。'); }
    setEditing(saved); // A later credential failure must not create a duplicate on retry.
    try { if (payload.apiKey && payload.provider !== 'ollama') { saved = await api.saveCredential(saved.id, payload.apiKey); setEditing(saved); } }
    catch { await directory.refresh(); throw new Error('模型配置已保存，但凭据保存失败。请在当前模型重新输入凭据后更新。'); }
    await directory.refresh(); setNotice('模型已保存，Agent 与 RAG 将自动同步目录。');
  };
  const editorProfiles = editing ? [...directory.profiles.filter(p => p.id !== editing.id), editing] : directory.profiles;
  const latest = editing && directory.profiles.find(p => p.id === editing.id);
  const changed = editing && (!latest || latest.revision !== editing.revision);
  return <section className="model-center" aria-label="统一模型目录">
    <header className="model-center-heading"><div><h2>模型目录</h2><p>在此配置，Agent 与 RAG 共用。</p></div><button disabled={directory.busy} onClick={() => void directory.refresh()}>刷新模型目录</button></header>
    <p className="model-sync-status" role="status">{directory.error ? '目录同步失败，当前显示上次记录。' : directory.busy ? '正在同步模型目录…' : `已同步 · ${directory.profiles.length} 个模型`}</p>
    {authError && <p role="alert">配置服务连接失败，请刷新页面重试。</p>}
    <div className="model-center-layout"><aside aria-label="共享模型列表"><button onClick={() => { setEditing(undefined); setNotice(''); }}>新增模型</button>{directory.profiles.map(profile => <button className="model-directory-item" key={profile.id} aria-label={`编辑 ${profile.label}`} aria-pressed={editing?.id === profile.id} onClick={() => { setEditing(profile); setNotice(''); }}><strong>{profile.label}</strong><span>{profile.provider} · {profile.model}</span><small>{profile.provider === 'ollama' ? '本地服务' : profile.credential_error ? '凭据库不可用' : profile.credential_configured ? '凭据已配置' : '待配置凭据'}{profile.read_only ? ' · 环境只读' : ''}</small></button>)}{!directory.busy && !directory.error && !directory.profiles.length && <p>尚无模型，请先新增配置。</p>}</aside>
      <div>{notice && <p className="model-center-notice" role="status">{notice}</p>}{changed && <p className="model-center-notice">目录中的模型已变更或移除，当前编辑草稿保留；保存仍校验原修订号。重新选择模型可载入最新配置。</p>}{ready ? <ModelSettings profiles={editorProfiles} selectedProfileId={editing?.id ?? ''} onSelectProfile={id => setEditing(directory.profiles.find(p => p.id === id))} onSave={payload => persist(payload)} onUpdate={(id, revision, payload) => persist(payload, id, revision)} onDelete={async (id, revision) => { try { await api.deleteProfile(id, revision); setEditing(undefined); await directory.refresh(); setNotice('模型已移除，新的调用需重新选择模型。'); } catch { throw new Error('删除失败，请刷新目录并确认配置版本。'); } }} onClearCredential={async id => { try { const value = await api.clearCredential(id); setEditing(value); await directory.refresh(); setNotice('凭据已清除，远程模型需重新配置后使用。'); } catch { throw new Error('凭据清除失败，请检查配置服务。'); } }} onProbe={async id => { try { const result = await api.probeProfile(id); if (!result.ok) throw new Error(modelFailure(result.code ?? 'MODEL_INTERNAL_ERROR')); setNotice('连接与结构化输出探测通过；全部工具能力仍需分别验证。'); } catch (reason) { throw new Error(reason instanceof Error && reason.message.startsWith('模型') ? reason.message : '连接探测失败，请检查模型地址和凭据。'); } }} /> : !authError && <p>正在连接配置服务…</p>}</div>
    </div><p className="model-center-caption">当前目录用于聊天、规划、文献问答与 Wiki 生成。向量索引使用独立模型及版本；修改目录不会自动重建索引。连接探测会发送固定测试请求，由你主动触发。</p>
  </section>;
}
