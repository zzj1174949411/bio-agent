import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { ApiClient } from "./api/client";
import { appApiBase } from "./apps/links";
import { App } from "./App";
import { ServerAuthGate } from "./components/ServerAuthGate";
import "./styles.css";

const sharedApi = new ApiClient(appApiBase);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ServerAuthGate api={sharedApi}>
      {() => <App api={sharedApi} />}
    </ServerAuthGate>
  </StrictMode>,
);
