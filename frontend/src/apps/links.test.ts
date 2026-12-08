import { expect,test } from 'vitest';
import { applicationLinks,applicationApiBase } from './links';
test('supports three independent deployment targets',()=>{
  expect(applicationLinks({VITE_AGENT_URL:'https://agent.example/app/'})).toEqual({agent:'https://agent.example/app/',knowledge:'/knowledge/',control:'/control-center/'});
  expect(applicationApiBase({VITE_API_BASE_URL:'https://api.example/api/v1/'})).toBe('https://api.example/api/v1');
});
test('rejects executable, credential and protocol-relative destinations',()=>{
  for(const value of ['javascript:alert(1)','//other.test/','https://key:secret@host.test/','https://host.test/?key=secret']){
    expect(applicationLinks({VITE_AGENT_URL:value}).agent).toBe('/agent/');
  }
});
