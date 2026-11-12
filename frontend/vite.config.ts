import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
const entry=(path:string)=>decodeURIComponent(new URL(path,import.meta.url).pathname).replace(/^\/([A-Za-z]:\/)/,'$1');

export default defineConfig({plugins:[react()],build:{rolldownOptions:{input:{control:entry('./index.html'),agent:entry('./agent/index.html'),knowledge:entry('./knowledge/index.html'),console:entry('./control-center/index.html')}}},test:{environment:"jsdom",setupFiles:"./test/setup.ts",globals:true,include:["src/**/*.{test,spec}.{ts,tsx}"],exclude:["e2e/**"]}});
