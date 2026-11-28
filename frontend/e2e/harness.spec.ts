import { expect, test } from '@playwright/test';

for (const width of [1280, 390]) test(`harness review progress approval and replay at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 900 });
  let approved = false, saves = 0, approvals = 0;
  let chat = { id: 'c', project_id: 'p', title: '审查测试', archived: false, selected_profile_id: null,
    agent_instructions: '', instructions_revision: 0 };
  const message = { id: 'user', turn_id: 't', role: 'user', content: '解释 Clu 结果', partial: false };
  const answer = { id: 'final', turn_id: 't', role: 'assistant', content: '已核对 logFC=-5.44287688411243；Basal 相对 LP 更低。\n\nunverified_interpretation：解释未验证。', partial: false };
  const turn = () => ({ id: 't', status: approved ? 'COMPLETED' : 'WAITING_USER', run_id: null,
    input_revision: 0, pending_input: approved ? null : { request_id: 'input', revision: 0, question: 'TOOL_APPROVAL:{}' },
    pending_tool_call: approved ? null : { approval_id: 'approval', qualified_name: 'fixture.lookup',
      capability_revision: 'r1', arguments_hash: 'hash', expires_at: '2099-01-01T00:00:00Z' } });
  await page.route('**/api/v1/**', async route => {
    const request = route.request(), path = new URL(request.url()).pathname;
    if (path.endsWith('/bootstrap')) return route.fulfill({ json: { csrf_token: 'mock', harness_v2_enabled: true } });
    if (path.endsWith('/owner-session')) return route.fulfill({ status: 204 });
    if (path.endsWith('/projects')) return route.fulfill({ json: { items: [{ id: 'p', title: '审查项目', archived: false }] } });
    if (path.endsWith('/conversations')) return route.fulfill({ json: { items: [chat] } });
    if (path.endsWith('/conversations/c') && request.method() === 'PATCH') {
      const body = request.postDataJSON();
      expect(body.expected_instructions_revision).toBe(chat.instructions_revision);
      saves++; chat = { ...chat, agent_instructions: body.agent_instructions, instructions_revision: chat.instructions_revision + 1 };
      return route.fulfill({ json: chat });
    }
    if (path.endsWith('/messages')) return route.fulfill({ json: { items: approved ? [answer, message] : [message] } });
    if (path.endsWith('/turns/t')) return route.fulfill({ json: turn() });
    if (path.endsWith('/responses')) { approvals++; approved = true; return route.fulfill({ status: 202, json: turn() }); }
    if (path.endsWith('/matrices')) return route.fulfill({ json: null });
    if (path.endsWith('/evidence-selection')) return route.fulfill({ json: chat });
    if (path.endsWith('/events')) {
      const events = [
        { kind: 'message.completed', payload: { turn_id: 't', message_id: 'user', role: 'user', text: message.content, partial: false } },
        { kind: 'harness.step.started', payload: { turn_id: 't', step_id: 's' } },
        { kind: 'harness.tool.started', payload: { turn_id: 't', step_id: 's', call_id: 'call', tool: 'fixture.lookup' } },
        ...(approved ? [
          { kind: 'harness.tool.completed', payload: { turn_id: 't', step_id: 's', call_id: 'call', tool: 'fixture.lookup', status: 'SUCCEEDED' } },
          { kind: 'harness.review.completed', payload: { turn_id: 't', step_id: 's2', status: 'checked_facts', checked_facts: 1, unverified_interpretation: true } },
          { kind: 'message.completed', payload: { turn_id: 't', message_id: 'final', role: 'assistant', text: answer.content, partial: false } },
        ] : [{ kind: 'input.required', payload: { turn_id: 't' } }]),
      ];
      return route.fulfill({ contentType: 'text/event-stream', body: events.map((e, i) => `id: ${i + 1}\nevent: ${e.kind}\ndata: ${JSON.stringify(e.payload)}\n\n`).join('') });
    }
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto('/agent/');
  if (width < 900) await page.getByRole('button', { name: '项目与对话', exact: true }).click();
  await page.getByRole('button', { name: '审查测试', exact: true }).click();
  await expect(page.getByLabel('Agent 指令', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: '对话设置', exact: true }).click();
  await page.getByText('Agent 指令', { exact: true }).first().click();
  await page.getByLabel('Agent 指令', { exact: true }).fill('中文解释，保留比较方向');
  await page.getByRole('button', { name: '保存指令' }).click();
  await expect.poll(() => saves).toBe(1);
  await page.getByRole('button', { name: '关闭对话设置', exact: true }).click();
  await expect(page.getByRole('region', { name: '回答处理进度' })).not.toBeVisible();
  await page.locator('summary').filter({ hasText: /^运行轨迹$/ }).click();
  await expect(page.getByRole('region', { name: '回答处理进度' })).toContainText('fixture.lookup');
  await page.getByRole('button', { name: '批准工具调用' }).click();
  await expect.poll(() => approvals).toBe(1);
  await page.reload();
  await expect(page.getByText(/已核对 logFC=/)).toHaveCount(1);
  await expect(page.getByRole('region', { name: '回答处理进度' })).not.toBeVisible();
  await page.locator('summary').filter({ hasText: /^运行轨迹$/ }).click();
  await expect(page.getByRole('region', { name: '回答处理进度' })).toContainText('已核对 1 项事实');
  await expect(page.getByRole('region', { name: '回答处理进度' })).toContainText('解释未验证');
  expect(await page.locator('.message').allTextContents()).toEqual([expect.stringContaining('解释 Clu 结果'), expect.stringContaining('Basal 相对 LP 更低')]);
  await page.reload();
  await expect(page.getByText(/已核对 logFC=/)).toHaveCount(1);
  expect(approvals).toBe(1);
  await page.screenshot({ path: `../data/task80-9/browser/harness-${width}.png`, fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

for (const width of [1280, 390]) test(`resumes the saved v2 answer after reload with new-turn flag off at ${width}px`, async ({page}) => {
  await page.setViewportSize({width, height: 900});
  let resumed = false, resumes = 0, newTurns = 0;
  const chat = {id: 'c', project_id: 'p', title: '恢复测试', archived: false, selected_profile_id: 'm'};
  const user = {id: 'u', turn_id: 't', role: 'user', content: '保存的原问题', partial: false};
  const answer = {id: 'final', turn_id: 't', role: 'assistant', content: '保存的候选已审查，唯一最终回答', partial: false};
  const turn = () => ({id: 't', status: resumed ? 'COMPLETED' : 'WAITING_USER', run_id: null,
    input_revision: 0, pending_input: null, harness_version: 'v2', resumable: !resumed, recovery_revision: 3});
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/bootstrap')) return route.fulfill({json: {csrf_token: 'mock', harness_v2_enabled: false}});
    if (path.endsWith('/owner-session')) return route.fulfill({status: 204});
    if (path.endsWith('/projects')) return route.fulfill({json: {items: [{id: 'p', title: '项目', archived: false}]}});
    if (path.endsWith('/conversations')) return route.fulfill({json: {items: [chat]}});
    if (path.endsWith('/model-profiles')) return route.fulfill({json: {items: [{id: 'm', label: 'Mock', provider: 'openai_compatible', model: 'fixture', base_url: 'https://fixture.invalid'}]}});
    if (path.endsWith('/messages')) return route.fulfill({json: {items: resumed ? [answer, user] : [user]}});
    if (path.endsWith('/turns/t')) return route.fulfill({json: turn()});
    if (path.endsWith('/resume')) {
      const body = route.request().postDataJSON();
      expect(Object.keys(body).sort()).toEqual(['client_request_id', 'expected_revision']);
      expect(body.expected_revision).toBe(3);
      expect(body.client_request_id).toMatch(/^[a-f0-9-]{36}$/);
      resumes++; resumed = true;
      return route.fulfill({status: 202, json: turn()});
    }
    if (path.endsWith('/turns') && route.request().method() === 'POST') {newTurns++; return route.fulfill({status: 409, json: {detail: {code: 'TURN_BUSY'}}});}
    if (path.endsWith('/matrices')) return route.fulfill({json: null});
    if (path.endsWith('/evidence-selection')) return route.fulfill({json: chat});
    if (path.endsWith('/events')) return route.fulfill({contentType: 'text/event-stream', body: [
      {kind: 'message.completed', payload: {turn_id: 't', message_id: 'u', role: 'user', text: user.content}},
      ...(resumed ? [
        {kind: 'harness.review.completed', payload: {turn_id: 't', step_id: 's', phase: 'final', status: 'unverified_interpretation', checked_facts: 0}},
        {kind: 'message.completed', payload: {turn_id: 't', message_id: 'final', role: 'assistant', text: answer.content}},
      ] : []),
    ].map((e,i) => `id: ${i+1}\nevent: ${e.kind}\ndata: ${JSON.stringify(e.payload)}\n\n`).join('')});
    return route.fulfill({json: {items: []}});
  });
  await page.goto('/agent/');
  if (width < 900) await page.getByRole('button', {name: '项目与对话', exact: true}).click();
  await page.getByRole('button', {name: '恢复测试', exact: true}).click();
  await expect(page.getByRole('button', {name: '继续中断的回答'})).toBeVisible();
  await page.reload();
  await page.getByLabel('消息', {exact: true}).fill('不要作为新轮次发送');
  await page.getByRole('button', {name: '发送', exact: true}).click();
  await expect(page.getByRole('alert')).toContainText('继续中断的回答');
  expect(newTurns).toBe(0);
  await page.getByRole('button', {name: '继续中断的回答'}).click();
  await expect(page.getByText(answer.content, {exact: true})).toHaveCount(1);
  await page.reload();
  await expect(page.getByText(answer.content, {exact: true})).toHaveCount(1);
  await expect(page.getByRole('button', {name: '继续中断的回答'})).toHaveCount(0);
  expect(resumes).toBe(1); expect(newTurns).toBe(0);
});
